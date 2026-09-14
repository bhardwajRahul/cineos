from __future__ import annotations

import asyncio
from pathlib import Path

from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from cineos.config import settings
from cineos.services.ingestion import validate_youtube_url
from pipeline import Pipeline

pipeline = Pipeline()


async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    if not validate_youtube_url(text):
        await update.message.reply_text("Send a valid YouTube URL.")
        return
    status = await update.message.reply_text("🎬 YouTube URL detected — creating a cinematic remix job…")
    asyncio.create_task(run_job(text, status))


async def run_job(url: str, status):
    try:
        result = await pipeline.run(url, status)
        final = Path(result["final"])
        qc = result["qc"]
        youtube_url = result.get("youtube_url")
        text = f"✅ Complete\n\nDuration: {qc['duration']:.2f}s\nResolution: {qc['width']}x{qc['height']}\n\nOutput: {final}"
        if youtube_url:
            text += f"\nYouTube: {youtube_url}"
        await status.edit_text(text)
        # Telegram has upload-size limits that can vary by bot/API tier. Send only reasonably sized files.
        if final.exists() and final.stat().st_size < 49_000_000:
            await status.reply_video(video=final.open("rb"), supports_streaming=True)
        else:
            await status.reply_text(f"Final render is larger than the Telegram upload threshold. Use the server file:\n{final}")
    except Exception as exc:
        await status.edit_text(f"❌ Pipeline failed: {exc}")


def main():
    if not settings.telegram_token:
        raise SystemExit("TELEGRAM_TOKEN is not configured")
    app = Application.builder().token(settings.telegram_token).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url))
    print("🤖 CineOS Telegram bot is active")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
