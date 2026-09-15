from __future__ import annotations

from typing import Literal

from cineos.music.models import MusicSelection
from pydantic import BaseModel, Field


class FrameObservation(BaseModel):
    timestamp: float
    image_path: str
    environment: str = "unknown"
    time_of_day: str = "unknown"
    subjects: list[str] = Field(default_factory=list)
    composition: str = ""
    lighting: list[str] = Field(default_factory=list)
    palette: list[str] = Field(default_factory=list)
    camera_hint: str = ""
    energy: int = 50
    visual_motifs: list[str] = Field(default_factory=list)


class BeatMap(BaseModel):
    bpm: float = 0
    beats: list[float] = Field(default_factory=list)
    downbeats: list[float] = Field(default_factory=list)
    sections: list[dict] = Field(default_factory=list)


ShotFunction = Literal[
    "ESTABLISH", "APPROACH", "REVEAL", "BUILDUP", "TRANSITION",
    "DROP", "PEAK", "RELEASE", "CLOSEUP", "ATMOSPHERE"
]


class ShotSpec(BaseModel):
    id: str
    start: float
    end: float
    function: ShotFunction
    category: str
    movement: str
    environment: str
    subject: str = ""
    prompt: str
    negative_prompt: str = ""
    energy: int = Field(50, ge=0, le=100)
    beat_anchor: str = "none"
    transition_in: str = "cut"
    transition_out: str = "cut"
    camera: str = "cinematic"
    lighting: str = "cinematic"
    seed: int | None = None
    candidates: int = 1
    duration_rationale: str = ""
    timing_basis: str = "scene"

    @property
    def duration(self) -> float:
        return max(0.01, self.end - self.start)


class CreativePlan(BaseModel):
    title: str = "Cinematic Remix"
    concept: str
    aspect_ratio: str = "9:16"
    fps: int = 24
    duration: float
    mood: list[str] = Field(default_factory=list)
    palette: list[str] = Field(default_factory=list)
    energy_curve: list[dict] = Field(default_factory=list)
    shots: list[ShotSpec] = Field(default_factory=list)
    music: MusicSelection | None = None


class GeneratedAsset(BaseModel):
    shot_id: str
    candidate_index: int
    path: str
    score: float = 0
    prompt_alignment: float = 0
    visual_quality: float = 0
    motion_quality: float = 0
    artifact_score: float = 0
    selected: bool = False


class TimelineClip(BaseModel):
    asset_path: str
    start: float
    end: float
    track: int = 0
    transition_in: str = "cut"
    transition_out: str = "cut"

    @property
    def duration(self) -> float:
        return max(0.01, self.end - self.start)


class EditPlan(BaseModel):
    width: int
    height: int
    fps: int
    duration: float
    clips: list[TimelineClip] = Field(default_factory=list)
    audio_path: str
    music_path: str = ""
    music_gain_db: float = -3
    source_audio_gain_db: float = -18
    output_path: str
