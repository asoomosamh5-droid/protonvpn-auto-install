import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.services.normalize import normalize_social
from .base import BaseConnector, ConnectorNotConfiguredError, ConnectorRegistry

logger = get_logger(__name__)


class TelegramConnector(BaseConnector):
    """Telegram via the official Bot API (getUpdates).

    Authorized surface only: messages in chats where this bot is present
    (e.g. public channels where the bot was added by an admin). Posts from
    channels the bot cannot access are simply not returned — private-channel
    restrictions are never bypassed. Media files are not downloaded; only
    metadata (file ids) is retained in raw payloads.
    Requires TELEGRAM_BOT_TOKEN.
    """

    def _token(self) -> str:
        creds = self.config.credentials or {}
        return creds.get("bot_token") or settings.telegram_bot_token

    def _api(self, method: str) -> str:
        return f"https://api.telegram.org/bot{self._token()}/{method}"

    async def fetch(self):
        if not self._token():
            raise ConnectorNotConfiguredError("TELEGRAM_BOT_TOKEN is not configured")
        cfg = self.config.config or {}
        params: dict = {"limit": int(cfg.get("limit", 100)), "allowed_updates": '["message","channel_post"]'}
        if cfg.get("offset"):
            params["offset"] = cfg["offset"]
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            resp = await client.get(self._api("getUpdates"), params=params)
            resp.raise_for_status()
            return resp.json().get("result", [])

    async def normalize(self, raw_data):
        cfg = self.config.config or {}
        out = []
        for update in raw_data:
            post = update.get("channel_post") or update.get("message") or {}
            chat = post.get("chat") or {}
            username = chat.get("username")
            message_id = post.get("message_id")
            if not username or not message_id:
                # No public permalink available -> cannot store honestly.
                continue
            text = post.get("text") or post.get("caption") or ""
            media_kind = None
            if post.get("photo"):
                media_kind = "photo"
            elif post.get("video"):
                media_kind = "video"
            elif post.get("document"):
                media_kind = "document"
            elif post.get("voice") or post.get("audio"):
                media_kind = "audio"
            raw = {
                "platform_id": f"{chat.get('id')}:{message_id}",
                "account_name": chat.get("title") or username,
                "account_id": str(chat.get("id")) if chat.get("id") else username,
                "post_text": text,
                "url": f"https://t.me/{username}/{message_id}",
                "published_at": post.get("date"),
                "engagement": {},
                "hashtags": [w[1:] for w in text.split() if w.startswith("#")],
                "media_urls": [],
                "telegram_media_kind": media_kind,
            }
            if isinstance(raw["published_at"], (int, float)):
                from datetime import datetime, timezone
                raw["published_at"] = datetime.fromtimestamp(raw["published_at"], tz=timezone.utc)
            n = normalize_social(raw, platform="telegram", source_language=cfg.get("language"),
                                 country_code=cfg.get("country"))
            if n:
                out.append(n)
        return out

    async def health_check(self) -> bool:
        if not self._token():
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(self._api("getMe"))
                return r.status_code == 200 and bool(r.json().get("ok"))
        except Exception:
            return False


ConnectorRegistry.register("telegram", TelegramConnector)
