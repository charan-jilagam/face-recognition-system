"""Health check -- intentionally not behind API-key auth so load balancers
and uptime monitors can hit it without credentials.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from api.deps import AppState, get_state
from api.schemas import HealthResponse
from app.database.models import count_embeddings, list_persons

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthResponse)
def health(state: AppState = Depends(get_state)) -> HealthResponse:
    persons = list_persons(state.engine.db_path)
    return HealthResponse(
        status="ok",
        person_count=len(persons),
        embedding_count=count_embeddings(state.engine.db_path),
    )
