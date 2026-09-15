from __future__ import annotations
import json
from pathlib import Path
from .catalog import CatalogProvider
from cineos.music.models import MusicBrief, MusicTrack

class CreatorMixProvider(CatalogProvider):
    """CreatorMix adapter backed by a user-maintained catalog exported from the official site.

    CreatorMix requires an account for downloads. We intentionally do not automate credentialed
    browser scraping or bypass site controls. Once a track is downloaded, put its metadata in the
    catalog and CineOS can select/mix it automatically.
    """
    def __init__(self, catalog_path: str | Path):
        super().__init__("creatormix", catalog_path)

    def search(self, brief: MusicBrief, limit: int = 8) -> list[MusicTrack]:
        return super().search(brief, limit)
