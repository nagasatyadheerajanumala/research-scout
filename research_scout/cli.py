import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import sys

from .evidence import collect
from .net import FetchError
from .report import write_report
from .sources import CHANNELS, parse_date
from .synthesis import synthesize


def parser():
    p = argparse.ArgumentParser(description="Research Scout: collect original-source evidence and optionally synthesize a cited brief.")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("sources", help="List built-in discovery channels")
    run = sub.add_parser("research", help="Run a bounded research workflow")
    run.add_argument("question", help="A focused technical question (max 500 characters)")
    run.add_argument("--source", action="append", choices=list(CHANNELS), help="Repeat to choose channels; otherwise selected by keywords. URLs alone disable automatic channels.")
    run.add_argument("--url", action="append", default=[], help="Public HTTPS article URL; repeat up to 8 times")
    run.add_argument("--days", type=int, default=14, help="Publication lookback window, 1–365 days (default: 14)")
    run.add_argument("--limit", type=int, default=6, help="Maximum retained sources, 1–12 (default: 6)")
    run.add_argument("--as-of", help="ISO timestamp or UTC date for reproducible selection; defaults to now")
    run.add_argument("--catch-up", action="store_true", help="Allow older items, visibly labeled Catch-up")
    run.add_argument("--include-undated", action="store_true", help="Include sources without a verifiable publication date, visibly labeled")
    run.add_argument("--ai", action="store_true", help="Send retained excerpts and question to OpenAI for synthesis (requires key and model)")
    run.add_argument("--model", help="OpenAI model with Responses structured-output support; required with --ai")
    run.add_argument("--out", type=Path, help="New or empty report directory (default: reports/<UTC timestamp>)")
    return p


def main(argv=None):
    p = parser()
    a = p.parse_args(argv)
    if a.command == "sources":
        for key, channel in CHANNELS.items():
            print(f"{key:20} {channel.name}\n{'':20} {channel.url}")
        return 0
    if not 1 <= len(a.question.strip()) <= 500 or not 1 <= a.days <= 365 or not 1 <= a.limit <= 12 or len(a.url) > 8:
        p.error("Use a non-empty question ≤500 characters, days 1–365, limit 1–12, and at most 8 URLs")
    if a.ai and (not a.model or not os.environ.get("OPENAI_API_KEY")):
        p.error("--ai requires --model and OPENAI_API_KEY. Omit --ai to collect evidence without an API key.")
    as_of = parse_date(a.as_of) if a.as_of else datetime.now(timezone.utc)
    if as_of is None:
        p.error("--as-of must be an ISO date or timestamp")
    dest = a.out or Path("reports") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        p.error("--out must be a new or empty directory")
    print("Research Scout · scanning the selected scope…", file=sys.stderr)
    report = collect(a.question.strip(), channels=list(dict.fromkeys(a.source)) if a.source else None,
                     urls=list(dict.fromkeys(a.url)), days=a.days, limit=a.limit, as_of=as_of,
                     catch_up=a.catch_up, include_undated=a.include_undated)
    failed = False
    if a.ai and report["sources"]:
        print("Synthesizing the retained evidence (one bounded API call)…", file=sys.stderr)
        try:
            synthesize(report, a.model, os.environ["OPENAI_API_KEY"])
        except (FetchError, ValueError, KeyError, TypeError) as exc:
            failed = True
            report["errors"].append({"source": "AI synthesis", "reason": str(exc)[:200]})
            report["not_verified"].append("AI synthesis failed or was rejected. Only the collected evidence is included.")
    dest = write_report(report, dest)
    print(f"{len(report['sources'])} sources retained · {len(report['errors'])} errors · {report['mode']}\nReport: {dest / 'index.html'}\nEvidence: {dest / 'report.json'}")
    return 2 if failed else (0 if report["sources"] else 3)


if __name__ == "__main__":
    raise SystemExit(main())
