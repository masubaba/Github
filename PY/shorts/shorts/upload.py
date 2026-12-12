"""YouTube Data API v3 ile yükleme (varsayılan: private)."""
from __future__ import annotations

from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .common import env, resolve

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _credentials() -> Credentials:
    secrets = resolve(env("YOUTUBE_CLIENT_SECRETS", "credentials/client_secret.json"))
    token = resolve(env("YOUTUBE_TOKEN_FILE", "credentials/token.json"))
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        if not secrets.exists():
            raise FileNotFoundError(
                f"OAuth dosyası yok: {secrets}\nGoogle Cloud Console'dan 'Desktop app' OAuth istemcisi indirip buraya koy."
            )
        creds = InstalledAppFlow.from_client_secrets_file(str(secrets), SCOPES).run_local_server(port=0)
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text(creds.to_json(), encoding="utf-8")
    return creds


def has_credentials() -> bool:
    secrets = resolve(env("YOUTUBE_CLIENT_SECRETS", "credentials/client_secret.json"))
    token = resolve(env("YOUTUBE_TOKEN_FILE", "credentials/token.json"))
    return secrets.exists() or token.exists()


def upload(video: Path, script: dict, cfg: dict, privacy: str | None = None, log=print,
           publish_at: str | None = None) -> str:
    ch = cfg["channel"]
    title = script.get("title", video.stem)
    footer = ch.get("description_footer", "")
    desc = "\n\n".join(x for x in [script.get("description", ""), footer] if x)
    tags = list(dict.fromkeys(script.get("tags", []) + ch.get("default_tags", [])))

    body = {
        "snippet": {
            "title": title[:100],
            "description": desc[:5000],
            "tags": tags,
            "categoryId": str(script.get("category_id", ch.get("category_id", "22"))),
            "defaultLanguage": ch.get("language", "tr"),
        },
        "status": {
            "privacyStatus": privacy or ch.get("privacy", "private"),
            "selfDeclaredMadeForKids": bool(ch.get("made_for_kids", False)),
        },
    }
    if publish_at:  # planlı yayın: private yüklenir, bu saatte YouTube kendisi herkese açar
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at
    yt = build("youtube", "v3", credentials=_credentials())
    req = yt.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 << 20, resumable=True),
    )
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log(f"  yükleniyor: %{int(status.progress() * 100)}")
    vid = resp["id"]
    log(f"Yüklendi ({body['status']['privacyStatus']}): https://youtube.com/shorts/{vid}")
    return vid
