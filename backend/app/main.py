from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from app.core.config import settings
from app.core.firebase import init_firebase, is_firestore_configured
from app.core.logging import setup_logging
from app.api import auth, chat, documents, health
from app.services.document_processor import get_document_processor
from app.services.storage_service import storage_service

logger = setup_logging(settings.LOG_LEVEL)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ok, issues = settings.validate_startup()
    for issue in issues:
        logger.warning("Configuration check: %s", issue)
    if ok:
        logger.info("Configuration validation passed (environment=%s).", settings.ENVIRONMENT)

    init_firebase()

    if is_firestore_configured() and storage_service.is_configured():
        try:
            get_document_processor().recover_interrupted_jobs()
        except Exception as exc:
            logger.warning("Startup job recovery skipped: %s", exc)

    yield


app = FastAPI(title=settings.APP_TITLE, version=settings.APP_VERSION, lifespan=lifespan)

cors_origins = settings.cors_origins
cors_origin_regex = settings.cors_origin_regex
allow_credentials = bool(cors_origins) and ("*" not in cors_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=cors_origin_regex,
    allow_credentials=allow_credentials,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Origin", "X-Requested-With"],
    expose_headers=["Content-Disposition", "Content-Length", "Content-Type"],
    max_age=3600,
)

app.include_router(health.router, tags=["health"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(documents.router, prefix="/api/documents", tags=["documents"])

if __name__ == "__main__":
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
