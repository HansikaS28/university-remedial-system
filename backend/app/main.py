from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import Base, engine, SessionLocal, ensure_schema_updates
from app.api.api import api_router
from app.models.models import User
import os

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="Automated Student Performance Analysis and Remedial Class Management System REST API",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc"
)

# CORS setup: allow explicit origins, localhost dev, and any *.vercel.app deployment
cors_origins = [str(o).rstrip("/") for o in settings.BACKEND_CORS_ORIGINS if o]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=r"^https:\/\/.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API
app.include_router(api_router, prefix=settings.API_V1_STR)

@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    ensure_schema_updates(engine)
    db = SessionLocal()
    try:
        user_exists = db.query(User).first()
        if not user_exists:
            from app.utils.seed_data import seed_data, generate_sample_files
            seed_data()
            if settings.ENVIRONMENT.lower() != "production":
                generate_sample_files()
    except Exception as e:
        print(f"Warning during seed: {e}")
        if settings.ENVIRONMENT.lower() == "production":
            raise
    finally:
        db.close()

@app.get("/")
def root():
    return {
        "title": settings.PROJECT_NAME,
        "status": "online",
        "docs": f"{settings.API_V1_STR}/docs",
        "api_prefix": settings.API_V1_STR
    }

@app.get("/health")
def health_check():
    return {"status": "healthy"}
