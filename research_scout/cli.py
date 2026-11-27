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
from .agent import Budget, ResearchAgent
from .agent_report import write_agent_report
from .models import CodexModel


def parser():
    p = argparse.ArgumentParser(description="Research Scout: search the web, follow up on gaps, and verify claims against fetched evidence.")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("sources", help="List built-in discovery channels")
    agent = sub.add_parser("research", help="Search, follow up, and verify claims with a signed-in Codex CLI")
    agent.add_argument("question", help="A focused research question (up to 1000 characters)")
    agent.add_argument("--model", help="Codex model name; otherwise uses the CLI default")
    agent.add_argument("--verify-model", help="Optional separate model for claim verification")
    agent.add_argument("--rounds", type=int, default=2, help="Research rounds, 1–4 (default 2)")
    agent.add_argument("--max-searches", type=int, default=4, help="Logical web-search calls, 1–8 (default 4)")
    agent.add_argument("--max-sources", type=int, default=10, help="Fetched documents, 1–16 (default 10)")
    agent.add_argument("--max-model-calls", type=int, default=14, help="All planner/search/draft/verifier calls, 3–24")
    agent.add_argument("--out", type=Path, help="New or empty report directory")
    run = sub.add_parser("collect", help="Legacy feed/URL collection without an autonomous research loop")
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
    if a.command == "research":
        return run_research(a, p)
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


def run_research(a, p):
    dest = a.out or Path("reports") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        p.error("--out must be a new or empty directory")
    model = CodexModel(a.model)
    verifier = CodexModel(a.verify_model) if a.verify_model else model
    def progress(event):
        label = event.get("query") or event.get("url") or event.get("message") or ""
        print(f"[{event['stage']}] {label}", file=sys.stderr, flush=True)
    try:
        agent = ResearchAgent(model, verifier, Budget(a.rounds, a.max_searches, a.max_sources, a.max_model_calls), progress=progress)
        result = agent.run(a.question)
    except ValueError as exc:
        p.error(str(exc))
    snapshot = write_agent_report(result, dest, agent.documents)
    supported = sum(c['verdict'] == 'supported' for c in result['claims'])
    print(f"{supported}/{len(result['claims'])} claims supported · {len(result['sources'])} sources · {result['status']}\nReport: {dest/'index.html'}\nAudit: {dest/'report.json'}\nLocal evidence: {snapshot}")
    return 0 if result['status'] == 'complete' else 3


if __name__ == "__main__":
    raise SystemExit(main())
