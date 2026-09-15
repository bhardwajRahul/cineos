from __future__ import annotations

import json
import subprocess
from pathlib import Path


def run(cmd: list[str], *, cwd: str | Path | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr[-4000:]}")
    return proc


def probe(path: str | Path) -> dict:
    proc = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    return json.loads(proc.stdout)


def duration(path: str | Path) -> float:
    data = probe(path)
    return float(data["format"]["duration"])


def extract_audio(video_path: str | Path, audio_path: str | Path) -> None:
    run([
        "ffmpeg", "-y", "-i", str(video_path), "-vn", "-ac", "2", "-ar", "48000",
        "-c:a", "pcm_s16le", str(audio_path)
    ])



def transcode_audio(src: str | Path, dst: str | Path, seconds: float | None = None, loop: bool = False) -> None:
    cmd = ["ffmpeg", "-y"]
    if loop:
        cmd += ["-stream_loop", "-1"]
    cmd += ["-i", str(src), "-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le"]
    if seconds and seconds > 0:
        cmd += ["-t", f"{seconds:.3f}"]
    cmd.append(str(dst))
    run(cmd)


def extract_frames(video_path: str | Path, out_dir: str | Path, interval: float = 2.0) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = out_dir / "frame_%04d.jpg"
    run(["ffmpeg", "-y", "-i", str(video_path), "-vf", f"fps=1/{interval}", "-q:v", "2", str(pattern)])
    return sorted(out_dir.glob("frame_*.jpg"))


def normalize_clip(src: str | Path, dst: str | Path, width: int, height: int, fps: int) -> None:
    # Crop to the target vertical canvas without stretching. Padding is avoided because generated assets
    # are intended to fill the frame for short-form output.
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase," 
        f"crop={width}:{height},fps={fps},format=yuv420p"
    )
    run(["ffmpeg", "-y", "-i", str(src), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-movflags", "+faststart", str(dst)])


def assemble_clips(clip_paths: list[Path], audio_path: Path, output_path: Path, fps: int = 24, width: int = 1080, height: int = 1920, music_path: Path | None = None, music_gain_db: float = -3, source_gain_db: float = -18, duck_original: bool = True) -> None:
    if not clip_paths:
        raise ValueError("No video clips to assemble")

    # Normalize each generated clip first so concat demuxer is reliable.
    normalized_dir = output_path.parent / "normalized"
    normalized_dir.mkdir(parents=True, exist_ok=True)
    normalized: list[Path] = []
    for i, clip in enumerate(clip_paths):
        target = normalized_dir / f"clip_{i:04d}.mp4"
        normalize_clip(clip, target, width, height, fps)
        normalized.append(target)

    manifest = output_path.parent / "clip_list.txt"
    with manifest.open("w", encoding="utf-8") as f:
        for clip in normalized:
            f.write(f"file '{clip.as_posix()}'\n")

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(manifest)]
    if music_path:
        cmd += ["-i", str(music_path), "-i", str(audio_path)]
        # Music is the primary soundtrack; source audio is retained quietly underneath.
        source_filter = f"[2:a]volume={source_gain_db}dB[orig]"
        music_filter = f"[1:a]volume={music_gain_db}dB[music]"
        if duck_original:
            # Conservative fixed ducking keeps dialogue/ambient texture audible without
            # trying to infer speech regions at render time.
            source_filter = f"[2:a]volume={source_gain_db}dB[orig]"
        filter_complex = f"{music_filter};{source_filter};[music][orig]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        cmd += ["-filter_complex", filter_complex, "-map", "0:v:0", "-map", "[aout]"]
    else:
        cmd += ["-i", str(audio_path), "-map", "0:v:0", "-map", "1:a:0"]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(output_path)]
    run(cmd)


def trim_to_duration(src: str | Path, dst: str | Path, seconds: float) -> None:
    run(["ffmpeg", "-y", "-i", str(src), "-t", f"{seconds:.3f}", "-c", "copy", str(dst)])


def qc_video(path: str | Path) -> dict:
    data = probe(path)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "path": str(path),
        "duration": float(data["format"].get("duration", 0)),
        "width": video.get("width") if video else None,
        "height": video.get("height") if video else None,
        "fps": video.get("r_frame_rate") if video else None,
        "has_audio": audio is not None,
        "video_codec": video.get("codec_name") if video else None,
        "audio_codec": audio.get("codec_name") if audio else None,
    }
