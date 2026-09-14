from __future__ import annotations

"""Optional DaVinci Resolve scripting adapter.

The main pipeline deliberately uses FFmpeg because it works headlessly on the H100 host.
This adapter gives you a clean seam for a local Resolve MCP/bridge running on the RTX 3060.
"""

from pathlib import Path


class DaVinciResolveAdapter:
    def __init__(self, resolve=None):
        self.resolve = resolve

    def connect(self):
        if self.resolve is not None:
            return self.resolve
        try:
            import DaVinciResolveScript as dvr_script
        except ImportError as exc:
            raise RuntimeError("DaVinci Resolve scripting module is not on PYTHONPATH") from exc
        resolve = dvr_script.scriptapp("Resolve")
        if resolve is None:
            raise RuntimeError("Could not connect to DaVinci Resolve")
        self.resolve = resolve
        return resolve

    def create_timeline(self, name: str, width: int, height: int, fps: int):
        resolve = self.connect()
        project_manager = resolve.GetProjectManager()
        project = project_manager.GetCurrentProject()
        if project is None:
            project = project_manager.CreateProject(name)
        project.SetSetting("timelineFrameRate", str(fps))
        project.SetSetting("timelineResolutionWidth", str(width))
        project.SetSetting("timelineResolutionHeight", str(height))
        media_pool = project.GetMediaPool()
        timeline = media_pool.CreateEmptyTimeline(name)
        if timeline is None:
            raise RuntimeError("Resolve could not create timeline")
        return project, media_pool, timeline

    def import_and_append(self, media_pool, timeline, media_paths: list[Path]):
        media_items = media_pool.ImportMedia([str(p) for p in media_paths])
        if not media_items:
            raise RuntimeError("Resolve imported no media")
        ok = media_pool.AppendToTimeline(media_items)
        if not ok:
            raise RuntimeError("Resolve failed to append media")
        return media_items
