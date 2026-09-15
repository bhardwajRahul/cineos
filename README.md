# CineOS — Autonomous Cinematic Video Generation & Assembly

CineOS wraps the existing Telegram → yt-dlp → Vision → MiniMax H3/ComfyUI → FFmpeg pipeline with a structured **Cinematic Director** layer.

The default workflow is:

```text
Telegram YouTube URL
  → per-job ingestion workspace
  → source video + WAV audio + reference frames
  → vision observations
  → BPM / beat / energy analysis
  → Cinematic Director / shot planner
  → MiniMax H3 clips through headless ComfyUI
  → candidate scoring + best-take selection
  → normalized FFmpeg assembly + original master audio
  → final QC
  → optional YouTube upload
```

## What changed from the original project

1. **No global `youtube_assets` collision:** every Telegram request receives `youtube_assets/<job_id>/`.
2. **Vision describes observations, not final prompts:** the Director turns observations + audio into a deliberate shot plan.
3. **Beat-aware editing:** BPM, beats, downbeats and coarse energy sections inform shot timing.
4. **Shot library:** reusable cinematic vocabulary for golden hour, sunset, blue hour, party close-ups, beach/pool/concert scenes, drone approaches, dives/drops, city reveals, neon, lasers, flashes, smoke/water wipes, etc.
5. **H3 integration uses your existing exported workflow:** the configured prompt/seed/duration nodes are mutated directly.
6. **Candidates:** each shot can generate multiple H3 variations; a vision evaluator can pick the best take.
7. **Stable assembly:** generated clips are normalized before concatenation so resolution/fps mismatches do not break concat.
8. **Optional publishing:** YouTube OAuth/upload is available but disabled by default.

## Important security note

Do **not** put Telegram, DigitalOcean, proxy, YouTube OAuth or other credentials in source files. The original uploaded project contained credential-like values; rotate any real credentials that were present there and put new ones in `.env` instead.

## 1. Install OS packages

Ubuntu 24.04 example:

```bash
sudo apt-get update
sudo apt-get install -y ffmpeg jq python3-venv
```

## 2. Install Python dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

For optional YouTube API uploading:

```bash
pip install -r requirements-youtube.txt
```

## 3. Configure environment

```bash
cp .env.example .env
nano .env
```

Required for the normal Telegram + remote vision workflow:

```env
TELEGRAM_TOKEN=...
DO_MODEL_ACCESS_KEY=...
```

If YouTube needs a residential SOCKS5 proxy:

```env
YTDLP_PROXY_URL=socks5://username:percent_encoded_password@tailscale_ip:1080
```

If using a cookie file, keep it outside Git and point to it:

```env
YTDLP_COOKIE_FILE=/home/you/cookies.txt
```

For the existing H100 ComfyUI setup:

```env
COMFY_HOST=127.0.0.1:8188
COMFY_WORKFLOW=workflows/video_minimax_h3_t2v.json
```

### Password encoding

If a proxy password contains `/`, `@`, `:`, `%` or other URL-reserved characters, percent-encode it before inserting it into the proxy URL:

```python
from urllib.parse import quote
safe = quote(password, safe="")
```

## 4. Verify ComfyUI

On the H100 host:

```bash
curl -s http://127.0.0.1:8188/system_stats | jq .devices
curl -s http://127.0.0.1:8188/queue | jq
```

CineOS expects the workflow from your uploaded project to expose these nodes:

```text
prompt node:   140:131
seed node:     140:129
length input:  140:133
SaveVideo:     147
```

Those are configurable in `.env` if you export a revised workflow.

## 5. Run the Telegram daemon

```bash
source .venv/bin/activate
python run.py
```

Then send the bot a YouTube URL.

Example:

```text
https://www.youtube.com/watch?v=...
```

The bot runs the full pipeline and reports progress in Telegram.

## Output layout

Each request becomes an isolated directory:

