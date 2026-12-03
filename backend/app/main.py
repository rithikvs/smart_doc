from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# Load configuration and initialize logging before importing API routers/services
from app.core.config import settings
from app.core.logging import setup_logging
from app.api import chat, documents, health

logger = setup_logging(settings.LOG_LEVEL)

app = FastAPI(title=settings.APP_TITLE, version=settings.APP_VERSION)

cors_origins = settings.cors_origins
allow_credentials = cors_origins != ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(health.router, tags=["health"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(documents.router, prefix="/api/documents", tags=["documents"])

if __name__ == "__main__":
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
