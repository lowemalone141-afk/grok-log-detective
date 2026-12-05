"""Command line interface for grok-log-detective."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .grok import GrokClient, GrokError
from .mining import mine
from .report import hypotheses, render


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="log-detective", description="Cluster logs locally, then ask Grok for root-cause hypotheses.")
    p.add_argument("logfile", help="Log file path, or - for stdin")
    p.add_argument("--top", type=int, default=10, help="Clusters to include (default 10)")
    p.add_argument("--similarity", type=float, default=0.5, help="Template similarity threshold 0-1 (default 0.5)")
    p.add_argument("--context", default="", help="What the system is, e.g. 'Django app behind nginx'")
    p.add_argument("--no-ai", action="store_true", help="Offline: clustering report only")
    p.add_argument("-o", "--output", help="Write the markdown report to this file")
    args = p.parse_args(argv)

    if args.logfile == "-":
        text, source = sys.stdin.read(), "stdin"
    else:
        path = Path(args.logfile)
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
        text, source = path.read_text(encoding="utf-8", errors="replace"), path.name
    miner = mine(text.splitlines(), args.similarity)
    if not miner.clusters:
        print("error: no log lines found", file=sys.stderr)
        return 2
    analysis = None
    if not args.no_ai:
        try:
            analysis = hypotheses(miner, GrokClient(), args.top, args.context)
        except GrokError as exc:
            print(f"warning: Grok analysis skipped: {exc}", file=sys.stderr)
    report = render(miner, source, args.top, analysis)
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
        print(f"Wrote {args.output} ({len(miner.clusters)} clusters)", file=sys.stderr)
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
