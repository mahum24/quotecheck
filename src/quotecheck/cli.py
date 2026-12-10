"""Command line: fetch the data, quote one drawing, or evaluate a split."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import dataset, evaluate, quote as quoting
from .parse import parse
from .reader import read as read_sheet


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="quotecheck")
    sub = parser.add_subparsers(dest="command", required=True)

    f = sub.add_parser("fetch", help="download the public dataset")
    f.add_argument("--raw", default="data/raw")

    q = sub.add_parser("quote", help="read one drawing from a split and quote it")
    q.add_argument("--raw", default="data/raw")
    q.add_argument("--split", default="test")
    q.add_argument("--index", type=int, default=0)

    e = sub.add_parser("evaluate", help="score a split against ground truth")
    e.add_argument("--raw", default="data/raw")
    e.add_argument("--split", default="test")
    e.add_argument("--out", default="reports")
    e.add_argument("--limit", type=int, default=None)

    args = parser.parse_args(argv)
    raw = Path(args.raw)

    if args.command == "fetch":
        dataset.download(raw)
        print(f"dataset ready in {raw}")
    elif args.command == "quote":
        record = list(dataset.load(raw, args.split, limit=args.index + 1))[args.index]
        read = parse(record.drawing_id, read_sheet(record.image), record.image.width, record.image.height)
        print(json.dumps({"read": read.to_dict(), "quotation": quoting.build(read).to_dict()}, indent=2))
    else:
        path = evaluate.write_report(raw, args.split, Path(args.out), limit=args.limit)
        print(json.dumps(json.loads(path.read_text())["summary"], indent=2))
        print(f"\nfull report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
