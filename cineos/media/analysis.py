from __future__ import annotations

from pathlib import Path

from cineos.models import BeatMap


def analyze_audio(path: str | Path) -> BeatMap:
    """Approximate beat map using librosa. Falls back to an empty beat map if analysis fails."""
    try:
        import librosa
        y, sr = librosa.load(str(path), sr=None, mono=True)
        tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr, trim=False)
        tempo_value = float(tempo.item() if hasattr(tempo, "item") else tempo)
        beats = [float(x) for x in librosa.frames_to_time(beat_frames, sr=sr)]
        # Estimate downbeats as every 4th detected beat. It is a pragmatic heuristic, not guaranteed meter.
        downbeats = beats[::4]
        duration = len(y) / sr
        sections = _energy_sections(y, sr, duration)
        return BeatMap(bpm=tempo_value, beats=beats, downbeats=downbeats, sections=sections)
    except Exception:
        return BeatMap()


def _energy_sections(y, sr: int, duration: float) -> list[dict]:
    import numpy as np
    import librosa

    rms = librosa.feature.rms(y=y)[0]
    times = librosa.frames_to_time(range(len(rms)), sr=sr)
    if len(rms) == 0:
        return []
    # 8 buckets, normalized to 0-100.
    n = min(8, max(1, int(duration / 2)))
    bounds = np.linspace(0, duration, n + 1)
    result = []
    vals = []
    for i in range(n):
        mask = (times >= bounds[i]) & (times < bounds[i + 1])
        value = float(np.mean(rms[mask])) if np.any(mask) else float(np.mean(rms))
        vals.append(value)
    lo, hi = min(vals), max(vals)
    for i, value in enumerate(vals):
        energy = 50 if hi == lo else int(round((value - lo) / (hi - lo) * 100))
        result.append({"start": round(float(bounds[i]), 3), "end": round(float(bounds[i + 1]), 3), "energy": energy})
    return result
