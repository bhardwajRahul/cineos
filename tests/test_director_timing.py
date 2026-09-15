from cineos.director.director import CinematicDirector
from cineos.models import BeatMap, FrameObservation


def _obs(env="concert night", energy=60):
    return [FrameObservation(timestamp=0.0, image_path="frame.jpg", environment=env, energy=energy)]


def _beat_map(bpm, energy, duration=15.0):
    beats = []
    step = 60.0 / bpm
    t = 0.0
    while t < duration:
        beats.append(round(t, 4))
        t += step
    sections = []
    bucket = duration / 5
    for i in range(5):
        sections.append({"start": i * bucket, "end": (i + 1) * bucket, "energy": energy})
    return BeatMap(bpm=bpm, beats=beats, downbeats=beats[::4], sections=sections)


def test_fifteen_second_high_energy_prefers_three_five_second_shots():
    director = CinematicDirector()
    plan = director._phases(15.0, _beat_map(128, 92), _obs(energy=92))
    durations = [p["end"] - p["start"] for p in plan]
    assert len(plan) == 3
    assert all(5.0 - 1e-6 <= d <= 10.0 + 1e-6 for d in durations)
    assert abs(sum(durations) - 15.0) < 1e-6


def test_fifteen_second_low_energy_uses_longer_shots():
    director = CinematicDirector()
    plan = director._phases(15.0, _beat_map(110, 25), _obs(env="beach", energy=25))
    durations = [p["end"] - p["start"] for p in plan]
    assert len(plan) == 2
    assert min(durations) > 6.0
    assert sum(durations) / len(durations) > 7.0
    assert all(5.0 - 1e-6 <= d <= 10.0 + 1e-6 for d in durations)
    assert abs(sum(durations) - 15.0) < 1e-6


def test_plan_is_contiguous():
    director = CinematicDirector()
    plan = director._fallback_plan(_obs(env="festival night", energy=85), _beat_map(128, 85), 15.0, None)
    assert plan.shots[0].start == 0.0
    for left, right in zip(plan.shots, plan.shots[1:]):
        assert abs(left.end - right.start) < 1e-6
    assert abs(plan.shots[-1].end - 15.0) < 1e-6
    assert all(5.0 - 1e-6 <= s.duration <= 10.0 + 1e-6 for s in plan.shots)


def test_energy_and_scene_change_timing_profile():
    director = CinematicDirector()
    sparse = director._phases(30.0, _beat_map(110, 25), _obs(env="beach", energy=25))
    dense = director._phases(30.0, _beat_map(128, 95), _obs(env="festival night", energy=95))
    sparse_avg = sum(p["end"] - p["start"] for p in sparse) / len(sparse)
    dense_avg = sum(p["end"] - p["start"] for p in dense) / len(dense)
    assert sparse_avg > dense_avg
    assert all(5.0 <= (p["end"] - p["start"]) <= 10.0 for p in sparse)
    assert all(5.0 <= (p["end"] - p["start"]) <= 10.0 for p in dense)


def test_llm_output_timing_is_overridden_by_director_timing_plan():
    director = CinematicDirector()
    beat_map = _beat_map(128, 90)
    phase_plan = director._phases(15.0, beat_map, _obs(env="festival night", energy=90))
    from cineos.models import ShotSpec
    raw_shot = ShotSpec(
        id="bad", start=0, end=15, function="BUILDUP", category="neon_strobe",
        movement="push", environment="concert", prompt="test",
    )
    normalized = director._normalize_llm_shots([raw_shot], phase_plan, _obs(), 15.0)
    durations = [s.duration for s in normalized]
    assert len(normalized) == len(phase_plan)
    assert abs(sum(durations) - 15.0) < 1e-6
    assert all(5.0 - 1e-6 <= d <= 10.0 + 1e-6 for d in durations)
