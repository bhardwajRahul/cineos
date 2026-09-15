from __future__ import annotations

import json
import math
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
        phases = self._phases(duration, beat_map, observations)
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
                duration_rationale=phase.get("duration_rationale", "director-selected for scene and music"),
                timing_basis=phase.get("timing_basis", "scene+music"),
            ))
        return CreativePlan(
            title="Autonomous Cinematic Remix", concept=concept, duration=duration,
            mood=["cinematic", "dynamic", "music-video"], palette=["amber", "cyan", "magenta", "deep blue"],
            energy_curve=beat_map.sections, shots=shots, music=music,
        )

    def _llm_plan(self, observations, beat_map, duration, concept, music=None):
        catalog_summary = {k: {"category": v["category"], "movement": v["movement"], "environment": v["environment"], "energy": v["energy"]} for k, v in SHOT_LIBRARY.items()}
        schema = ShotSpec.model_json_schema()
        phase_plan = self._phases(duration, beat_map, observations)
        system = """You are an expert film director and music-video editor. Create a short-form cinematic remix plan.
Use only shot names from the provided shot catalog. Treat source frames as visual references, not a frame-by-frame recipe.
The edit is generated in shots of 5-10 seconds. NEVER output a shot shorter than 5 seconds or longer than 10 seconds.
Use the provided timing plan as authoritative: return exactly the requested number of shots and preserve the timing intent.
Choose shot duration by scene type, visual complexity, energy, beat density, and music section. Calm/establishing/atmospheric shots should generally run longer; drops, peaks, dense beat sections, and high-motion shots should generally run shorter.
Use beat anchors deliberately: none, beat, downbeat, buildup, drop. Put hard transitions on drops.
Output ONLY valid JSON matching the requested top-level structure, with a `shots` array of ShotSpec objects and no markdown fences."""
        user = {
            "concept": concept or "autonomous cinematic remix",
            "duration": duration,
            "beat_map": beat_map.model_dump(),
            "music": music.model_dump() if music else None,
            "observations": [o.model_dump() for o in observations],
            "catalog": catalog_summary,
            "max_shots": len(phase_plan),
            "timing_plan": phase_plan,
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
        plan.shots = self._normalize_llm_shots(plan.shots, phase_plan, observations, duration)
        return plan

    def _augment_prompt_from_catalog(self, shot: ShotSpec) -> str:
        # If the LLM puts the canonical shot name in the category, enrich it with our known visual vocabulary.
        if shot.category in SHOT_LIBRARY:
            return f"{shot.prompt}, {SHOT_LIBRARY[shot.category]['prompt']}"
        return shot.prompt

    def _phases(self, duration: float, beat_map: BeatMap, observations=None) -> list[dict[str, Any]]:
        """Build contiguous 5-10 second editorial shots from music + scene context.

        The Director decides shot count and timing, while the H3 generator simply receives
        the resulting per-shot duration. High-energy/dense sections get shorter shots;
        establishing/atmospheric scenes get longer shots. When BPM is known, the preferred
        duration is biased toward 3-5 musical bars.
        """
        if duration <= 0:
            return []

        min_s = max(0.5, settings.min_segment_seconds)
        max_s = max(min_s, settings.max_segment_seconds)
        default_s = min(max(settings.default_segment_seconds, min_s), max_s)
        scene = self._infer_concept(observations or [])
        overall_energy = self._overall_energy(beat_map)
        beat_density = self._beat_density(beat_map, duration)
        bpm = float(beat_map.bpm or 110.0)

        min_count = max(1, math.ceil(duration / max_s - 1e-9))
        max_count = max(1, int(duration // min_s + 1e-9))
        max_count = min(max_count, max(1, settings.director_max_shots))
        if min_count > max_count:
            count = 1
        else:
            target_avg = self._target_average_duration(
                scene=scene,
                energy=overall_energy,
                beat_density=beat_density,
                default_s=default_s,
                bpm=bpm,
                min_s=min_s,
                max_s=max_s,
            )
            count = int(round(duration / target_avg))
            count = min(max(count, min_count), max_count)

        # Start from equal partitions so count is always feasible, then bias each segment
        # toward musical-bar-friendly durations and the local section energy.
        equal = [duration / count] * count
        provisional = []
        for idx in range(count):
            midpoint = (idx + 0.5) * duration / count
            local_energy = self._energy_at(midpoint, beat_map)
            provisional.append(
                self._preferred_shot_duration(
                    function=self._function_for_index(idx, count, local_energy, beat_map, duration),
                    energy=local_energy,
                    scene=scene,
                    beat_density=beat_density,
                    bpm=bpm,
                    fallback=equal[idx],
                    min_s=min_s,
                    max_s=max_s,
                )
            )

        durations = self._fit_durations_to_bounds(provisional, duration, min_s, max_s)
        segments: list[dict[str, Any]] = []
        beats = [b for b in beat_map.beats if 0 < b < duration]
        drops = self._drop_candidates(beat_map, duration)
        cursor = 0.0
        for idx, shot_duration in enumerate(durations):
            a = cursor
            b = duration if idx == len(durations) - 1 else cursor + shot_duration
            midpoint = (a + b) / 2
            energy = self._energy_at(midpoint, beat_map)
            is_drop = any(abs(a - d) < 0.2 for d in drops)
            if idx == 0:
                function = "ESTABLISH"
            elif is_drop:
                function = "DROP"
            elif energy >= 78:
                function = "PEAK"
            elif energy <= 35:
                function = "ATMOSPHERE"
            elif idx == len(durations) - 1:
                function = "RELEASE"
            else:
                function = "BUILDUP"
            anchor = "drop" if is_drop else (
                "downbeat" if any(abs(a - x) < 0.14 for x in beat_map.downbeats) else
                "beat" if any(abs(a - x) < 0.14 for x in beats) else "none"
            )
            rationale, basis = self._duration_rationale(function, energy, beat_map, a, b, scene)
            segments.append({
                "start": round(a, 3), "end": round(b, 3), "function": function,
                "energy": energy, "beat_anchor": anchor, "transition_in": "cut",
                "transition_out": "cut", "lighting": "cinematic",
                "duration_rationale": rationale, "timing_basis": basis,
            })
            cursor = b

        if segments:
            segments[0]["start"] = 0.0
            segments[-1]["end"] = round(duration, 3)
        return segments

    @staticmethod
    def _target_average_duration(scene: str, energy: float, beat_density: float, default_s: float, bpm: float, min_s: float, max_s: float) -> float:
        """Return a scene/music-aware average duration used to choose shot count."""
        target = default_s
        if energy >= 82:
            target -= 1.4
        elif energy >= 70:
            target -= 0.7
        elif energy <= 35:
            target += 1.5
        elif energy <= 45:
            target += 0.8
        if beat_density >= 1.7:
            target -= 0.6
        elif beat_density <= 0.8:
            target += 0.5
        if scene in {"concert", "festival", "night", "city"} and energy >= 70:
            target -= 0.4
        if scene in {"beach", "pool"} and energy <= 55:
            target += 0.4
        bar = 240.0 / bpm if bpm > 0 else 0.0
        if bar > 0:
            candidates = [n * bar for n in (3, 4, 5) if min_s <= n * bar <= max_s]
            if candidates:
                target = min(candidates, key=lambda x: abs(x - target))
        return min(max(target, min_s), max_s)

    def _preferred_shot_duration(self, function: str, energy: int, scene: str, beat_density: float, bpm: float, fallback: float, min_s: float, max_s: float) -> float:
        base = {
            "ESTABLISH": 8.5,
            "ATMOSPHERE": 9.0,
            "RELEASE": 8.0,
            "BUILDUP": 6.5,
            "DROP": 5.2,
            "PEAK": 5.5,
            "TRANSITION": 5.2,
        }.get(function, fallback)
        # Scene complexity: energetic crowd/city/festival imagery benefits from faster
        # rhythm; scenic environments benefit from more screen time.
        if scene in {"concert", "festival", "city", "night"}:
            base -= 0.4
        elif scene in {"beach", "pool"} and energy < 60:
            base += 0.4
        base -= (energy - 50) / 50.0 * 0.9
        if beat_density >= 1.7:
            base -= 0.5
        elif beat_density <= 0.8:
            base += 0.5

        base = min(max(base, min_s), max_s)
        # Prefer musical phrase lengths without making the timeline dependent on exact beat
        # detection. 3-5 bars maps neatly into the requested 5-10 second range for common BPMs.
        bar = 240.0 / bpm if bpm > 0 else 0.0
        if bar > 0:
            candidates = [n * bar for n in (3, 4, 5) if min_s <= n * bar <= max_s]
            if candidates:
                base = min(candidates, key=lambda x: abs(x - base))
        return min(max(base, min_s), max_s)

    def _function_for_index(self, idx: int, count: int, energy: float, beat_map: BeatMap, duration: float) -> str:
        if idx == 0:
            return "ESTABLISH"
        drops = self._drop_candidates(beat_map, duration)
        midpoint = (idx + 0.5) * duration / count
        if any(abs(midpoint - d) < duration / count * 0.6 for d in drops):
            return "DROP"
        if energy >= 78:
            return "PEAK"
        if energy <= 35:
            return "ATMOSPHERE"
        if idx == count - 1:
            return "RELEASE"
        return "BUILDUP"

    def _duration_rationale(self, function: str, energy: int, beat_map: BeatMap, start: float, end: float, scene: str = "unknown") -> tuple[str, str]:
        bpm = beat_map.bpm or 0
        beat_density = self._beat_density(beat_map, max(end, 0.01))
        bars = 0.0
        if bpm > 0:
            bars = ((end - start) * bpm / 60.0) / 4.0
        if function in {"DROP", "PEAK"} or energy >= 80:
            reason = "shorter cut for high energy, dense rhythm, and impact-driven motion"
        elif function in {"ESTABLISH", "ATMOSPHERE", "RELEASE"} or energy <= 35:
            reason = "longer shot to let the scene composition and camera movement breathe"
        else:
            reason = "mid-length shot balancing visual storytelling and rhythmic continuity"
        basis = f"music+scene; scene={scene}; bpm={bpm:.1f}; beat_density={beat_density:.2f}/s; bars≈{bars:.2f}; section={function.lower()}"
        return reason, basis

    @staticmethod
    def _overall_energy(beat_map: BeatMap) -> float:
        values = [float(s.get("energy", 50)) for s in beat_map.sections if isinstance(s, dict)]
        return sum(values) / len(values) if values else 50.0

    @staticmethod
    def _beat_density(beat_map: BeatMap, duration: float) -> float:
        if duration <= 0:
            return 0.0
        return len([b for b in beat_map.beats if 0 <= b <= duration]) / duration

    @staticmethod
    def _fit_durations_to_bounds(durations: list[float], total: float, min_s: float, max_s: float) -> list[float]:
        if not durations:
            return []
        values = [min(max(float(d), min_s), max_s) for d in durations]
        diff = total - sum(values)
        if diff > 0:
            # Distribute extra time proportionally to available headroom so long shots stay
            # long and fast sections remain comparatively short.
            for _ in range(len(values) * 2):
                headroom = [max_s - v for v in values]
                total_headroom = sum(headroom)
                if diff <= 1e-9 or total_headroom <= 1e-9:
                    break
                progressed = 0.0
                for i, room in enumerate(headroom):
                    add = min(room, diff * (room / total_headroom))
                    values[i] += add
                    diff -= add
                    progressed += add
                if progressed <= 1e-9:
                    break
        elif diff < 0:
            need = -diff
            for _ in range(len(values) * 2):
                room = [v - min_s for v in values]
                total_room = sum(room)
                if need <= 1e-9 or total_room <= 1e-9:
                    break
                progressed = 0.0
                for i, capacity in enumerate(room):
                    sub = min(capacity, need * (capacity / total_room))
                    values[i] -= sub
                    need -= sub
                    progressed += sub
                if progressed <= 1e-9:
                    break
        # Snap rounding only at the final boundary level; retain floating precision internally.
        correction = total - sum(values)
        if abs(correction) > 1e-8:
            # Feasible count/total pairs always land here only because of floating point noise.
            values[-1] = min(max(values[-1] + correction, min_s), max_s)
        return values

    def _normalize_llm_shots(self, shots: list[ShotSpec], phase_plan: list[dict[str, Any]], observations, duration: float) -> list[ShotSpec]:
        """Keep LLM creative choices while enforcing Director-owned timing."""
        if not phase_plan or not shots:
            return []
        normalized: list[ShotSpec] = []
        for i, phase in enumerate(phase_plan):
            src = shots[min(i, len(shots) - 1)]
            data = src.model_dump()
            data.update({
                "id": f"shot_{i:03d}",
                "start": phase["start"],
                "end": phase["end"],
                "function": phase["function"],
                "energy": phase["energy"],
                "beat_anchor": phase["beat_anchor"],
                "transition_in": phase["transition_in"],
                "transition_out": phase["transition_out"],
                "lighting": phase.get("lighting", src.lighting),
                "duration_rationale": phase.get("duration_rationale", "director-selected for scene and music"),
                "timing_basis": phase.get("timing_basis", "scene+music"),
                "candidates": settings.candidates_per_shot,
                "negative_prompt": src.negative_prompt or DEFAULT_NEGATIVE,
            })
            candidate = ShotSpec.model_validate(data)
            candidate.prompt = self._augment_prompt_from_catalog(candidate)
            normalized.append(candidate)

        # The phase plan owns the timeline. Rebuild timestamps contiguously so model rounding
        # cannot introduce gaps/overlaps and the final shot ends exactly at output duration.
        cursor = 0.0
        for i, (shot, phase) in enumerate(zip(normalized, phase_plan)):
            shot.start = round(cursor, 3)
            shot.end = round(duration if i == len(phase_plan) - 1 else cursor + (phase["end"] - phase["start"]), 3)
            cursor = shot.end
        normalized[0].start = 0.0
        normalized[-1].end = round(duration, 3)
        # Re-run a final duration check; phase_plan is already constrained to 5-10s.
        min_s = settings.min_segment_seconds
        max_s = settings.max_segment_seconds
        for shot in normalized:
            if duration >= min_s:
                d = shot.duration
                if d < min_s - 1e-6 or d > max_s + 1e-6:
                    raise ValueError(f"Director timing invariant violated for {shot.id}: {d:.3f}s")
        return normalized

    @staticmethod
    def _drop_candidates(beat_map: BeatMap, duration: float) -> list[float]:
        values = []
        for s in beat_map.sections:
            if s.get("energy", 0) >= 80 and s.get("start", 0) > 0:
                values.append(float(s["start"]))
        return values[:4]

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
