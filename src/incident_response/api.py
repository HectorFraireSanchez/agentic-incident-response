import os

import psycopg
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Agentic Incident Response")


@app.get("/health")
def health() -> dict[str, str]:
    """Check whether the platform can query its database."""
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok"}
