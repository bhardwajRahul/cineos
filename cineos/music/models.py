from __future__ import annotations
from pydantic import BaseModel, Field

class MusicBrief(BaseModel):
    mood: list[str] = Field(default_factory=list)
    genres: list[str] = Field(default_factory=list)
    bpm_min: float = 90
    bpm_max: float = 140
    energy: str = "high"
    duration_seconds: float = 15
    keywords: list[str] = Field(default_factory=list)

class MusicTrack(BaseModel):
    provider: str
    title: str
    artist: str = ""
    page_url: str
    download_url: str = ""
    local_path: str = ""
    duration: float = 0
    bpm: float = 0
    score: float = 0
    license_name: str = ""
    license_url: str = ""
    attribution: str = ""
    content_id: bool | None = None
    metadata: dict = Field(default_factory=dict)

class MusicSelection(BaseModel):
    brief: MusicBrief
    track: MusicTrack
    beat_map: dict = Field(default_factory=dict)
