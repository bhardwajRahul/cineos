from __future__ import annotations
from pathlib import Path
from cineos.config import settings, ROOT
from cineos.music.models import MusicBrief, MusicSelection, MusicTrack
from cineos.music.providers.creatormix import CreatorMixProvider
from cineos.music.providers.pixabay import PixabayProvider
from cineos.media.analysis import analyze_audio

class MusicScout:
    def __init__(self):
        self.providers = []
        if settings.music_enable_pixabay:
            self.providers.append(PixabayProvider(settings.pixabay_catalog))
        if settings.music_enable_creatormix:
            self.providers.append(CreatorMixProvider(settings.creatormix_catalog))

    def search(self, brief: MusicBrief, limit_per_provider: int = 6) -> list[MusicTrack]:
        candidates = []
        for provider in self.providers:
            try:
                candidates.extend(provider.search(brief, limit_per_provider))
            except Exception as exc:
                print(f"[music] {provider.name} search failed: {exc}")
        return sorted(candidates, key=lambda x: x.score, reverse=True)

    def select(self, brief: MusicBrief, job_dir: Path) -> MusicSelection:
        candidates = self.search(brief)
        if not candidates:
            raise RuntimeError(
                "No music candidates found. Add tracks to music_catalog/pixabay.json or "
                "music_catalog/creatormix.json, or disable automatic music selection."
            )
        for track in candidates:
            if track.local_path:
                candidate_path = Path(track.local_path)
                if not candidate_path.is_absolute():
                    candidate_path = ROOT / candidate_path
                if candidate_path.exists():
                    track.local_path = str(candidate_path)
                    selected = track
                    break
        else:
            raise RuntimeError("Music candidates were found, but none has a local_path pointing to a downloaded audio file.")

        music_dir = job_dir / "music"
        music_dir.mkdir(parents=True, exist_ok=True)
        destination = music_dir / "selected_music.wav"
        from cineos.media.ffmpeg import transcode_audio
        transcode_audio(selected.local_path, destination, seconds=brief.duration_seconds, loop=True)
        selected.local_path = str(destination)
        beat_map = analyze_audio(destination)
        (music_dir / "selected_music.json").write_text(selected.model_dump_json(indent=2), encoding="utf-8")
        return MusicSelection(brief=brief, track=selected, beat_map=beat_map.model_dump())
