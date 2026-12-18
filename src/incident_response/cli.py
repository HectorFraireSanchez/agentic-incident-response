import argparse
import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

import psycopg

from demo_app.api import ServedAnswer
from incident_response.detector import scan_quality

ANSWER_URL = "http://127.0.0.1:8000/demo/answer"
DEFAULT_OCCURRENCE = "stale-snapshot"


def fetch_answer(question: str) -> ServedAnswer:
    request = Request(
        ANSWER_URL,
        data=json.dumps({"question": question}).encode(),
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
    demo.add_argument("--scenario", required=True, choices=[DEFAULT_OCCURRENCE])
    scan = commands.add_parser("scan", help="Scan the currently served release")
    scan.add_argument("--occurrence", default=DEFAULT_OCCURRENCE)
    args = parser.parse_args()

    try:
        if args.command == "demo":
            select_fixture_revision("support-v1")
            print(scan_quality(args.scenario, fetch_answer).model_dump_json())
            select_fixture_revision("support-v2")
            print(scan_quality(args.scenario, fetch_answer).model_dump_json())
        else:
            print(scan_quality(args.occurrence, fetch_answer).model_dump_json())
    except (URLError, psycopg.Error, ValueError) as exc:
        parser.exit(1, f"Quality scan failed: {exc}\n")


if __name__ == "__main__":
    main()
