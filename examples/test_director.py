from cineos.director import CinematicDirector
from cineos.models import BeatMap, FrameObservation

obs = [FrameObservation(
    timestamp=0,
    image_path="frame.jpg",
    environment="beach festival",
    time_of_day="golden hour",
    subjects=["adult crowd", "dancers", "stage"],
    composition="wide aerial",
    lighting=["warm sunset", "backlight"],
    palette=["amber", "orange", "deep blue"],
    camera_hint="slow forward drone",
    energy=55,
    visual_motifs=["ocean", "festival lights"],
)]
beats = BeatMap(bpm=124, beats=[0.48,0.97,1.45,1.94,2.42,2.90,3.39,3.87,4.35,4.84,5.32,5.81], sections=[
    {"start":0,"end":3,"energy":35}, {"start":3,"end":6,"energy":90}, {"start":6,"end":10,"energy":70}
])
plan = CinematicDirector().create_plan(obs, beats, 10.0, "sunset beach party transitioning into neon concert")
print(plan.model_dump_json(indent=2))
