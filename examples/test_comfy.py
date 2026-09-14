from pathlib import Path
from cineos.comfy import ComfyUIClient

client = ComfyUIClient()
print(client.health())
out = Path("youtube_assets/comfy_smoke_test.mp4")
client.render("cinematic abstract golden light burst, pure black background", 2.0, out)
print(f"Generated: {out}")