```text
youtube_assets/
└── <job_id>/
    ├── source.mp4
    ├── source_audio.wav
    ├── frames/
    │   └── frame_0001.jpg ...
    ├── generated/
    │   ├── shot_000_candidate_00.mp4
    │   └── ...
    ├── normalized/
    │   └── clip_0000.mp4 ...
    ├── creative_plan.json
    ├── edit_plan.json
    ├── clip_list.txt
    ├── qc.json
    └── final_output.mp4
```

## Output duration

By default the final remix is 15 seconds:

```env
OUTPUT_DURATION_SECONDS=15
```

Set it to `0` to use the entire source duration.

## Director-controlled shot duration

Shot duration is no longer a fixed H3 setting. The Cinematic Director chooses both shot count and
per-shot duration using the selected music BPM/beat density plus scene and energy context.

The hard production range is configurable and defaults to 5-10 seconds, with a 7 second target average:

```env
DEFAULT_SEGMENT_SECONDS=7
MIN_SEGMENT_SECONDS=5
MAX_SEGMENT_SECONDS=10
```

High-energy drops/peaks, dense rhythms, concerts, festivals, and night/city motion bias shorter.
Establishing, atmospheric, release, beach/pool, and sparse low-energy sections bias longer. When BPM
is available, the preferred length is nudged toward roughly 3-5 musical bars and then fitted so the
shots cover the exact requested output duration without timeline gaps.

For a 15-second remix this typically produces 2 long cinematic shots for sparse/low-energy material
or 3 fast 5-second shots for dense/high-energy material. Every normal output duration at or above
5 seconds is partitioned so each shot stays within the configured range; the only exception is an
output shorter than the configured minimum, where a single shot must necessarily be shorter than the
minimum to avoid inventing extra duration.

The generated `creative_plan.json` records `duration_rationale` and `timing_basis` for each shot so
you can see why the Director selected its length.

For short-form content, keeping this around 8–30 seconds makes the Director's shot vocabulary more useful and limits H3 generation cost.

## The Director layer

The Director takes three inputs:

- visual observations from source frames
- audio structure (BPM, beat positions, energy sections)
- a creative concept

It returns a `CreativePlan` containing `ShotSpec` entries.

A shot looks like:

```json
{
  "id": "shot_004",
  "start": 5.0,
  "end": 6.2,
  "function": "DROP",
  "category": "drone",
  "movement": "vertical_dive",
  "environment": "concert",
  "energy": 100,
  "beat_anchor": "drop",
  "transition_in": "cut",
  "transition_out": "cut",
  "prompt": "..."
}
```

The agent reasons in **function + movement + energy + beat timing**, instead of producing one unrelated prompt per reference frame.

## Extending the shot library

Add another reusable shot to:

```text
cineos/director/catalog.py
```

Each shot should include:

```python
{
    "category": "drone",
    "movement": "spiral_dive",
    "environment": "festival",
    "energy": 100,
    "prompt": "..."
}
```

Useful categories are:

```text
overlay
transition
party
beach
pool
concert
crowd
drone
dance
```

## ComfyUI / MiniMax H3 architecture

CineOS does not rewrite your workflow. It loads the API-format JSON and mutates the configured nodes:

```python
workflow[COMFY_PROMPT_NODE]["inputs"]["prompt"] = shot.prompt
workflow[COMFY_SEED_NODE]["inputs"]["noise_seed"] = shot.seed
workflow[COMFY_DURATION_NODE]["inputs"]["value"] = shot.duration
```

The client submits `/prompt`, waits on `/ws`, reads `/history/<prompt_id>`, then retrieves the `SaveVideo` artifact through `/view`.

## Candidate scoring

For each shot, CineOS can generate N candidates:

```env
CANDIDATES_PER_SHOT=2
```

Each candidate is optionally scored by the vision model on:

```text
prompt_alignment
visual_quality
motion_quality
artifact_score
```

Weighted score:

```text
35% prompt alignment
25% visual quality
25% motion quality
15% artifact cleanliness
```

If the evaluator is unavailable, the pipeline keeps the run alive and falls back to a neutral score.

## DaVinci Resolve integration

The current default assembly engine is FFmpeg because it can run headlessly on the H100.

