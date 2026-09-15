Modified files:
- cineos/config.py — default Director shot range 5-10s, target 7s.
- .env.example — documented 5-10s Director shot timing defaults.
- cineos/models.py — ShotSpec now records duration_rationale and timing_basis.
- cineos/director/director.py — music/scene-aware shot-count and duration engine; LLM timing is normalized to Director timing.
- tests/test_director_timing.py — regression coverage for high/low energy timing, contiguity, scene/music contrast, and LLM timing normalization.
- README.md — new Director timing documentation.
