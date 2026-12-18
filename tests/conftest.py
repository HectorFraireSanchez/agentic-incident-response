import os
from uuid import uuid4

import psycopg
import pytest
from psycopg import conninfo, sql


@pytest.fixture
def release_database(monkeypatch):
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.fail("Run these integration tests with PostgreSQL via Docker Compose")

    schema = f"test_demo_{uuid4().hex}"
    identifier = sql.Identifier(schema)
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        test_url = conninfo.make_conninfo(database_url, options=f"-c search_path={schema}")
        monkeypatch.setenv("DATABASE_URL", test_url)
        try:
            yield test_url
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))
