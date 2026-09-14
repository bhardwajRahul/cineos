from __future__ import annotations

import base64
import json
from pathlib import Path

import requests

from cineos.config import settings
from cineos.models import FrameObservation


class VisionAnalyzer:
    def __init__(self):
        self.session = requests.Session()

    def analyze_frames(self, frame_paths: list[Path], interval: float = 2.0) -> list[FrameObservation]:
        observations = []
        if not settings.do_model_access_key:
            print("[vision] DO_MODEL_ACCESS_KEY not configured; skipping remote vision analysis")
            return observations
        for idx, path in enumerate(frame_paths):
            try:
                observations.append(self.analyze_frame(path, idx * interval))
            except Exception as exc:
                print(f"[vision] failed {path.name}: {exc}")
        return observations

    def analyze_frame(self, image_path: str | Path, timestamp: float = 0.0) -> FrameObservation:
        p = Path(image_path)
        img_b64 = base64.b64encode(p.read_bytes()).decode("utf-8")
        system = """You are a cinematography analyst. Analyze this reference frame for an autonomous music-video remix engine.
Return ONLY JSON with: environment, time_of_day, subjects (array), composition, lighting (array), palette (array), camera_hint, energy (0-100), visual_motifs (array).
Do not write a video-generation prompt. Observe what is visible and be concise."""
        payload = {
            "model": settings.vision_model,
            "messages": [{"role":"system","content":system},{"role":"user","content":[
                {"type":"text","text":"Analyze this frame."},
                {"type":"image_url","image_url":{"url":f"data:image/jpeg;base64,{img_b64}"}},
            ]}],
            "temperature": 0.2,
            "max_completion_tokens": 500,
        }
        r = self.session.post(settings.do_inference_api, headers=self._headers(), json=payload, timeout=120)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"].strip()
        text = text.removeprefix("```json").removesuffix("```").strip()
        data = json.loads(text)
        return FrameObservation(timestamp=timestamp, image_path=str(p), **data)

    @staticmethod
    def _headers():
        return {"Authorization": f"Bearer {settings.do_model_access_key}", "Content-Type": "application/json"}


class AssetEvaluator:
    """Optional vision-based candidate scorer. It uses a sampled middle frame to keep cost bounded."""
    def __init__(self):
        self.session = requests.Session()

    def score(self, asset_path: str | Path, prompt: str, ffmpeg_extract_frame) -> dict[str, float]:
        preview = ffmpeg_extract_frame(asset_path)
        img_b64 = base64.b64encode(Path(preview).read_bytes()).decode("utf-8")
        system = """Score this generated video preview against the requested shot prompt. Return ONLY JSON:
{"prompt_alignment":0-100,"visual_quality":0-100,"motion_quality":0-100,"artifact_score":0-100}.
artifact_score is higher when there are fewer visible artifacts. Be strict."""
        payload = {
            "model": settings.vision_model,
            "messages": [{"role":"system","content":system},{"role":"user","content":[
                {"type":"text","text":f"Requested shot:\n{prompt}"},
                {"type":"image_url","image_url":{"url":f"data:image/jpeg;base64,{img_b64}"}},
            ]}],
            "temperature": 0.1,
            "max_completion_tokens": 300,
        }
        r = self.session.post(settings.do_inference_api, headers=self._headers(), json=payload, timeout=120)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"].strip().removeprefix("```json").removesuffix("```").strip()
        return json.loads(text)

    @staticmethod
    def weighted(scores: dict[str, float]) -> float:
        return round(
            0.35 * scores.get("prompt_alignment", 0)
            + 0.25 * scores.get("visual_quality", 0)
            + 0.25 * scores.get("motion_quality", 0)
            + 0.15 * scores.get("artifact_score", 0), 2
        )

    @staticmethod
    def _headers():
        return {"Authorization": f"Bearer {settings.do_model_access_key}", "Content-Type": "application/json"}
