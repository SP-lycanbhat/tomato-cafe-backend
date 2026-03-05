import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    PROJECT_NAME: str = "Tomato Cafe Billing System"
    MONGODB_URI: str = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    DATABASE_NAME: str = os.getenv("DATABASE_NAME", "tomato_cafe")
    
    JWT_SECRET: str = os.getenv("JWT_SECRET", "super-secret-tomato-sauce-key")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    
    ALLOWED_ORIGINS: list = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")]
    COMPANY_NAME: str = os.getenv("COMPANY_NAME", "Tomato Cafe")
    
    PFX_PASSWORD: str = os.getenv("PFX_PASSWORD", "")
    PFX_FILE_PATH: str = os.getenv("PFX_FILE_PATH", "")

settings = Settings()
