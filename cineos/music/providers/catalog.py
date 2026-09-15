from __future__ import annotations
import json
from pathlib import Path
from cineos.music.models import MusicBrief, MusicTrack
from .base import MusicProvider

class CatalogProvider(MusicProvider):
    def __init__(self, name: str, catalog_path: str | Path):
        self.name = name
        self.catalog_path = Path(catalog_path)

    def search(self, brief: MusicBrief, limit: int = 8) -> list[MusicTrack]:
        if not self.catalog_path.exists():
            return []
        data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        tracks = [MusicTrack.model_validate(x) for x in data.get("tracks", data if isinstance(data, list) else [])]
        scored = []
        for t in tracks:
            text = " ".join([t.title, t.artist, t.metadata.get("genre", ""), t.metadata.get("mood", ""), t.metadata.get("tags", "")]).lower()
            score = 0.0
            for token in brief.genres + brief.mood + brief.keywords:
                if token.lower() in text:
                    score += 10
            if t.bpm:
                if brief.bpm_min <= t.bpm <= brief.bpm_max:
                    score += 30
                else:
                    distance = min(abs(t.bpm - brief.bpm_min), abs(t.bpm - brief.bpm_max))
                    score += max(0, 15 - distance / 2)
            if t.duration:
                score += max(0, 10 - abs(t.duration - brief.duration_seconds) / 5)
            t.score = round(score, 2)
            scored.append(t)
        return sorted(scored, key=lambda x: x.score, reverse=True)[:limit]
