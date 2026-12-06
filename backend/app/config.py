from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables / .env file."""

    DATABASE_URL: str

    SANDBOX_DOCKER_IMAGE: str = "sentinel-sandbox:latest"
    SANDBOX_TIMEOUT_SECONDS: int = 120
    FLAKINESS_RERUNS: int = 5
    GIT_EVIDENCE_COMMIT_LIMIT: int = 10
    MAX_RETRIES: int = 3

    OPENROUTER_API_KEY: str
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    CLASSIFIER_MODEL: str = "meta-llama/llama-3.3-70b-instruct"

    API_AUTH_TOKEN: str = ""
    ALLOWED_REPOS_ROOT: str | None = None
    CORS_ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, v: object) -> list[str]:
        if isinstance(v, str):
            origins = [origin.strip() for origin in v.split(",") if origin.strip()]
        elif isinstance(v, list):
            origins = [str(origin).strip() for origin in v if str(origin).strip()]
        else:
            raise ValueError("CORS_ALLOWED_ORIGINS must be a comma-separated string or list.")
        for origin in origins:
            if origin == "*":
                raise ValueError("Wildcard '*' is not permitted in CORS_ALLOWED_ORIGINS.")
            if not (origin.startswith("http://") or origin.startswith("https://")):
                raise ValueError(f"Invalid CORS origin '{origin}': must start with http:// or https://")
        return origins

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
