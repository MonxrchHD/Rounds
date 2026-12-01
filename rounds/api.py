from contextlib import asynccontextmanager
from typing import Literal

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel

from rounds.db import get_connection
from rounds.embedding import load_model
from rounds.tutor import tutor_turn


class SingleMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class TutorRequest(BaseModel):
    user_message: str
    history: list[SingleMessage]

class SourcePages(BaseModel):
    start_page: int
    end_page: int

class TutorResponse(BaseModel):
    reply: str
    pages: list[SourcePages]

resources = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()  # runs once, at startup
    resources["embedding_model"] = load_model()
    resources["client"] = anthropic.Anthropic()
    yield
    resources.clear()                                 # runs once, at shutdown


app = FastAPI(lifespan=lifespan)


@app.post("/turn", response_model=TutorResponse)
def turn(request: TutorRequest):
    history = [message.model_dump() for message in request.history]

    with get_connection() as conn:
        reply, results = tutor_turn(
            request.user_message,
            history,
            conn,
            resources["embedding_model"],
            resources["client"],
        )

    pages = [
        SourcePages(start_page=start_page, end_page=end_page)
        for _chunk_id, _content, start_page, end_page, _title, _score in results
    ]
    return TutorResponse(reply=reply, pages=pages)