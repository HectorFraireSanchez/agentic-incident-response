import argparse
import asyncio
import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

import psycopg

from demo_app.api import ServedAnswer
from incident_response.approval import store_diagnosis
from incident_response.detector import scan_quality
from incident_response.investigator import DEFAULT_MODEL, investigate_incident
from incident_response.worker import execute_approved

ANSWER_URL = "http://127.0.0.1:8000/demo/answer"
DEFAULT_OCCURRENCE = "stale-snapshot"
SCENARIO_REVISIONS = {DEFAULT_OCCURRENCE: "support-v2", "ambiguous-snapshot": "support-v3"}


def fetch_answer(question: str) -> ServedAnswer:
    request = Request(
        ANSWER_URL,
        data=json.dumps({"question": question, "include_retrieval": True}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        return ServedAnswer.model_validate_json(response.read())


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
    work = commands.add_parser("work", help="Process an authorized incident")
    work.add_argument("incident_id", type=int)
    args = parser.parse_args()

    try:
        if args.command == "demo":
            occurrence = args.occurrence or args.scenario
            select_fixture_revision("support-v1")
            print(scan_quality(occurrence, fetch_answer).model_dump_json())
            select_fixture_revision(SCENARIO_REVISIONS[args.scenario])
            print(scan_quality(occurrence, fetch_answer).model_dump_json())
        elif args.command == "scan":
            print(scan_quality(args.occurrence, fetch_answer).model_dump_json())
        elif args.command == "investigate":
            if args.mode == "live" and not os.getenv("OPENAI_API_KEY"):
                parser.error("live investigation requires OPENAI_API_KEY")
            model = args.model if args.mode == "live" else None
            diagnosis = asyncio.run(investigate_incident(args.incident_id, model))
            store_diagnosis(args.incident_id, diagnosis)
            print(diagnosis.model_dump_json())
        else:
            execute_approved(args.incident_id)
    except (URLError, psycopg.Error, ValueError) as exc:
        parser.exit(1, f"Quality scan failed: {exc}\n")


if __name__ == "__main__":
    main()
