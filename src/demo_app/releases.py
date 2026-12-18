import os
from pathlib import Path

import psycopg

MIGRATIONS = Path(__file__).with_name("migrations")


def initialize_releases() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        for name in ("001_releases.sql", "002_release_evidence.sql"):
            connection.execute((MIGRATIONS / name).read_text(encoding="utf-8"))


def active_release() -> tuple[str, str] | None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        return connection.execute(
            """
            SELECT release.revision, release.snapshot
            FROM demo_active_release AS active
            JOIN demo_releases AS release ON release.revision = active.revision
            """
        ).fetchone()
