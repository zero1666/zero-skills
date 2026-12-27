import argparse
import json
from pathlib import Path

from .render import render
from .schema import SpecError, unique_object, validate


def main():
    parser = argparse.ArgumentParser(prog="python3 -m tool", description="Render a reviewed overview spec")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "render"):
        command = commands.add_parser(name)
        command.add_argument("spec", type=Path)
        if name == "render":
            command.add_argument("-o", "--output", type=Path, required=True)
    serve_cmd = commands.add_parser("serve", help="Show a saved overview and current source")
    serve_cmd.add_argument("repo", type=Path)
    serve_cmd.add_argument("model", type=Path)
    serve_cmd.add_argument("--spec", type=Path, required=True)
    serve_cmd.add_argument("--port", type=int, default=8769)
    compare_cmd = commands.add_parser("serve-compare", help="Show two saved overviews with reviewed differences")
    compare_cmd.add_argument("spec", type=Path)
    for side in ("left", "right"):
        compare_cmd.add_argument("--" + side, metavar=("REPO", "MODEL"), nargs=2, type=Path, required=True)
    compare_cmd.add_argument("--port", type=int, default=8770)
    compare_cmd.add_argument("--bind", default="127.0.0.1")
    compare_cmd.add_argument("--allowed-host", help="hostname used to open the comparison")
    args = parser.parse_args()
    try:
        if args.command == "serve":
            from .live.overview import serve
            serve(args.repo, args.model, args.spec, args.port)
            return
        if args.command == "serve-compare":
            from .live.compare import serve
            serve(args.spec, *args.left, *args.right, args.port, bind=args.bind, allowed_host=args.allowed_host)
            return
        if args.spec.stat().st_size > 1_000_000:
            raise SpecError("JSON file exceeds 1 MB")
        raw = json.loads(args.spec.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        if isinstance(raw, dict) and "comparison" in raw:
            from .comparison import comparison_page, load_comparison, view_data
            graphs, changes = load_comparison(args.spec)
            if args.command == "render":
                inputs = [args.spec, *(args.spec.parent / raw[side] for side in ("left", "right"))]
                if "metrics" in raw:
                    inputs.append(args.spec.parent / raw["metrics"])
                if args.output.resolve() in {path.resolve() for path in inputs}:
                    raise SpecError("output must differ from the input specs")
                args.output.write_text(comparison_page(view_data(graphs, changes)), encoding="utf-8")
            groups = changes["rows"] if isinstance(changes, dict) else changes
            print(f"{args.spec}: {len(groups)} comparison groups")
            return
        doc = validate(raw)
        if args.command == "render":
            if args.spec.resolve() == args.output.resolve():
                raise SpecError("output must differ from the input spec")
            html = render(doc)
            args.output.write_text(html, encoding="utf-8")
    except (SpecError, OSError, ValueError, RecursionError) as err:
        parser.exit(2, f"{getattr(args, 'spec', args.command)}: {err}\n")
    print(f"{args.spec}: {len(doc['nodes'])} nodes, {len(doc['edges'])} edges")


if __name__ == "__main__":
    main()
