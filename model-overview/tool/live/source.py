"""Resolve local Python dependencies and source symbols without executing a model."""
import ast
from dataclasses import dataclass
from hashlib import sha256
from heapq import heappop, heappush
from io import BytesIO
from itertools import count
from pathlib import Path, PurePosixPath
import subprocess
import tokenize


MAX_FILES = 64
MAX_BYTES = 2_400_000


class SourceError(ValueError):
    pass


def decode(raw):
    encoding, _ = tokenize.detect_encoding(BytesIO(raw).readline)
    return raw.decode(encoding)


@dataclass
class Snapshot:
    revision: str
    files: dict
    symbols: dict
    errors: list
    limited: bool

    def locate(self, file, symbol):
        key = (file, symbol)
        if key not in self.symbols:
            raise SourceError(f"源码快照中没有符号 {file}:{symbol}")
        start, end = self.symbols[key]
        return {"file": file, "symbol": symbol, "start": start, "end": end}


def index_symbols(tree, length):
    found = {"@module": (1, max(length, 1))}

    def visit(body, prefix=""):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                found[name] = (min([node.lineno, *(d.lineno for d in node.decorator_list)]), node.end_lineno)
                visit(node.body, name + ".")
            elif isinstance(node, (ast.Assign, ast.AnnAssign)) and not prefix:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name):
                        found[target.id] = (node.lineno, node.end_lineno)
    visit(tree.body)
    return found


def safe_rel(rel):
    parts = PurePosixPath(rel).parts
    return bool(parts) and all(p not in {".", "..", "/"} and not p.startswith(".") for p in parts)


class Workspace:
    def __init__(self, repo, model):
        self.root = Path(repo).resolve()
        target = (self.root / model).resolve()
        if not target.is_relative_to(self.root) or target.suffix != ".py" or not target.is_file():
            raise SourceError("模型必须是仓库中的 Python 文件")
        self.model = target.relative_to(self.root).as_posix()

    def inventory(self):
        result = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(self.root), "ls-files", "-z", "--cached",
                                 "--others", "--exclude-standard"], capture_output=True, timeout=8)
        paths = (result.stdout.decode("utf-8", "replace").split("\0") if
                 result.returncode == 0 and (self.root / ".git").exists() else
                 (p.relative_to(self.root).as_posix() for p in self.root.rglob("*.py")))
        return {rel for rel in paths if safe_rel(rel) and rel.endswith(".py")} | {self.model}

    def read(self, rel):
        target = (self.root / rel).resolve()
        if not safe_rel(rel) or not target.is_relative_to(self.root):
            raise SourceError(f"文件不在源码快照范围：{rel}")
        with target.open("rb") as stream:
            raw = stream.read(400001)
        if len(raw) > 400000:
            raise SourceError(f"源码文件超过 400 KB：{rel}")
        return raw

    @staticmethod
    def resolve(owner, module, level, inventory, by_name):
        parent = PurePosixPath(owner).parent
        parts = module.split(".") if module else []
        if level:
            base = parent
            for _ in range(level - 1):
                base = base.parent
            roots = [base]
        else:
            roots = [parent, *parent.parents]
        for base in roots:
            p = base.joinpath(*parts)
            key = p.as_posix()
            candidates = ([key + ".py", key + "/__init__.py"] if parts else
                          [(base / "__init__.py").as_posix()])
            for rel in candidates:
                if rel in inventory:
                    return rel
        if not parts or (not level and len(parts) < 2):
            return None
        # Support namespace paths whose package initialization extends __path__.
        terminal = parts[-1]
        package = parts[-2] if len(parts) > 1 else None
        choices = []
        for p in by_name.get(terminal, ()):
            same = sum(a == b for a, b in zip(parent.parts, p.parent.parts))
            if same >= 3 and (package is None or package in p.parts):
                choices.append((-same, len(p.parts), p.as_posix()))
        return min(choices)[-1] if choices else None

    def capture(self, scope=None):
        inventory = self.inventory()
        start = [self.model]
        if scope and scope[0] != self.model:
            if scope[0] not in inventory:
                raise SourceError("目标源码文件不在仓库索引中")
            start.insert(0, scope[0])
        by_name = {}
        for rel in inventory:
            path = PurePosixPath(rel)
            name = path.parent.name if path.name == "__init__.py" else path.stem
            by_name.setdefault(name, []).append(path)
        files, symbols, errors = {}, {}, []
        visited = set()
        queue = []
        order = count()
        local_roots = {PurePosixPath(rel).parent for rel in start}

        def enqueue(rel, depth):
            local = any(root in PurePosixPath(rel).parents for root in local_roots)
            priority = 0 if depth <= 1 else 1 if local else 2
            heappush(queue, (priority, depth, next(order), rel))

        for rel in start:
            enqueue(rel, 0)
        total = 0
        limited = False
        while queue:
            _, depth, _, rel = heappop(queue)
            if rel in visited:
                continue
            visited.add(rel)
            if len(files) >= MAX_FILES or total >= MAX_BYTES:
                limited = True
                break
            try:
                raw = self.read(rel)
                if total + len(raw) > MAX_BYTES and rel not in start:
                    limited = True
                    continue
                content = decode(raw)
                files[rel] = raw
                total += len(raw)
                if not rel.endswith(".py"):
                    continue
                tree = ast.parse(content, filename=rel)
            except (OSError, UnicodeError, SyntaxError, SourceError) as err:
                if rel in start or isinstance(err, SyntaxError):
                    errors.append(f"{rel}: {getattr(err, 'msg', str(err))}"
                                  + (f" (line {err.lineno})" if isinstance(err, SyntaxError) else ""))
                continue
            symbols.update({(rel, name): pos for name, pos in index_symbols(tree, len(content.splitlines())).items()})
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    if node.module:
                        found = self.resolve(rel, node.module, node.level, inventory, by_name)
                        if found:
                            enqueue(found, depth + 1)
                    for alias in node.names:
                        if alias.name != "*":
                            module = ".".join(x for x in (node.module, alias.name) if x)
                            found = self.resolve(rel, module, node.level, inventory, by_name)
                            if found:
                                enqueue(found, depth + 1)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        found = self.resolve(rel, alias.name, 0, inventory, by_name)
                        if found:
                            enqueue(found, depth + 1)
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    value = node.value
                    if value.endswith((".json", ".yaml", ".yml", ".toml")) and safe_rel(value):
                        # Only literal local config names that actually exist.
                        candidate = (PurePosixPath(rel).parent / value).as_posix()
                        if safe_rel(candidate) and (self.root / candidate).is_file() and not any(
                                s in candidate.lower() for s in ("secret", "credential", "token.json", "password")):
                            enqueue(candidate, depth + 1)
        digest = sha256()
        for rel, raw in sorted(files.items()):
            digest.update(rel.encode() + b"\0" + sha256(raw).digest())
        digest.update(repr(errors).encode())
        snapshot = Snapshot(digest.hexdigest(), files, symbols, errors, limited)
        if scope:
            snapshot.locate(*scope[:2])
        return snapshot