There is an optional `cineos/services/resolve_adapter.py` seam for a local DaVinci Resolve scripting/MCP bridge on the RTX 3060. That module is intentionally isolated because the exact MCP command surface depends on the Resolve integration you are running.

Recommended architecture:

```text
Director → EditPlan JSON → Resolve MCP adapter
```

The `EditPlan` is the stable contract. This keeps the Director independent of DaVinci, FFmpeg or any particular MCP implementation.

## YouTube upload

Set:

```env
YOUTUBE_UPLOAD_ENABLED=true
```

Install the optional Google dependencies and supply an OAuth client secret file.

The first run completes OAuth locally and stores the token at:

```text
youtube_token.json
```

Publishing defaults to:

```env
YOUTUBE_PRIVACY=private
```

Keep this private until you trust the QC loop.

## Recommended production progression

### Phase 1

Telegram → ingest → vision → Director → H3 → FFmpeg → final file.

### Phase 2

Add multiple candidates + evaluator.

### Phase 3

Add Resolve MCP on the RTX 3060 and execute the same `EditPlan` there.

### Phase 4

Add a final video critic that can request regeneration of weak shots and rerun assembly.

### Phase 5

Enable YouTube publishing after QC.

## Smoke tests

Python syntax check:

```bash
python -m compileall cineos pipeline.py ingestion_bot.py run.py
```

Director-only test:

```bash
python examples/test_director.py
```

ComfyUI-only test:

```bash
python examples/test_comfy.py
```

Do not run the ComfyUI test until ComfyUI is listening on the configured host.

## Automatic music selection

CineOS now has a Music Director stage that runs **before the final shot plan**:

```text
source vision + source audio analysis
        ↓
MusicBrief (mood / genre / BPM / energy)
        ↓
Pixabay + CreatorMix catalogs
        ↓
track scoring
        ↓
selected soundtrack
        ↓
BPM / beat / energy analysis of selected music
        ↓
Cinematic Director
        ↓
shot plan aligned to the selected soundtrack
```

The final mix uses the selected music as the primary soundtrack and keeps the original source audio quietly underneath it. The selected track's metadata is stored in the job directory and its attribution is included in the YouTube description when publishing is enabled.

### Important source-access limitation

The provider architecture is intentionally license/terms-aware. Pixabay's current public Developer API documents image and video endpoints, not a public music-search/download API, and Pixabay's current terms prohibit unauthorized automated data extraction. Therefore CineOS **does not scrape Pixabay or use undocumented endpoints**. Download tracks directly from the official Pixabay site and register them in `music_catalog/pixabay.json`.

CreatorMix downloads require a free account. CineOS likewise does not automate credentialed browser scraping or bypass site controls. Download tracks from the official CreatorMix site and register them in `music_catalog/creatormix.json`.

Once tracks are registered, **the selection itself is fully automatic**: CineOS scores all available catalog tracks against the Director's brief, picks the best match, analyzes its BPM/beat map, and plans the generated shots around it.

Pixabay states that its music can be used in commercial video projects under its Content License, but some tracks can still trigger YouTube Content ID claims; keep the track URL/download evidence and prefer tracks without Content ID registration when minimizing claims matters. CreatorMix states that its music can be monetized on YouTube and allows cutting/fading/moving tracks for videos; attribution is recommended where possible.

### Registering a downloaded track

Example:

```bash
python scripts/register_music.py pixabay music_library/pixabay/my_track.mp3 \\
  --title "My Track" --artist "Artist" \\
  --url "https://pixabay.com/music/..." \\
  --bpm 128 --genre "EDM" --mood "energetic euphoric" \\
  --tags "electronic festival dance"
```

For CreatorMix:

```bash
python scripts/register_music.py creatormix music_library/creatormix/my_track.mp3 \\
  --title "My Track" --artist "Artist" \\
  --url "https://creatormix.com/..." \\
  --bpm 126 --genre "EDM" --mood "energetic" \\
  --tags "festival electronic"
```

The registration script measures the downloaded file's duration and stores the license/source metadata alongside it.
