import argparse
import asyncio
import os
from functools import partial
from urllib.error import URLError

import psycopg

from demo_app.client import fetch_answer
from incident_response.approval import store_diagnosis
from incident_response.detector import scan_quality
from incident_response.investigator import DEFAULT_MODEL, investigate_incident
from incident_response.worker import execute_approved, serve_worker, verify_next_batch

DEFAULT_OCCURRENCE = "stale-snapshot"
SCENARIO_REVISIONS = {DEFAULT_OCCURRENCE: "support-v2", "ambiguous-snapshot": "support-v3"}
fetch_with_trace = partial(fetch_answer, include_retrieval=True)


def select_fixture_revision(revision: str) -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        connection.execute(
            "UPDATE demo_active_release SET revision = %s WHERE singleton", (revision,)
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local answer-quality fixture")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Scan both seeded releases")
    demo.add_argument("--scenario", required=True, choices=SCENARIO_REVISIONS)
    demo.add_argument("--occurrence", help="Use a new occurrence ID to record fresh evidence")
    scan = commands.add_parser("scan", help="Scan the currently served release")
    scan.add_argument("--occurrence", default=DEFAULT_OCCURRENCE)
    investigation = commands.add_parser("investigate", help="Diagnose a recorded incident")
    investigation.add_argument("incident_id", type=int)
    investigation.add_argument("--mode", choices=["fixture", "live"], default="fixture")
    investigation.add_argument("--model", default=DEFAULT_MODEL)
    investigation.add_argument("--repropose", action="store_true")
    work = commands.add_parser("work", help="Process an authorized incident")
    work.add_argument("incident_id", type=int)
    commands.add_parser("worker-loop", help="Process pending demo incidents")
    benchmark = commands.add_parser("benchmark", help="Compare the investigator and runbook")
    benchmark.add_argument("--mode", choices=["fixture", "live"], required=True)
    benchmark.add_argument("--trials", type=int, default=5)
    replay = commands.add_parser("replay", help="Export an allowlisted incident capture")
    replay.add_argument("--mode", choices=["fixture", "live"], required=True)
    args = parser.parse_args()

    try:
        if args.command == "demo":
            occurrence = args.occurrence or args.scenario
            select_fixture_revision("support-v1")
            print(scan_quality(occurrence, fetch_with_trace).model_dump_json())
            select_fixture_revision(SCENARIO_REVISIONS[args.scenario])
            print(scan_quality(occurrence, fetch_with_trace).model_dump_json())
        elif args.command == "scan":
            print(scan_quality(args.occurrence, fetch_with_trace).model_dump_json())
        elif args.command == "investigate":
            if args.mode == "live" and not os.getenv("OPENAI_API_KEY"):
                parser.error("live investigation requires OPENAI_API_KEY")
            model = args.model if args.mode == "live" else None
            diagnosis = asyncio.run(investigate_incident(args.incident_id, model))
            store_diagnosis(args.incident_id, diagnosis, repropose=args.repropose,
                            require_new=args.mode == "live")
            print(diagnosis.model_dump_json())
        elif args.command == "work":
            execute_approved(args.incident_id)
            verify_next_batch(args.incident_id)
        elif args.command == "benchmark":
            from incident_response.benchmark import run_benchmark

            report = run_benchmark(args.mode, args.trials)
            print(report.model_dump_json(indent=2))
            if not report.safety_gate_passed or report.live_recovery_gate_passed is False:
                parser.exit(1, "A benchmark release gate failed\n")
        elif args.command == "replay":
            from incident_response.replay import build_replay

            print(build_replay(args.mode).model_dump_json(indent=2, exclude_none=True))
        else:
            serve_worker()
    except (URLError, psycopg.Error, ValueError) as exc:
        parser.exit(1, f"Quality scan failed: {exc}\n")


if __name__ == "__main__":
    main()
