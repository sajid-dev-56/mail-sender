from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
import requests

from config import AppConfig


class WhatsAppClient:
    def __init__(self, config: AppConfig) -> None:
        self._config = config

    @property
    def enabled(self) -> bool:
        return self._config.whatsapp_enabled

    def verify_webhook(self, mode: str, token: str, challenge: str) -> Optional[str]:
        if not self.enabled:
            return None
        if mode == "subscribe" and token == self._config.whatsapp_verify_token:
            return challenge
        return None

    def parse_webhook(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self.enabled:
            return None

        entry = (payload.get("entry") or [{}])[0]
        changes = (entry.get("changes") or [{}])[0]
        value = changes.get("value", {})
        messages = value.get("messages") or []
        if not messages:
            return None

        message = messages[0]
        sender = message.get("from")
        text = (message.get("text") or {}).get("body", "")
        timestamp = message.get("timestamp")

        return {
            "id": message.get("id"),
            "sender": sender,
            "body": text,
            "received_at": timestamp,
        }

    def send_message(self, to_phone: str, body: str) -> Tuple[bool, str]:
        if not self.enabled:
            return False, "WhatsApp is disabled"
        if not self._config.whatsapp_phone_number_id:
            return False, "Missing WhatsApp phone number ID"
        if not self._config.whatsapp_access_token:
            return False, "Missing WhatsApp access token"

        url = (
            f"{self._config.whatsapp_api_base}/"
            f"{self._config.whatsapp_phone_number_id}/messages"
        )
        headers = {
            "Authorization": f"Bearer {self._config.whatsapp_access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "text",
            "text": {"body": body},
        }

        response = requests.post(url, headers=headers, json=payload, timeout=20)
        if response.status_code >= 400:
            return False, f"WhatsApp error: {response.status_code} {response.text}"
        return True, "sent"
