"""Start Zotero only when the local MCP endpoint is unavailable."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_ENDPOINT = "http://127.0.0.1:23120/mcp"
DEFAULT_TIMEOUT = 60.0
DEFAULT_INTERVAL = 0.5


class ZoteroStartupError(RuntimeError):
    """The local Zotero/MCP runtime could not be made ready."""


def validate_endpoint(endpoint: str) -> str:
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ValueError("mcp_endpoint must be a URL")
    endpoint = endpoint.strip()
    parsed = urllib.parse.urlsplit(endpoint)
    if (parsed.scheme not in {"http", "https"}
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("mcp_endpoint must be an authenticated-free loopback URL")
    if not parsed.port:
        raise ValueError("mcp_endpoint must include a port")
    return endpoint.rstrip("/")


def endpoint_available(endpoint: str, timeout: float = 2.0) -> bool:
    endpoint = validate_endpoint(endpoint)
    request = urllib.request.Request(endpoint, method="GET",
                                     headers={"Accept": "text/event-stream, application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= response.status < 300
    except (OSError, urllib.error.URLError, ValueError):
        return False


def _candidate_paths() -> list[Path]:
    values = [
        os.environ.get("ZOTERO_EXE", ""),
        os.environ.get("LOCALAPPDATA", "") + r"\Zotero\zotero.exe",
        os.environ.get("PROGRAMFILES", "") + r"\Zotero\zotero.exe",
        os.environ.get("PROGRAMFILES(X86)", "") + r"\Zotero\zotero.exe",
        r"E:\software\Zotero\zotero.exe",
    ]
    return [Path(value) for value in values if value]


def find_executable(config: dict[str, Any] | None = None) -> str | None:
    configured = (config or {}).get("zotero_executable")
    paths = [Path(configured)] if isinstance(configured, str) and configured.strip() else []
    paths.extend(_candidate_paths())
    seen: set[str] = set()
    for path in paths:
        try:
            resolved = str(path.expanduser().resolve())
        except OSError:
            continue
        if resolved.casefold() in seen:
            continue
        seen.add(resolved.casefold())
        if Path(resolved).is_file() and Path(resolved).name.casefold() == "zotero.exe":
            return resolved
    return None


def ensure_zotero(config: dict[str, Any] | None = None, *, executable: str | None = None,
                  endpoint: str | None = None, timeout: float = DEFAULT_TIMEOUT,
                  interval: float = DEFAULT_INTERVAL) -> dict[str, Any]:
    config = config or {}
    endpoint = validate_endpoint(endpoint or config.get("mcp_endpoint", DEFAULT_ENDPOINT))
    if endpoint_available(endpoint):
        return {"ready": True, "started": False, "endpoint": endpoint,
                "message": "Zotero MCP already available"}
    exe = executable or find_executable(config)
    if not exe or not Path(exe).is_file():
        raise ZoteroStartupError(
            "Zotero MCP unavailable and Zotero executable was not found; "
            "set zotero_executable or install Zotero before retrying")
    try:
        process = subprocess.Popen([exe], cwd=str(Path(exe).parent), close_fds=True)
    except OSError as exc:
        raise ZoteroStartupError(f"Unable to start Zotero: {exc}") from exc
    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        if endpoint_available(endpoint):
            return {"ready": True, "started": True, "pid": process.pid,
                    "endpoint": endpoint, "executable": exe}
        if time.monotonic() >= deadline:
            raise ZoteroStartupError(
                f"Zotero started (pid {process.pid}) but MCP initialization timed out "
                f"after {timeout:g}s at {endpoint}")
        time.sleep(max(0.0, interval))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["ensure"])
    parser.add_argument("--config", type=Path)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    args = parser.parse_args()
    try:
        config = {}
        if args.config:
            with args.config.open(encoding="utf-8-sig") as handle:
                config = json.load(handle)
        print(json.dumps(ensure_zotero(config, timeout=args.timeout), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, json.JSONDecodeError, ZoteroStartupError) as exc:
        print(json.dumps({"error": str(exc), "action": "Zotero was not made ready; no Zotero write was attempted."},
                         ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
