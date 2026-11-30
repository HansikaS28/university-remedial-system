from pydantic_settings import BaseSettings
from typing import List
import os

backend_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
default_db_path = os.path.join(backend_root, "university_remedial.db").replace("\\", "/")

class Settings(BaseSettings):
    PROJECT_NAME: str = "Automated Student Performance Analysis and Remedial Class Management System"
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "super-secret-university-remedial-key-change-in-prod-2026")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    
    # Database - absolute path guarantees consistency regardless of CWD
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{default_db_path}")
    
    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*"
    ]
    
    # Uploads
    UPLOAD_DIR: str = os.path.join(backend_root, "uploads")
    
    class Config:
        case_sensitive = True
        env_file = ".env"

settings = Settings()

# Ensure upload directory exists
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
