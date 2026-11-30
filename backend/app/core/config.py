from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator
from typing import List, Union, Optional
import os

backend_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
default_db_path = os.path.join(backend_root, "university_remedial.db").replace("\\", "/")

class Settings(BaseSettings):
    PROJECT_NAME: str = "Automated Student Performance Analysis and Remedial Class Management System"
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "super-secret-university-remedial-key-change-in-prod-2026")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    
    # Database - local SQLite fallback or production PostgreSQL (e.g. Neon)
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{default_db_path}")
    
    # CORS - supports comma-separated string or list of origins
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    
    # Uploads - configurable or local folder
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", os.path.join(backend_root, "uploads"))
    
    # Environment mode (development / production)
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    
    # Initial production teacher credentials (required in production when database is initialized)
    INITIAL_TEACHER_USERNAME: Optional[str] = os.getenv("INITIAL_TEACHER_USERNAME", None)
    INITIAL_TEACHER_PASSWORD: Optional[str] = os.getenv("INITIAL_TEACHER_PASSWORD", None)
    INITIAL_TEACHER_EMAIL: Optional[str] = os.getenv("INITIAL_TEACHER_EMAIL", None)
    
    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def assemble_db_connection(cls, v: str) -> str:
        if isinstance(v, str) and v.startswith("postgres://"):
            # SQLAlchemy 1.4+ requires postgresql:// instead of postgres://
            return v.replace("postgres://", "postgresql://", 1)
        return v

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, (list, str)):
            return v
        return []

    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=".env",
        extra="ignore"
    )

settings = Settings()

# Ensure upload directory exists
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
