from fastapi import FastAPI
from fastapi import HTTPException
from contextlib import asynccontextmanager
import asyncio
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.events import router as events_router
from app.api.capture import router as capture_router
from app.api.demo import DASHBOARD_ORIGINS, router as demo_router
from app.api.context import router as context_router
from app.api.predict import router as predict_router
from app.api.behavioral import router as behavioral_router
from app.db.database import Base, DATABASE_PATH, engine, initialize_database
import app.db.models

initialize_database(Base)

@asynccontextmanager
async def lifespan(app):
    yield
    from app.api.demo import shutdown as stop_lab
    from app.api.capture import shutdown as stop_capture
    stop_capture()
    await asyncio.to_thread(stop_lab)


app = FastAPI(
    lifespan=lifespan,
    title="NIDS API",
    description="Network Intrusion Detection System",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[*DASHBOARD_ORIGINS, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(events_router)
app.include_router(capture_router)
app.include_router(demo_router)
app.include_router(context_router)
app.include_router(predict_router)
app.include_router(behavioral_router)


@app.get("/")
def root():
    return {
        "message": "NIDS backend is running",
        "status": "ready",
    }


@app.get("/api/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="SQLite database is unavailable") from exc
    return {
        "status": "healthy",
        "service": "nids-backend",
        "database": "SQLite",
        "database_path": str(DATABASE_PATH),
    }


@app.get("/api/model")
def model_contract():
    from app.services.predictor import model_info

    return model_info()
