from __future__ import annotations
from abc import ABC, abstractmethod
from cineos.music.models import MusicBrief, MusicTrack

class MusicProvider(ABC):
    name: str

    @abstractmethod
    def search(self, brief: MusicBrief, limit: int = 8) -> list[MusicTrack]:
        raise NotImplementedError

    def download(self, track: MusicTrack, destination: str) -> MusicTrack:
        raise NotImplementedError(f"{self.name} does not support automated downloads")
