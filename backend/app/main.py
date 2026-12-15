import asyncio
from contextlib import asynccontextmanager

from app.api.auth import router as auth_router
from app.api.auth import signing_key
from app.api.quizzes import router as quizzes_router
from app.api.rooms import router as rooms_router
from app.api.v1.health import router as health_router
from app.api.v1.sessions import router as sessions_router
from app.api.v1.websocket import router as websocket_router
from app.db import database
from app.db.database import init_database
from app.state import manager, store
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool


async def game_clock() -> None:
    while True:
        for session, events in await store.expire_all():
            await manager.broadcast(session, events)
            if session.state.value == "FINISHED":
                ranking = session._finished_payload()["ranking"]
                await run_in_threadpool(
                    database.finish_game_session,
                    str(session.id),
                    len(session.players),
                    ranking[0]["nickname"] if ranking else None,
                    ranking,
                )
        await asyncio.sleep(0.25)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_database()
    signing_key()
    clock_task = asyncio.create_task(game_clock())
    try:
        yield
    finally:
        clock_task.cancel()
        await asyncio.gather(clock_task, return_exceptions=True)


def create_app() -> FastAPI:
    application = FastAPI(
        title="Analog MyQuiz API",
        version="0.1.0",
        description="Real-time quiz platform MVP API",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(sessions_router, prefix="/api/v1")
    application.include_router(websocket_router, prefix="/api/v1")
    application.include_router(quizzes_router, prefix="/api")
    application.include_router(rooms_router, prefix="/api")
    application.include_router(auth_router, prefix="/api")
    return application


app = create_app()
