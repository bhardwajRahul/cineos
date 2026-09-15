from __future__ import annotations
from .catalog import CatalogProvider
from cineos.music.models import MusicBrief, MusicTrack

class PixabayProvider(CatalogProvider):
    """Pixabay music adapter backed by a local catalog.

    Pixabay's public Developer API documents image/video endpoints, not a music-search API, and
    Pixabay's current terms prohibit unauthorized automated data extraction. Therefore CineOS does
    not scrape Pixabay. The catalog can contain tracks downloaded directly from the official site.
    """
    def __init__(self, catalog_path):
        super().__init__("pixabay", catalog_path)
