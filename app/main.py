"""API mínima de incidencias; la conexión se configura al atender peticiones."""
from datetime import datetime
from functools import lru_cache
from typing import Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import database_url, make_engine
from app.models import Comment, Incident, User
from app.monitoring import install_monitoring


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


class CommentCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "user_id": 1, "comment": "Revisando la incidencia",
    }]})

    user_id: int
    comment: str


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, json_schema_extra={"examples": [{
        "id": 1, "incident_id": 1, "user_id": 1,
        "comment": "Revisando la incidencia", "created_at": "2026-12-11T12:00:00Z",
    }]})

    id: int
    incident_id: int
    user_id: int
    comment: str
    created_at: datetime


class CommentNotFound(BaseModel):
    detail: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class HealthRead(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "unavailable"]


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


@app.get(
    "/api/incidents/{incident_id}/comments", response_model=list[CommentRead],
    summary="Listar comentarios de una incidencia por id ascendente",
    responses={404: {"model": IncidentNotFound, "description": "Incidencia no encontrada"}},
)
def list_comments(incident_id: int):
    with Session(get_engine()) as session:
        if session.get(Incident, incident_id) is None:
            raise HTTPException(status_code=404, detail="Incidencia no encontrada")
        comments = session.scalars(
            select(Comment).where(Comment.incident_id == incident_id).order_by(Comment.id)
        )
        return [CommentRead.model_validate(comment) for comment in comments]


@app.post(
    "/api/incidents/{incident_id}/comments", response_model=CommentRead, status_code=201,
    summary="Crear un comentario en una incidencia",
    responses={404: {
        "model": CommentNotFound, "description": "Incidencia o usuario no encontrado",
        "content": {"application/json": {"examples": {
            "incident": {"value": {"detail": "Incidencia no encontrada"}},
            "user": {"value": {"detail": "Usuario no encontrado"}},
        }}},
    }},
)
def create_comment(incident_id: int, payload: CommentCreate):
    with Session(get_engine()) as session:
        if session.get(Incident, incident_id) is None:
            raise HTTPException(status_code=404, detail="Incidencia no encontrada")
        if session.get(User, payload.user_id) is None:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")
        comment = Comment(incident_id=incident_id, **payload.model_dump())
        session.add(comment)
        session.commit()
        session.refresh(comment)
        return CommentRead.model_validate(comment)


def database_available() -> bool:
    try:
        with psycopg.connect(
            **database_url().translate_connect_args(username="user", database="dbname"),
            connect_timeout=2, options="-c timezone=UTC -c statement_timeout=2000",
        ) as connection:
            connection.execute("SELECT 1").fetchone()
    except (psycopg.Error, ValueError):
        return False
    return True


@app.get(
    "/health", response_model=HealthRead,
    summary="Comprobar API y disponibilidad de PostgreSQL",
    responses={503: {"model": HealthRead, "description": "Base de datos no disponible o configuración inválida"}},
)
def health(response: Response):
    if not database_available():
        response.status_code = 503
        return HealthRead(status="error", database="unavailable")
    return HealthRead(status="ok", database="ok")


@app.get(
    "/api/users", response_model=list[UserRead],
    summary="Listar usuarios existentes para seleccionar el autor de comentarios",
)
def list_users():
    with Session(get_engine()) as session:
        users = session.scalars(select(User).order_by(User.name, User.id))
        return [UserRead.model_validate(user) for user in users]


install_monitoring(app, database_available)
