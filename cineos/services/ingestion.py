from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import yt_dlp

from cineos.config import settings
from cineos.media.ffmpeg import extract_audio, extract_frames


def validate_youtube_url(url: str) -> bool:
    return "youtube.com/" in url or "youtu.be/" in url


class Ingestor:
    def ingest(self, url: str, job_dir: Path) -> tuple[Path, Path, list[Path]]:
        job_dir.mkdir(parents=True, exist_ok=True)
        source = job_dir / "source.mp4"
        audio = job_dir / "source_audio.wav"
        frames_dir = job_dir / "frames"

        video_opts = {
            "format": "bestvideo[ext=mp4]/bestvideo",
            "outtmpl": str(source),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }
        audio_opts = {
            "format": "bestaudio/best",
            "outtmpl": str(job_dir / "source_audio.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "postprocessors": [{"key":"FFmpegExtractAudio","preferredcodec":"wav","preferredquality":"0"}],
        }
        if settings.ytdlp_proxy_url:
            video_opts["proxy"] = settings.ytdlp_proxy_url
            audio_opts["proxy"] = settings.ytdlp_proxy_url
        if settings.ytdlp_cookie_file:
            cookie = Path(settings.ytdlp_cookie_file)
            if cookie.exists():
                video_opts["cookiefile"] = str(cookie)
                audio_opts["cookiefile"] = str(cookie)

        with yt_dlp.YoutubeDL(video_opts) as ydl:
            ydl.download([url])
        with yt_dlp.YoutubeDL(audio_opts) as ydl:
            ydl.download([url])

        # yt-dlp's WAV postprocessor should have produced this exact path; find fallback if the extension changed.
        if not audio.exists():
            candidates = sorted(job_dir.glob("source_audio.*"))
            wavs = [p for p in candidates if p.suffix.lower() == ".wav"]
            if wavs:
                shutil.move(str(wavs[0]), str(audio))
            elif candidates:
                extract_audio(candidates[0], audio)

        frames = extract_frames(source, frames_dir, settings.frame_interval_seconds)
        return source, audio, frames


def new_job_dir() -> Path:
    job_id = uuid4().hex[:12]
    path = settings.work_root / job_id
    path.mkdir(parents=True, exist_ok=True)
    return path
