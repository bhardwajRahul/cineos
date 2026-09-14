from __future__ import annotations

from pathlib import Path

from cineos.config import settings


class YouTubeUploader:
    def upload(self, video_path: Path, title: str, description: str = "", tags: list[str] | None = None) -> str:
        if not settings.youtube_upload_enabled:
            raise RuntimeError("YouTube upload disabled. Set YOUTUBE_UPLOAD_ENABLED=true and configure OAuth.")
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaFileUpload
        except ImportError as exc:
            raise RuntimeError("Install YouTube dependencies: pip install google-api-python-client google-auth-oauthlib google-auth-httplib2") from exc

        scopes = ["https://www.googleapis.com/auth/youtube.upload"]
        creds = None
        if settings.youtube_token_file.exists():
            creds = Credentials.from_authorized_user_file(str(settings.youtube_token_file), scopes)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(settings.youtube_client_secret_file), scopes)
                creds = flow.run_local_server(port=0)
            settings.youtube_token_file.write_text(creds.to_json(), encoding="utf-8")

        youtube = build("youtube", "v3", credentials=creds)
        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": (tags or [])[:30],
                "categoryId": settings.youtube_category_id,
            },
            "status": {"privacyStatus": settings.youtube_privacy, "selfDeclaredMadeForKids": False},
        }
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(video_path), chunksize=-1, resumable=True))
        response = None
        while response is None:
            _, response = request.next_chunk()
        return f"https://www.youtube.com/watch?v={response['id']}"
