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
from app.api.predict import router as predict_router
from app.api.behavioral import router as behavioral_router
from app.db.database import Base, engine, database_health, database_error, initialize_database
import app.db.models


@asynccontextmanager
async def lifespan(app):
    import app.db.models
    initialize_database(Base)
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

from app.api.diagnostics import router as diagnostics_router
app.include_router(diagnostics_router)
app.include_router(events_router)
app.include_router(capture_router)
app.include_router(demo_router)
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
    state = database_health()
    if state["state"] != "connected":
        raise HTTPException(status_code=503, detail=state)
    return {"status": "healthy", "service": "nids-backend", "database": state}

@app.exception_handler(SQLAlchemyError)
async def database_exception(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503, content={"detail": database_error(exc)}, headers={"Retry-After": "3"})


@app.get("/api/model")
def model_contract():
    from app.services.predictor import model_info

    return model_info()
