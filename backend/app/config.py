import os

DEV_MODE = os.getenv("DEV_MODE", "0") == "1"
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./khata.db" if DEV_MODE else "")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-khata-secret-change-before-deploy" if DEV_MODE else "")
JWT_EXPIRE_DAYS = 7
OTP_TTL_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
CORS_ORIGINS = [
    origin.strip() for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000" if DEV_MODE else "",
    ).split(",") if origin.strip()
]

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL must be set outside development mode.")
if not DEV_MODE and DATABASE_URL.startswith("sqlite"):
    raise RuntimeError("SQLite is for local development only; configure PostgreSQL for production.")
if len(JWT_SECRET) < 32:
    raise RuntimeError("JWT_SECRET must be at least 32 characters.")
if not DEV_MODE and not CORS_ORIGINS:
    raise RuntimeError("Set CORS_ORIGINS to the exact HTTPS frontend origin.")
if any(origin == "*" for origin in CORS_ORIGINS):
    raise RuntimeError("Wildcard CORS origins are not allowed.")

# Free-tier limits (paise-based money, counts per calendar month)
FREE_SMS_PER_MONTH = 50
