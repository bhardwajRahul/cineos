from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    telegram_token: str = os.getenv("TELEGRAM_TOKEN", "")
    do_inference_api: str = os.getenv("DO_INFERENCE_API", "https://inference.do-ai.run/v1/chat/completions")
    do_model_access_key: str = os.getenv("DO_MODEL_ACCESS_KEY", "")
    vision_model: str = os.getenv("VISION_MODEL", "openai-gpt-4o")
    director_model: str = os.getenv("DIRECTOR_MODEL", "openai-gpt-4o")

    comfy_host: str = os.getenv("COMFY_HOST", "127.0.0.1:8188")
    comfy_workflow: Path = ROOT / os.getenv("COMFY_WORKFLOW", "workflows/video_minimax_h3_t2v.json")
    comfy_prompt_node: str = os.getenv("COMFY_PROMPT_NODE", "140:131")
    comfy_seed_node: str = os.getenv("COMFY_SEED_NODE", "140:129")
    comfy_duration_node: str = os.getenv("COMFY_DURATION_NODE", "140:133")
    comfy_save_node: str = os.getenv("COMFY_SAVE_NODE", "147")
    comfy_output_type: str = os.getenv("COMFY_OUTPUT_TYPE", "output")

    ytdlp_proxy_url: str = os.getenv("YTDLP_PROXY_URL", "")
    ytdlp_cookie_file: str = os.getenv("YTDLP_COOKIE_FILE", "")

    work_root: Path = ROOT / os.getenv("WORK_ROOT", "youtube_assets")
    fps: int = int(os.getenv("FPS", "24"))
    target_width: int = int(os.getenv("TARGET_WIDTH", "1080"))
    target_height: int = int(os.getenv("TARGET_HEIGHT", "1920"))
    # Director-controlled shot durations. Every generated shot is kept within this range.
    # These replace the old 2-6s defaults while preserving the existing setting names for compatibility.
    default_segment_seconds: float = float(os.getenv("DEFAULT_SEGMENT_SECONDS", "7"))
    output_duration_seconds: float = float(os.getenv("OUTPUT_DURATION_SECONDS", "15"))
    min_segment_seconds: float = float(os.getenv("MIN_SEGMENT_SECONDS", "5"))
    max_segment_seconds: float = float(os.getenv("MAX_SEGMENT_SECONDS", "10"))
    frame_interval_seconds: float = float(os.getenv("FRAME_INTERVAL_SECONDS", "2"))

    director_use_llm: bool = env_bool("DIRECTOR_USE_LLM", True)
    director_max_shots: int = int(os.getenv("DIRECTOR_MAX_SHOTS", "18"))
    candidates_per_shot: int = int(os.getenv("CANDIDATES_PER_SHOT", "2"))
    min_asset_score: int = int(os.getenv("MIN_ASSET_SCORE", "72"))

    music_auto_select: bool = env_bool("MUSIC_AUTO_SELECT", True)
    music_enable_pixabay: bool = env_bool("MUSIC_ENABLE_PIXABAY", True)
    music_enable_creatormix: bool = env_bool("MUSIC_ENABLE_CREATORMIX", True)
    music_source_gain_db: float = float(os.getenv("MUSIC_SOURCE_GAIN_DB", "-3"))
    music_original_gain_db: float = float(os.getenv("MUSIC_ORIGINAL_GAIN_DB", "-18"))
    music_duck_original_db: float = float(os.getenv("MUSIC_DUCK_ORIGINAL_DB", "-24"))
    music_duck_enabled: bool = env_bool("MUSIC_DUCK_ENABLED", True)
    pixabay_catalog: Path = ROOT / os.getenv("PIXABAY_CATALOG", "music_catalog/pixabay.json")
    creatormix_catalog: Path = ROOT / os.getenv("CREATORMIX_CATALOG", "music_catalog/creatormix.json")

    youtube_upload_enabled: bool = env_bool("YOUTUBE_UPLOAD_ENABLED", False)
    youtube_client_secret_file: Path = ROOT / os.getenv("YOUTUBE_CLIENT_SECRET_FILE", "client_secret.json")
    youtube_token_file: Path = ROOT / os.getenv("YOUTUBE_TOKEN_FILE", "youtube_token.json")
    youtube_privacy: str = os.getenv("YOUTUBE_PRIVACY", "private")
    youtube_category_id: str = os.getenv("YOUTUBE_CATEGORY_ID", "22")


settings = Settings()
