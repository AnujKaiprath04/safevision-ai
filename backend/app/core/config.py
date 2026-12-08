"""Application settings, loaded from environment variables / .env.

All secrets come from the environment. Nothing sensitive is hard-coded:
`JWT_SECRET` has no default and the app refuses to start without it.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- General -----------------------------------------------------------
    app_name: str = "SafeVision AI"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    # Comma-separated list of allowed browser origins (CORS is locked to these).
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    # Public URL of the frontend, used to build password-reset links.
    frontend_url: str = "http://localhost:5173"

    # --- Data stores -------------------------------------------------------
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "safevision"
    redis_url: str = "redis://localhost:6379/0"

    # --- Auth --------------------------------------------------------------
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    password_reset_minutes: int = 30
    bcrypt_rounds: int = 12
    # Cookie flags for the refresh token. `secure` must be true behind HTTPS.
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # --- Rate limits (requests per window) -------------------------------
    login_rate_limit: int = 5
    login_rate_window_seconds: int = 60
    reset_rate_limit: int = 3
    reset_rate_window_seconds: int = 300

    # --- Storage (uploaded videos; snapshots and heatmaps from Phase 3) -----
    # Local folder shared by the api and vision containers. An S3/MinIO backend
    # can be added behind the same interface for cloud deployment (Phase 7).
    storage_dir: str = "./storage"
    max_upload_mb: int = 500

    # --- Vision pipeline -----------------------------------------------------
    # Fine-tuned PPE weights; if missing, the worker falls back to `fallback_model`
    # (COCO-pretrained, detects people only) and reports that in camera status.
    model_path: str = "../ml/weights/ppe-yolov8n.pt"
    fallback_model: str = "yolo26n.pt"
    detect_confidence: float = Field(0.35, ge=0.05, le=0.95)
    detect_imgsz: int = 640
    default_camera_fps: int = 5
    # How often detections are flushed to MongoDB (seconds).
    detection_flush_seconds: float = 1.0

    # --- Alert rules (Phase 3) ---------------------------------------------
    # A violation must appear in `rule_min_hits` of the last `rule_window_frames` frames.
    # Defaults at 5 FPS: seen in 6 of the last 10 frames (about 1.2 s in a 2 s window).
    rule_window_frames: int = Field(10, ge=1, le=60)
    rule_min_hits: int = Field(6, ge=1, le=60)
    # A sighting only counts towards an alert at or above this confidence.
    alert_min_confidence: float = Field(0.45, ge=0.05, le=0.99)
    # After an alert, the same person + rule stays quiet for this long.
    alert_cooldown_seconds: float = Field(60.0, ge=0, le=3600)
    # Near miss: a person's feet within this many body heights of a forklift (0 turns the rule off).
    # Body height is the person's box height, so the distance scales with how far the person is from the camera.
    near_miss_distance: float = Field(1.0, ge=0, le=5)
    # Near miss: also require the person and forklift to look about the same distance from the camera
    # (similar size, feet near the forklift's ground line), so workers far behind a forklift don't alert.
    near_miss_depth_check: bool = True
    # Pose model used to confirm falls; empty string = box-shape check only.
    fall_pose_model: str = "yolo26n-pose.pt"
    # EigenCAM heatmap for each new incident (runs in a background thread).
    enable_heatmaps: bool = True

    # --- Safety Copilot and reports (Phase 5) -------------------------------
    # Groq hosts the LLM. Without a key the Copilot still retrieves and shows sources, and reports
    # use a fixed template instead of an LLM narrative. Model ids are checked against Groq's docs:
    # the Llama 3.x models were retired on 2026-08-16; gpt-oss-120b is the recommended replacement.
    groq_api_key: SecretStr | None = None
    llm_model: str = "openai/gpt-oss-120b"
    llm_fallback_model: str = "openai/gpt-oss-20b"
    llm_timeout_seconds: float = Field(30.0, ge=1, le=120)
    # Retrieval: fastembed (ONNX, no PyTorch) downloads these from Hugging Face on first use.
    embed_model: str = "BAAI/bge-small-en-v1.5"
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-12-v2"  # 120 MB; BAAI/bge-reranker-base is 1 GB
    # Empty = embedded Chroma under STORAGE_DIR/chroma (one process); docker-compose sets the server URL.
    chroma_url: str = ""
    rag_top_k: int = Field(6, ge=1, le=20)
    max_document_mb: int = Field(20, ge=1, le=200)
    copilot_requests_per_minute: int = Field(12, ge=1, le=600)
    # Celery runs indexing and report jobs; tests and small setups can run them inline.
    celery_eager: bool = False

    # --- Shift handover (Phase 9) -------------------------------------------
    # Local start times of each shift, and the site's IANA time zone. A handover summary is written
    # automatically a few minutes after each shift ends.
    shift_starts: str = "06:00,14:00,22:00"
    site_timezone: str = "UTC"

    # --- Seed / demo -------------------------------------------------------
    seed_admin_email: str = "admin@safevision.example.com"
    seed_admin_password: str | None = None

    @field_validator("log_level")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @field_validator("shift_starts")
    @classmethod
    def _shifts(cls, v: str) -> str:
        from app.reports.handover import parse_shift_starts

        parse_shift_starts(v)
        return v

    @field_validator("site_timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        from zoneinfo import ZoneInfo

        ZoneInfo(v)
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance (one per process)."""
    return Settings()  # type: ignore[call-arg]
