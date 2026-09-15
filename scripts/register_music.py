#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from pathlib import Path
from cineos.media.ffmpeg import duration

ROOT = Path(__file__).resolve().parents[1]

def main():
    ap = argparse.ArgumentParser(description="Register an already-downloaded Pixabay/CreatorMix track in CineOS.")
    ap.add_argument("provider", choices=["pixabay", "creatormix"])
    ap.add_argument("file")
    ap.add_argument("--title", required=True)
    ap.add_argument("--artist", default="")
    ap.add_argument("--url", required=True)
    ap.add_argument("--bpm", type=float, default=0)
    ap.add_argument("--genre", default="")
    ap.add_argument("--mood", default="")
    ap.add_argument("--tags", default="")
    ap.add_argument("--content-id", action="store_true")
    args = ap.parse_args()
    path = Path(args.file)
    if not path.is_absolute(): path = (ROOT / path).resolve()
    if not path.exists(): raise SystemExit(f"File not found: {path}")
    rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
    catalog = ROOT / "music_catalog" / f"{args.provider}.json"
    data = json.loads(catalog.read_text(encoding="utf-8")) if catalog.exists() else {"tracks": []}
    item = {
      "provider": args.provider, "title": args.title, "artist": args.artist, "page_url": args.url,
      "local_path": rel, "duration": duration(path), "bpm": args.bpm,
      "license_name": "Pixabay Content License" if args.provider == "pixabay" else "CreatorMix license",
      "license_url": "https://pixabay.com/service/license-summary/" if args.provider == "pixabay" else "https://creatormix.com/faq",
      "attribution": (f"by {args.artist} via Pixabay" if args.provider == "pixabay" and args.artist else "Music by CreatorMix.com"),
      "content_id": bool(args.content_id), "metadata": {"genre": args.genre, "mood": args.mood, "tags": args.tags}
    }
    data.setdefault("tracks", []).append(item)
    catalog.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Registered {args.title} in {catalog}")

if __name__ == "__main__": main()
