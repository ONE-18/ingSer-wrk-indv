"""API mínima de incidencias; la conexión se configura al atender peticiones."""
from datetime import datetime
from functools import lru_cache
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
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


@app.get(
    "/api/incidents", response_model=list[IncidentRead],
    summary="Listar incidencias por id ascendente",
)
def list_incidents(offset: int = Query(default=0, ge=0), limit: int = Query(default=20, ge=1, le=100)):
    with Session(get_engine()) as session:
        incidents = session.scalars(select(Incident).order_by(Incident.id).offset(offset).limit(limit))
        return [IncidentRead.model_validate(incident) for incident in incidents]


@app.put(
    "/api/incidents/{incident_id}", response_model=IncidentRead,
    summary="Reemplazar una incidencia",
    responses={404: {"model": IncidentNotFound, "description": "Incidencia no encontrada"}},
)
def replace_incident(incident_id: int, payload: IncidentCreate):
    with Session(get_engine()) as session:
        incident = session.get(Incident, incident_id)
        if incident is None:
            raise HTTPException(status_code=404, detail="Incidencia no encontrada")
        for field, value in payload.model_dump().items():
            setattr(incident, field, value)
        session.commit()
        session.refresh(incident)
        return IncidentRead.model_validate(incident)


@app.delete(
    "/api/incidents/{incident_id}", status_code=204, response_class=Response,
    summary="Eliminar una incidencia y sus comentarios",
    responses={404: {"model": IncidentNotFound, "description": "Incidencia no encontrada"}},
)
def delete_incident(incident_id: int):
    with Session(get_engine()) as session:
        incident = session.get(Incident, incident_id)
        if incident is None:
            raise HTTPException(status_code=404, detail="Incidencia no encontrada")
        session.delete(incident)
        session.commit()
    return Response(status_code=204)
