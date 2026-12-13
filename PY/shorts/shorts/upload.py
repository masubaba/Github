"""YouTube Data API v3 ile yükleme (varsayılan: private)."""
from __future__ import annotations

import os
import httplib2
import time
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .common import env, resolve

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


class AuthError(RuntimeError):
    """YouTube bağlantısı (token) geçersiz: kullanıcı 'main.py [--channel X] auth' ile yeniden bağlamalı."""


class QuotaError(RuntimeError):
    """Günlük YouTube API kotası doldu: yarın (kota sıfırlanınca) devam edilir."""


def _credentials() -> Credentials:
    secrets = resolve(env("YOUTUBE_CLIENT_SECRETS", "credentials/client_secret.json"))
    token = resolve(env("YOUTUBE_TOKEN_FILE", "credentials/token.json"))
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception as e:
            from google.auth.exceptions import RefreshError
            if isinstance(e, RefreshError) or "invalid_grant" in str(e):
                raise AuthError(f"YouTube token yenilenemedi ({e}). Yeniden bağlanmak gerekiyor: main.py auth") from e
            raise  # ağ hatası vb.: üst katman yeniden dener
    elif os.environ.get("SHORTS_UNATTENDED"):  # zamanlayıcıda tarayıcı açıp sonsuza dek bekleme
        raise AuthError("YouTube token yok ya da geçersiz. Yeniden bağlanmak gerekiyor: main.py auth")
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
    side = Path(video).with_suffix(".credit.txt")  # müzik atfı (CC-BY / NCS): yoksa telif talebi gelir
    credit = side.read_text(encoding="utf-8").strip() if side.exists() else ""
    desc = "\n\n".join(x for x in [script.get("description", ""), footer, credit] if x)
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
    from googleapiclient.errors import HttpError
    yt = build("youtube", "v3", credentials=_credentials(), cache_discovery=False)
    req = yt.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 << 20, resumable=True),
    )
    resp, fails = None, 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            fails = 0
            if status:
                log(f"  yükleniyor: %{int(status.progress() * 100)}")
        except HttpError as e:
            text = str(e)
            if "quotaExceeded" in text or "uploadLimitExceeded" in text or "dailyLimitExceeded" in text:
                raise QuotaError(f"YouTube kotası/yükleme sınırı doldu: {text[:200]}") from e
            if "accessNotConfigured" in text or "SERVICE_DISABLED" in text:
                raise AuthError("Bu kanalın Cloud projesinde 'YouTube Data API v3' etkin değil, Enable'a basılmalı.") from e
            if e.resp.status in (401,):
                raise AuthError(f"YouTube yetki hatası: {text[:200]}") from e
            if e.resp.status not in (500, 502, 503, 504) or fails >= 5:
                raise
            fails += 1
            log(f"  ! geçici YouTube hatası ({e.resp.status}), {30 * fails} sn sonra tekrar deneniyor")
            time.sleep(30 * fails)
        except (OSError, ConnectionError, TimeoutError, httplib2.HttpLib2Error) as e:  # ağ koptu: kaldığı yerden devam
            if fails >= 5:
                raise
            fails += 1
            log(f"  ! ağ hatası ({e}), {30 * fails} sn sonra tekrar deneniyor")
            time.sleep(30 * fails)
    vid = resp["id"]
    log(f"Yüklendi ({body['status']['privacyStatus']}): https://youtube.com/shorts/{vid}")
    return vid
