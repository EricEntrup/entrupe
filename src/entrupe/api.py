import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from .agent import get_agent
from .resume import tailor
from .sources import document_paths, github_tools

STATIC_DIR = Path(__file__).resolve().parent / "static"


async def expire_sessions():
    while True:
        await asyncio.sleep(60)
        if get_agent.cache_info().currsize:
            await asyncio.to_thread(get_agent().expire_idle)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(expire_sessions())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET") or secrets.token_hex(32),
    same_site="lax",
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20_000)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def landing():
    return FileResponse(STATIC_DIR / "landing.html")


@app.get("/eric")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/resume")
def resume(body: ChatRequest):
    return tailor(body.message)


@app.post("/api/chat")
def chat(
    request: Request,
    body: ChatRequest,
    agent=Depends(get_agent),
):
    thread_id = request.session.setdefault(
        "thread_id",
        uuid4().hex,
    )

    return {"response": agent.ask(body.message, thread_id)}


@app.post("/api/reset")
def reset(request: Request, agent=Depends(get_agent)):
    if thread_id := request.session.get("thread_id"):
        agent.reset(thread_id)
    request.session["thread_id"] = uuid4().hex

    return {"status": "ok"}


@app.get("/api/sources")
def sources():
    return {name: True for name in document_paths()}


@app.get("/api/github")
def github_status():
    return {"github": github_tools() is not None}
