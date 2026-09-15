from __future__ import annotations

import json
import random
import re
from typing import Any

import requests

from cineos.config import settings
from cineos.director.catalog import DEFAULT_NEGATIVE, SHOT_LIBRARY, get_shot
from cineos.models import BeatMap, CreativePlan, FrameObservation, ShotSpec
from cineos.music.models import MusicBrief, MusicSelection


class CinematicDirector:
    def __init__(self):
        self._session = requests.Session()

    def create_plan(self, observations: list[FrameObservation], beat_map: BeatMap, duration: float, concept: str | None = None, music: MusicSelection | None = None) -> CreativePlan:
        if settings.director_use_llm and settings.do_model_access_key:
            try:
                return self._llm_plan(observations, beat_map, duration, concept, music)
            except Exception as exc:
                print(f"[director] LLM plan failed, using deterministic fallback: {exc}")
        return self._fallback_plan(observations, beat_map, duration, concept, music)

    def create_music_brief(self, observations: list[FrameObservation], beat_map: BeatMap, duration: float, concept: str | None = None) -> MusicBrief:
        """Create a compact soundtrack request before the shot plan is locked."""
        env = self._infer_concept(observations)
        energy = max((o.energy for o in observations), default=60)
        mood = ["cinematic", "energetic"] if energy >= 65 else ["cinematic", "dreamy"]
        genres = ["electronic", "edm", "house"] if energy >= 70 else ["electronic", "ambient", "chill"]
        if "beach" in env:
            genres = ["tropical house", "electronic", "dance"]
        elif "night" in env or "city" in env:
            genres = ["electronic", "synthwave", "house"]
        elif "concert" in env or "festival" in env:
            genres = ["edm", "electronic", "dance"]
        bpm = beat_map.bpm or (128 if energy >= 70 else 110)
        return MusicBrief(
            mood=mood, genres=genres, bpm_min=max(80, round(bpm - 8, 1)), bpm_max=min(160, round(bpm + 8, 1)),
            energy="high" if energy >= 70 else "medium", duration_seconds=duration,
            keywords=[concept or env, "music video", "cinematic"]
        )

    def _fallback_plan(self, observations, beat_map, duration, concept, music=None) -> CreativePlan:
        concept = concept or self._infer_concept(observations)
        phases = self._phases(duration, beat_map)
        shots: list[ShotSpec] = []
        for i, phase in enumerate(phases[: settings.director_max_shots]):
            name = self._select_shot(phase, observations)
            meta = get_shot(name)
            prompt = self._compose_prompt(meta["prompt"], phase, observations)
            shots.append(ShotSpec(
                id=f"shot_{i:03d}", start=phase["start"], end=phase["end"],
                function=phase["function"], category=meta["category"], movement=meta["movement"],
                environment=meta["environment"], subject=phase.get("subject", ""), prompt=prompt,
                negative_prompt=DEFAULT_NEGATIVE, energy=phase["energy"], beat_anchor=phase["beat_anchor"],
                transition_in=phase["transition_in"], transition_out=phase["transition_out"],
                camera=meta["movement"], lighting=phase.get("lighting", "cinematic"),
                seed=random.randint(1, 10**15), candidates=settings.candidates_per_shot,
            ))
        return CreativePlan(
            title="Autonomous Cinematic Remix", concept=concept, duration=duration,
            mood=["cinematic", "dynamic", "music-video"], palette=["amber", "cyan", "magenta", "deep blue"],
            energy_curve=beat_map.sections, shots=shots, music=music,
        )

    def _llm_plan(self, observations, beat_map, duration, concept, music=None):
        catalog_summary = {k: {"category": v["category"], "movement": v["movement"], "environment": v["environment"], "energy": v["energy"]} for k, v in SHOT_LIBRARY.items()}
        schema = ShotSpec.model_json_schema()
        system = """You are an expert film director and music-video editor. Create a short-form cinematic remix plan.
Use only shot names from the provided shot catalog. Treat source frames as visual references, not a frame-by-frame recipe.
Respect the source duration. Make every shot 2-6 seconds unless a transition needs less than 2 seconds; favor 0.3-1.2 second transitions only for flash/glitch/wipe effects.
Use beat anchors deliberately: none, beat, downbeat, buildup, drop. Put hard transitions on drops.
Output ONLY valid JSON matching the requested top-level structure, with a `shots` array of ShotSpec objects and no markdown fences."""
        user = {
            "concept": concept or "autonomous cinematic remix",
            "duration": duration,
            "beat_map": beat_map.model_dump(),
            "music": music.model_dump() if music else None,
            "observations": [o.model_dump() for o in observations],
            "catalog": catalog_summary,
            "max_shots": settings.director_max_shots,
            "shot_schema": schema,
        }
        payload = {
            "model": settings.director_model,
            "messages": [{"role":"system","content":system},{"role":"user","content":json.dumps(user)}],
            "temperature": 0.8,
            "max_completion_tokens": 5000,
        }
        response = self._session.post(settings.do_inference_api, headers=self._headers(), json=payload, timeout=180)
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"].strip()
        text = re.sub(r"^```(?:json)?|```$", "", text).strip()
        data = json.loads(text)
        plan = CreativePlan.model_validate({
            "title": data.get("title", "Autonomous Cinematic Remix"),
            "concept": data.get("concept", concept or "autonomous cinematic remix"),
            "aspect_ratio": data.get("aspect_ratio", "9:16"),
            "fps": data.get("fps", settings.fps),
            "duration": duration,
            "mood": data.get("mood", ["cinematic"]),
            "palette": data.get("palette", []),
            "energy_curve": data.get("energy_curve", beat_map.sections),
            "shots": data.get("shots", []),
            "music": music,
        })
        for shot in plan.shots:
            shot.prompt = self._augment_prompt_from_catalog(shot)
            shot.negative_prompt = shot.negative_prompt or DEFAULT_NEGATIVE
            shot.candidates = settings.candidates_per_shot
        return plan

    def _augment_prompt_from_catalog(self, shot: ShotSpec) -> str:
        # If the LLM puts the canonical shot name in the category, enrich it with our known visual vocabulary.
        if shot.category in SHOT_LIBRARY:
            return f"{shot.prompt}, {SHOT_LIBRARY[shot.category]['prompt']}"
        return shot.prompt

    def _phases(self, duration: float, beat_map: BeatMap) -> list[dict[str, Any]]:
        if duration <= 0:
            return []

        # Build a bounded number of broad editorial sections so a 15s output is actually
        # covered end-to-end instead of producing one generated clip for every detected beat.
        target_sections = max(4, min(settings.director_max_shots, int(round(duration / 2.0))))
        boundaries = [i * duration / target_sections for i in range(target_sections + 1)]
        # Snap interior boundaries toward nearby strong beats, but keep them spread out.
        beats = [b for b in beat_map.beats if 0 < b < duration]
        for i in range(1, len(boundaries) - 1):
            nearby = [b for b in beats if abs(b - boundaries[i]) <= 0.35]
            if nearby:
                boundaries[i] = min(nearby, key=lambda b: abs(b - boundaries[i]))
        boundaries = sorted(set(round(x, 3) for x in boundaries))

        segments: list[dict] = []
        drops = self._drop_candidates(beat_map, duration)
        for idx, (a, b) in enumerate(zip(boundaries, boundaries[1:])):
            if b - a < 0.7:
                continue
            midpoint = (a + b) / 2
            energy = self._energy_at(midpoint, beat_map)
            is_drop = any(abs(a - d) < 0.25 for d in drops)
            if idx == 0:
                function = "ESTABLISH"
            elif is_drop:
                function = "DROP"
            elif energy >= 75:
                function = "PEAK"
            elif energy <= 35:
                function = "ATMOSPHERE"
            elif idx == len(boundaries) - 2:
                function = "RELEASE"
            else:
                function = "BUILDUP"
            anchor = "drop" if is_drop else ("beat" if any(abs(a - x) < 0.12 for x in beats) else "none")
            segments.append({
                "start": round(a, 3), "end": round(b, 3), "function": function,
                "energy": energy, "beat_anchor": anchor, "transition_in": "cut",
                "transition_out": "cut", "lighting": "cinematic"
            })
        if not segments:
            segments = [{"start":0.0,"end":duration,"function":"ESTABLISH","energy":50,"beat_anchor":"none","transition_in":"cut","transition_out":"cut","lighting":"cinematic"}]
        segments[0]["start"] = 0.0
        segments[-1]["end"] = round(duration, 3)
        return segments

    @staticmethod
    def _drop_candidates(beat_map: BeatMap, duration: float) -> list[float]:
        values = []
        for s in beat_map.sections:
            if s.get("energy", 0) >= 80 and s.get("start", 0) > 0:
                values.append(float(s["start"]))
        if values:
            return values[:4]
        return [duration * 0.55] if duration > 6 else [duration * 0.5]

    @staticmethod
    def _energy_at(t: float, beat_map: BeatMap) -> int:
        for s in beat_map.sections:
            if s["start"] <= t <= s["end"]:
                return int(s.get("energy", 50))
        return 50

    def _select_shot(self, phase, observations):
        fn = phase["function"]
        e = phase["energy"]
        env = self._infer_concept(observations)
        if fn == "ESTABLISH":
            return "sunset_to_blue_hour" if "sunset" in env or "festival" in env else "festival_approach"
        if fn == "TRANSITION":
            return "sun_flare_wipe" if e < 75 else "digital_glitch"
        if fn == "DROP":
            return "vertical_drop" if "concert" in env or "festival" in env else "white_flash"
        if fn == "PEAK":
            return "crowd_dive" if e >= 90 else "neon_strobe"
        if "beach" in env:
            return "beach_dance_closeup"
        if "pool" in env:
            return "poolside_closeup"
        if "night" in env or e >= 70:
            return "festival_crowd_closeup"
        return "golden_bokeh"

    @staticmethod
    def _infer_concept(observations):
        envs = " ".join(o.environment.lower() for o in observations)
        for key in ["beach", "pool", "concert", "festival", "city", "night"]:
            if key in envs:
                return key
        return "cinematic party remix"

    @staticmethod
    def _compose_prompt(base: str, phase: dict, observations) -> str:
        context = observations[0] if observations else None
        additions = [
            f"shot function: {phase['function'].lower()}",
            f"energy level {phase['energy']}/100",
            f"music timing: {phase['beat_anchor']}",
            "natural realistic motion",
            "premium cinematic music-video cinematography",
            "no text, no logos, no watermark",
        ]
        if context and context.palette:
            additions.append("color palette: " + ", ".join(context.palette[:4]))
        return base + ", " + ", ".join(additions)

    @staticmethod
    def _headers():
        return {"Authorization": f"Bearer {settings.do_model_access_key}", "Content-Type": "application/json"}
