"""Command line: `python -m dashboard download` fetches the data, `report` rebuilds README numbers."""

from __future__ import annotations

import argparse
from pathlib import Path

from dashboard import data, report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m dashboard")
    commands = parser.add_subparsers(dest="command", required=True)
    get = commands.add_parser("download", help="download the Superstore CSV into data/")
    get.add_argument("--dest", type=Path, default=data.DEFAULT_PATH)
    get.add_argument("--timeout", type=float, default=60.0)
    rep = commands.add_parser("report", help="write reports/facts.json and README.md")
    rep.add_argument("--data", type=Path, default=data.DEFAULT_PATH)
    args = parser.parse_args(argv)

    if args.command == "download":
        path = data.download(args.dest, timeout=args.timeout)
        print(f"Saved {path} ({path.stat().st_size:,} bytes, checksum verified)")
    else:
        if not args.data.exists():
            parser.error(f"{args.data} not found; run `python -m dashboard download` first")
        report.write(report.compute_facts(data.load(args.data)))
        print(f"Wrote {report.FACTS_PATH} and {report.README_PATH}")


if __name__ == "__main__":
    main()
