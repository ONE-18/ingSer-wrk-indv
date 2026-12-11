"""API mínima de incidencias; la conexión se configura al atender peticiones."""
from datetime import datetime
from functools import lru_cache
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db import make_engine
from app.models import Incident


class IncidentCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "title": "No se puede imprimir", "description": "La impresora no responde",
        "priority": "medium", "status": "open",
    }]})

    title: str
    description: str
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    status: Literal["open", "in_progress", "resolved", "closed"] = "open"


class IncidentRead(IncidentCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class IncidentNotFound(BaseModel):
    detail: str = "Incidencia no encontrada"


app = FastAPI(title="ServiceDesk", version="0.1.0")


@lru_cache(maxsize=1)
def get_engine():
    return make_engine()


@app.post(
    "/api/incidents", response_model=IncidentRead, status_code=201,
    summary="Crear una incidencia",
)
def create_incident(payload: IncidentCreate):
    with Session(get_engine()) as session:
        incident = Incident(**payload.model_dump())
        session.add(incident)
        session.commit()
        session.refresh(incident)
        return IncidentRead.model_validate(incident)


@app.get(
    "/api/incidents/{incident_id}", response_model=IncidentRead,
    summary="Consultar una incidencia",
    responses={404: {"model": IncidentNotFound, "description": "Incidencia no encontrada"}},
)
def read_incident(incident_id: int):
    with Session(get_engine()) as session:
        incident = session.get(Incident, incident_id)
        if incident is None:
            raise HTTPException(status_code=404, detail="Incidencia no encontrada")
        return IncidentRead.model_validate(incident)
