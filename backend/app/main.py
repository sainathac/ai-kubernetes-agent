from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.api.clusters import router as clusters_router
from app.api.health import router as health_router
from app.api.investigate import router as investigate_router
from app.core.config import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Starting ai-kubernetes-agent backend")
    logger.info(f"KUBECONFIG_PATH={settings.kubeconfig_path or '(unset)'}")
    yield
    logger.info("Shutting down ai-kubernetes-agent backend")


app = FastAPI(title="AI Kubernetes Agent", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(investigate_router)
app.include_router(clusters_router)
