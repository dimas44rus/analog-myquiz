from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.health import router as health_router
from app.api.v1.sessions import router as sessions_router
from app.api.v1.websocket import router as websocket_router


def create_app() -> FastAPI:
    application = FastAPI(
        title="Analog MyQuiz API",
        version="0.1.0",
        description="Real-time quiz platform MVP API",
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
    return application


app = create_app()
