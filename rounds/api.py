import time
from contextlib import asynccontextmanager
from typing import Literal

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from rounds.db import get_connection
from rounds.embedding import load_model
from rounds.events import save_event
from rounds.sessions import create_session, load_history, save_turn
from rounds.tutor import (
    OPENING_MESSAGE,
    SUGGESTED_TOPICS,
    WELCOME_MESSAGE,
    tutor_turn,
)


class StartSessionRequest(BaseModel):
    document_id: int


class StartSessionResponse(BaseModel):
    session_id: int
    welcome_message: str
    suggestions: list[str]


class TutorRequest(BaseModel):
    user_message: str


class SourcePages(BaseModel):
    start_page: int
    end_page: int


class TutorResponse(BaseModel):
    reply: str
    pages: list[SourcePages]


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class MessagesResponse(BaseModel):
    messages: list[Message]


resources = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()  # runs once, at startup
    resources["embedding_model"] = load_model()
    resources["client"] = anthropic.Anthropic()
    yield
    resources.clear()  # runs once, at shutdown


app = FastAPI(lifespan=lifespan)


@app.post("/sessions", response_model=StartSessionResponse)
def start_session(request: StartSessionRequest):
    with get_connection() as conn:
        session_id = create_session(conn, request.document_id, WELCOME_MESSAGE)
    return StartSessionResponse(
        session_id=session_id,
        welcome_message=WELCOME_MESSAGE,
        suggestions=SUGGESTED_TOPICS,
    )


@app.post("/sessions/{session_id}/turns", response_model=TutorResponse)
def turn(session_id: int, request: TutorRequest):
    with get_connection() as conn:
        history = load_history(conn, session_id)
        if not history:
            raise HTTPException(status_code=404, detail="Session not found")

        start = time.perf_counter()
        reply, results, usage = tutor_turn(
            request.user_message,
            history,
            conn,
            resources["embedding_model"],
            resources["client"],
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        reply_index = save_turn(conn, session_id, request.user_message, reply)
        save_event(conn, session_id, reply_index, latency_ms, usage, results)

    pages = [
        SourcePages(start_page=start_page, end_page=end_page)
        for _chunk_id, _content, start_page, end_page, _title, _score in results
    ]
    return TutorResponse(reply=reply, pages=pages)


ALLOWED_ORIGINS = [
    "http://localhost:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/sessions/{session_id}/messages", response_model=MessagesResponse)
def get_messages(session_id: int):
    with get_connection() as conn:
        history = load_history(conn, session_id)
        if not history:
            raise HTTPException(status_code=404, detail="Session not found")
    # Only the first message is internal; a student may type the same words later.
    if history[0] == {"role": "user", "content": OPENING_MESSAGE}:
        history = history[1:]
    messages = [
        Message(role=entry["role"], content=entry["content"]) for entry in history
    ]
    return MessagesResponse(messages=messages)
