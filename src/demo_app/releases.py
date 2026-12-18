import os
from pathlib import Path

import psycopg

MIGRATION = Path(__file__).with_name("migrations") / "001_releases.sql"


def initialize_releases() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        connection.execute(MIGRATION.read_text(encoding="utf-8"))


def active_release() -> tuple[str, str] | None:
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
        return connection.execute(
            """
            SELECT release.revision, release.snapshot
            FROM demo_active_release AS active
            JOIN demo_releases AS release ON release.revision = active.revision
            """
        ).fetchone()
