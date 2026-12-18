import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException

from demo_app.api import router as demo_router
from demo_app.releases import initialize_releases
from incident_response.approval import initialize_approvals, router as approval_router
from incident_response.detector import initialize_incidents
from incident_response.evidence import router as evidence_router
from incident_response.worker import initialize_actions


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    initialize_releases()
    initialize_incidents()
    initialize_approvals()
    initialize_actions()
    yield


app = FastAPI(title="Agentic Incident Response", lifespan=lifespan)
app.include_router(demo_router)
app.include_router(evidence_router)
app.include_router(approval_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Check whether the platform can query its database."""
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok"}
