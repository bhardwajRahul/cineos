from __future__ import annotations

import asyncio
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cineos.config import settings
from cineos.director import CinematicDirector
from cineos.media.analysis import analyze_audio
from cineos.media.ffmpeg import extract_frames
from cineos.models import GeneratedAsset
from cineos.services.assembly import Editor
from cineos.services.ingestion import Ingestor, new_job_dir
from cineos.services.vision import AssetEvaluator, VisionAnalyzer
from cineos.services.youtube import YouTubeUploader
from cineos.music import MusicScout
from cineos.comfy import ComfyUIClient


class Pipeline:
    def __init__(self):
        self.ingestor = Ingestor()
        self.vision = VisionAnalyzer()
        self.director = CinematicDirector()
        self.comfy = ComfyUIClient()
        self.editor = Editor()
        self.evaluator = AssetEvaluator()
        self.music = MusicScout()
        self.pool = ThreadPoolExecutor(max_workers=1)  # one H100 render stream by default

    async def run(self, url: str, status=None, concept: str | None = None) -> dict:
        loop = asyncio.get_running_loop()
        job_dir = new_job_dir()
        try:
            await self._status(status, "📥 [1/8] Downloading source and extracting audio/frames…")
            source, audio, frames = await loop.run_in_executor(self.pool, self.ingestor.ingest, url, job_dir)

            await self._status(status, f"👁️ [2/8] Analyzing {len(frames)} reference frames…")
            observations = await loop.run_in_executor(self.pool, self.vision.analyze_frames, frames, settings.frame_interval_seconds)

            await self._status(status, "🎵 [3/8] Detecting BPM, beats and energy sections…")
            beat_map = await loop.run_in_executor(self.pool, analyze_audio, audio)

            source_duration = await loop.run_in_executor(self.pool, self._probe_duration, source)
            target_duration = min(source_duration, settings.output_duration_seconds) if settings.output_duration_seconds > 0 else source_duration
            observations = [o for o in observations if o.timestamp < target_duration + settings.frame_interval_seconds]
            beat_map = beat_map.model_copy(update={"beats":[b for b in beat_map.beats if b < target_duration], "downbeats":[b for b in beat_map.downbeats if b < target_duration], "sections":[s for s in beat_map.sections if s.get("start",0) < target_duration]})
            await self._status(status, "🎧 [4/9] Music Director is scouting a soundtrack before locking the edit…")
            music_selection = None
            if settings.music_auto_select:
                brief = await loop.run_in_executor(self.pool, self.director.create_music_brief, observations, beat_map, target_duration, concept)
                try:
                    music_selection = await loop.run_in_executor(self.pool, self.music.select, brief, job_dir)
                    # The selected soundtrack now drives the shot timing instead of the source audio.
                    beat_map = type(beat_map).model_validate(music_selection.beat_map)
                    (job_dir / "music_brief.json").write_text(brief.model_dump_json(indent=2), encoding="utf-8")
                    (job_dir / "music_selection.json").write_text(music_selection.model_dump_json(indent=2), encoding="utf-8")
                    await self._status(status, f"🎵 Selected {music_selection.track.title} — {music_selection.track.provider}, {beat_map.bpm:.1f} BPM")
                except Exception as exc:
                    await self._status(status, f"⚠️ Music auto-selection unavailable; using source audio ({exc})")
            await self._status(status, "🎬 [5/9] Director is building the shot list and transitions…")
            plan = await loop.run_in_executor(self.pool, self.director.create_plan, observations, beat_map, target_duration, concept, music_selection)
            (job_dir / "creative_plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")

            await self._status(status, f"🔥 [6/9] Rendering {len(plan.shots)} directed shots on H100…")
            assets = await self._render_shots(plan, job_dir, status)

            await self._status(status, "🔎 [7/9] Selecting the best candidate for each shot…")
            selected = await self._select_assets(assets, plan, status)

            await self._status(status, "🎞️ [8/9] Building timeline and assembling final video…")
            edit_plan = self.editor.build_edit_plan(selected, plan.shots, audio, job_dir / "final_output.mp4", plan.music)
            (job_dir / "edit_plan.json").write_text(edit_plan.model_dump_json(indent=2), encoding="utf-8")
            final = await loop.run_in_executor(self.pool, self.editor.render, edit_plan)

            await self._status(status, "🧪 [9/9] Running final QC…")
            qc = await loop.run_in_executor(self.pool, self.editor.qc, final)
            (job_dir / "qc.json").write_text(json.dumps(qc, indent=2), encoding="utf-8")

            youtube_url = None
            if settings.youtube_upload_enabled:
                await self._status(status, "☁️ [9/9] Uploading final render to YouTube…")
                youtube_url = await loop.run_in_executor(
                    self.pool,
                    YouTubeUploader().upload,
                    final,
                    plan.title,
                    (
                        f"Autonomous cinematic remix generated by CineOS.\nSource: {url}"
                        + (f"\nMusic: {plan.music.track.title} — {plan.music.track.artist}" if plan.music else "")
                        + (f"\n{plan.music.track.attribution}" if plan.music and plan.music.track.attribution else "")
                    ),
                    ["cinematic", "ai", "musicvideo", "remix"],
                )

            return {"job_dir": str(job_dir), "source":str(source), "audio":str(audio), "final":str(final), "qc":qc, "plan":plan.model_dump(), "youtube_url":youtube_url}
        except Exception:
            # Keep failed job artifacts for debugging. Do not delete the job directory.
            raise

    async def _render_shots(self, plan, job_dir: Path, status=None) -> list[GeneratedAsset]:
        render_dir = job_dir / "generated"
        render_dir.mkdir(exist_ok=True)
        assets = []
        for i, shot in enumerate(plan.shots):
            for candidate in range(shot.candidates):
                path = render_dir / f"{shot.id}_candidate_{candidate:02d}.mp4"
                prompt = shot.prompt
                if candidate:
                    prompt += f", alternate creative variation {candidate}, preserve the same shot intent"
                await self._status(status, f"🔥 [5/8] H100 render {i+1}/{len(plan.shots)} — {shot.id} candidate {candidate+1}/{shot.candidates}")
                seed = (shot.seed + candidate) if shot.seed else None
                await asyncio.get_running_loop().run_in_executor(self.pool, self.comfy.render, prompt, shot.duration, path, seed)
                assets.append(GeneratedAsset(shot_id=shot.id, candidate_index=candidate, path=str(path)))
        return assets

    async def _select_assets(self, assets, plan, status=None):
        by_shot = {}
        for asset in assets:
            by_shot.setdefault(asset.shot_id, []).append(asset)
        selected = []
        for shot in plan.shots:
            candidates = by_shot.get(shot.id, [])
            best = None
            for asset in candidates:
                try:
                    scores = await asyncio.get_running_loop().run_in_executor(self.pool, self._score_asset, asset.path, shot.prompt)
                    asset.prompt_alignment = scores["prompt_alignment"]
                    asset.visual_quality = scores["visual_quality"]
                    asset.motion_quality = scores["motion_quality"]
                    asset.artifact_score = scores["artifact_score"]
                    asset.score = self.evaluator.weighted(scores)
                except Exception as exc:
                    # A vision scoring outage should not kill the whole video. Use a neutral fallback score.
                    asset.score = 70
                    print(f"[evaluator] {asset.path}: {exc}")
                if best is None or asset.score > best.score:
                    best = asset
            if best:
                best.selected = True
                selected.append(best)
                await self._status(status, f"✅ Selected {shot.id}: candidate {best.candidate_index} score {best.score}")
        return selected

    @staticmethod
    def _score_asset(asset_path, prompt):
        # Extract a middle frame for a low-cost visual check.
        import tempfile
        from cineos.media.ffmpeg import run
        from pathlib import Path
        preview = Path(tempfile.gettempdir()) / (Path(asset_path).stem + "_preview.jpg")
        run(["ffmpeg", "-y", "-sseof", "-0.5", "-i", asset_path, "-frames:v", "1", "-q:v", "3", str(preview)])
        return AssetEvaluator().score(asset_path, prompt, lambda _p: preview)

    @staticmethod
    def _probe_duration(path):
        from cineos.media.ffmpeg import duration
        return duration(path)

    @staticmethod
    async def _status(msg, text):
        if msg is None:
            return
        try:
            await msg.edit_text(text)
        except Exception:
            pass


def job_preview_frame(video_path: str) -> str:
    """Extract one representative frame beside the generated video."""
    import subprocess
    p = Path(video_path)
    out = p.with_suffix(".preview.jpg")
    subprocess.run(["ffmpeg", "-y", "-sseof", "-0.5", "-i", str(p), "-frames:v", "1", "-q:v", "2", str(out)], check=True, capture_output=True)
    return str(out)
