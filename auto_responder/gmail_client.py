from __future__ import annotations

import base64
import os
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Any, Dict, List, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config import AppConfig

SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
]


def _decode_base64(data: str) -> str:
    decoded = base64.urlsafe_b64decode(data.encode("utf-8"))
    return decoded.decode("utf-8", errors="replace")


def _find_header(headers: List[Dict[str, str]], name: str) -> str:
    for header in headers:
        if header.get("name", "").lower() == name.lower():
            return header.get("value", "")
    return ""


def _extract_body(payload: Dict[str, Any]) -> str:
    body_data = payload.get("body", {}).get("data")
    if body_data:
        return _decode_base64(body_data)

    for part in payload.get("parts", []) or []:
        mime_type = part.get("mimeType", "")
        if mime_type == "text/plain":
            data = part.get("body", {}).get("data")
            if data:
                return _decode_base64(data)

    for part in payload.get("parts", []) or []:
        mime_type = part.get("mimeType", "")
        if mime_type == "text/html":
            data = part.get("body", {}).get("data")
            if data:
                return _decode_base64(data)

    for part in payload.get("parts", []) or []:
        nested = part.get("parts")
        if nested:
            found = _extract_body({"parts": nested})
            if found:
                return found

    return ""


class GmailClient:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._service = None

    def credentials_available(self) -> bool:
        return os.path.exists(self._config.gmail_credentials_file)

    def get_service(self):
        if self._service is not None:
            return self._service

        creds = None
        if self._config.gmail_token_file and os.path.exists(
            self._config.gmail_token_file
        ):
            creds = Credentials.from_authorized_user_file(
                self._config.gmail_token_file, SCOPES
            )

        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())

        if not creds or not creds.valid:
            flow = InstalledAppFlow.from_client_secrets_file(
                self._config.gmail_credentials_file, SCOPES
            )
            creds = flow.run_local_server(port=0)

        if self._config.gmail_token_file:
            with open(self._config.gmail_token_file, "w", encoding="utf-8") as handle:
                handle.write(creds.to_json())

        self._service = build("gmail", "v1", credentials=creds)
        return self._service

    def poll_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        service = self.get_service()
        query = "is:unread in:inbox"
        result = (
            service.users()
            .messages()
            .list(userId="me", q=query, maxResults=limit)
            .execute()
        )

        messages = []
        for item in result.get("messages", []) or []:
            full = (
                service.users()
                .messages()
                .get(userId="me", id=item["id"], format="full")
                .execute()
            )
            payload = full.get("payload", {})
            headers = payload.get("headers", [])
            from_header = _find_header(headers, "From")
            sender_email = parseaddr(from_header)[1] or from_header
            message_id = _find_header(headers, "Message-ID")
            subject = _find_header(headers, "Subject")
            date = _find_header(headers, "Date")
            body = _extract_body(payload)

            messages.append(
                {
                    "id": full.get("id"),
                    "thread_id": full.get("threadId"),
                    "sender": sender_email,
                    "subject": subject,
                    "received_at": date,
                    "body": body,
                    "message_id": message_id,
                }
            )

            if self._config.gmail_mark_as_read:
                service.users().messages().modify(
                    userId="me",
                    id=item["id"],
                    body={"removeLabelIds": ["UNREAD"]},
                ).execute()

        return messages

    def send_reply(
        self,
        to_email: str,
        subject: str,
        body: str,
        thread_id: Optional[str] = None,
        message_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        service = self.get_service()
        message = EmailMessage()
        message["To"] = to_email
        if self._config.gmail_from_email:
            message["From"] = self._config.gmail_from_email
        message["Subject"] = (
            subject if subject.lower().startswith("re:") else f"Re: {subject}"
        )
        if message_id:
            message["In-Reply-To"] = message_id
            message["References"] = message_id
        message.set_content(body)

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
        payload: Dict[str, Any] = {"raw": raw}
        if thread_id:
            payload["threadId"] = thread_id

        return (
            service.users().messages().send(userId="me", body=payload).execute()
        )
