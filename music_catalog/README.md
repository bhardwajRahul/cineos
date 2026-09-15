# CineOS music catalog

CineOS automatically selects the best soundtrack from these catalogs once tracks have been downloaded into the project.

## Pixabay

Use the official Pixabay site to download a track, then register it in `pixabay.json` with its page URL, contributor, and local file path.

CineOS intentionally does **not** scrape Pixabay or use undocumented audio endpoints. Pixabay's current public API documents image/video endpoints rather than a music-search API, and its current terms prohibit unauthorized automated data extraction. Keep the download/license evidence with the job.

## CreatorMix

Create your free CreatorMix account and download tracks from the official site. Register them in `creatormix.json`. CreatorMix says its music can be monetized on YouTube and allows cutting/fading/moving music for videos; attribution is recommended when possible.

Example:

```json
{
  "tracks": [
    {
      "provider": "pixabay",
      "title": "Example Track",
      "artist": "Example Artist",
      "page_url": "https://pixabay.com/music/...",
      "local_path": "music_library/pixabay/example.mp3",
      "duration": 142,
      "bpm": 128,
      "license_name": "Pixabay Content License",
      "license_url": "https://pixabay.com/service/license-summary/",
      "attribution": "by Example Artist via Pixabay",
      "content_id": false,
      "metadata": {
        "genre": "EDM",
        "mood": "energetic euphoric",
        "tags": "electronic festival dance"
      }
    }
  ]
}
```
