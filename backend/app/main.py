from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# Load configuration and initialize logging before importing API routers/services
from app.core.config import settings
from app.core.logging import setup_logging
from app.core.auth import init_firebase
from app.db.database import init_db
from app.api import auth, chat, documents, health
from app.services.storage_service import storage_service

logger = setup_logging(settings.LOG_LEVEL)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    init_firebase()
    if storage_service.is_configured():
        try:
            storage_service.ensure_cors_policy()
            logger.info("Neon Object Storage bucket (%s) CORS verified.", storage_service.bucket)
        except Exception as exc:
            logger.warning("Neon Object Storage CORS sync warning: %s", exc)
    yield


app = FastAPI(title=settings.APP_TITLE, version=settings.APP_VERSION, lifespan=lifespan)

cors_origins = settings.cors_origins
cors_origin_regex = settings.cors_origin_regex
allow_credentials = cors_origins != ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=cors_origin_regex,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(health.router, tags=["health"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(documents.router, prefix="/api/documents", tags=["documents"])

if __name__ == "__main__":
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
