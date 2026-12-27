#!/usr/bin/env python3
"""Read only one tool-returned, authorized local attachment; never scan a library.

This checks readable bytes and a PDF header. It does not verify every PDF page,
paper identity, completeness, scientific quality, or Zotero cloud synchronization.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path


def check_pdf(path: Path) -> dict:
    result = {"path": str(path), "file_readable": False, "pdf_header_valid": False,
              "scope": "local_file_bytes_and_header_only"}
    try:
        if not path.is_file():
            raise FileNotFoundError("The supplied attachment path is not a file on this host")
        with path.open("rb") as stream:
            head = stream.read(1024)
        result.update(file_readable=True, pdf_header_valid=b"%PDF-" in head,
                      size_bytes=path.stat().st_size)
        if not result["pdf_header_valid"]:
            result["error"] = "Readable file has no PDF header; it may be HTML or an error response"
    except OSError as exc:
        result["error"] = str(exc)
    return result


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--path", required=True, type=Path)
    args = p.parse_args()
    result = check_pdf(args.path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["file_readable"] and result["pdf_header_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
