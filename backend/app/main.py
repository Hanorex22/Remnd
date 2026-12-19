"""FastAPI application entry point for LifeOS."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import (
    auth,
    briefings,
    intentions,
    life,
    notepad,
    recycle_bin,
    reminders,
    resources,
    settings as settings_router,
    study,
    tasks,
    work_history,
)
from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.security import rate_limit_api
import app.models  # noqa: F401
from app.services.scheduler import start_scheduler, stop_scheduler

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title="LifeOS API – AI Personal Assistant, Smart Reminder & Study Planner",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "LifeOS API", "version": "1.0.0"}


API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(settings_router.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(tasks.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(reminders.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(study.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(briefings.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(work_history.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(life.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(recycle_bin.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(notepad.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(resources.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
app.include_router(intentions.router, prefix=API_PREFIX, dependencies=[Depends(rate_limit_api)])
