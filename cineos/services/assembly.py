from __future__ import annotations

from pathlib import Path

from cineos.config import settings
from cineos.media.ffmpeg import assemble_clips, duration, qc_video
from cineos.models import EditPlan, GeneratedAsset, TimelineClip


class Editor:
    def build_edit_plan(self, selected_assets: list[GeneratedAsset], shots, audio_path: Path, output_path: Path) -> EditPlan:
        by_shot = {a.shot_id: a for a in selected_assets}
        clips = []
        for shot in sorted(shots, key=lambda s: s.start):
            asset = by_shot.get(shot.id)
            if not asset:
                continue
            clips.append(TimelineClip(
                asset_path=asset.path,
                start=shot.start,
                end=shot.end,
                track=0,
                transition_in=shot.transition_in,
                transition_out=shot.transition_out,
            ))
        return EditPlan(
            width=settings.target_width,
            height=settings.target_height,
            fps=settings.fps,
            duration=max((c.end for c in clips), default=0),
            clips=clips,
            audio_path=str(audio_path),
            output_path=str(output_path),
        )

    def render(self, plan: EditPlan) -> Path:
        assets = [Path(c.asset_path) for c in sorted(plan.clips, key=lambda c: c.start)]
        out = Path(plan.output_path)
        assemble_clips(assets, Path(plan.audio_path), out, fps=plan.fps, width=plan.width, height=plan.height)
        return out

    def qc(self, output: Path) -> dict:
        result = qc_video(output)
        if not result["has_audio"]:
            raise RuntimeError("QC failed: final video has no audio")
        if result["width"] != settings.target_width or result["height"] != settings.target_height:
            raise RuntimeError(f"QC failed: expected {settings.target_width}x{settings.target_height}, got {result['width']}x{result['height']}")
        return result
