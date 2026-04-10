from __future__ import annotations

import base64
import logging
import os
import threading
import time
from typing import Any, Dict

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request, url_for

from config import AppConfig, load_config
from gmail_client import GmailClient
from store import (
    get_message,
    init_db,
    insert_message,
    list_messages,
    set_status,
    update_draft,
)
from template_engine import load_templates, pick_template, render_template as render_reply_template
from whatsapp_client import WhatsAppClient


def create_app() -> Flask:
    load_dotenv()
    config = load_config()

    def _materialize_secret(env_name: str, target_path: str) -> None:
        value = os.getenv(env_name)
        if not value:
            return
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        with open(target_path, "wb") as handle:
            handle.write(base64.b64decode(value.encode("utf-8")))

    _materialize_secret("GMAIL_CREDENTIALS_B64", config.gmail_credentials_file)
    _materialize_secret("GMAIL_TOKEN_B64", config.gmail_token_file)

    logging.basicConfig(level=getattr(logging, config.log_level, logging.INFO))

    init_db(config.sqlite_path)

    app = Flask(__name__)
    app.secret_key = config.secret_key

    templates = load_templates(config.templates_path)
    gmail_client = GmailClient(config)
    whatsapp_client = WhatsAppClient(config)

    sendable_statuses = {"new", "draft", "failed"}

    def _check_auth() -> bool:
        if not config.dashboard_username or not config.dashboard_password:
            return True
        auth = request.authorization
        return bool(
            auth
            and auth.username == config.dashboard_username
            and auth.password == config.dashboard_password
        )

    def _auth_required():
        if _check_auth():
            return None
        return (
            "Authentication required",
            401,
            {"WWW-Authenticate": 'Basic realm="Login Required"'},
        )

    def _create_draft(message: Dict[str, Any]) -> str:
        template = pick_template(message, templates)
        if template:
            return render_reply_template(template, message)
        return (
            "Thanks for your message. We will get back to you soon.\n\n"
            "-- Auto Reply"
        )

    def _is_sendable(message: Dict[str, Any]) -> bool:
        return message.get("status") in sendable_statuses

    def ingest_gmail(limit: int = 10) -> int:
        if not gmail_client.credentials_available():
            logging.warning("Gmail credentials file not found. Skipping polling.")
            return 0

        new_count = 0
        for item in gmail_client.poll_unread(limit=limit):
            metadata = {"message_id": item.get("message_id")}
            message_id = insert_message(
                config.sqlite_path,
                channel="gmail",
                external_id=item["id"],
                sender=item.get("sender", ""),
                subject=item.get("subject", ""),
                body=item.get("body", ""),
                received_at=item.get("received_at", ""),
                thread_id=item.get("thread_id"),
                metadata=metadata,
            )
            if message_id is None:
                continue
            message = get_message(config.sqlite_path, message_id)
            if message and not message.get("draft_text"):
                draft_text = _create_draft(message)
                update_draft(config.sqlite_path, message_id, draft_text)
                new_count += 1
        return new_count

    def start_gmail_poller() -> None:
        if not config.gmail_poll_enabled:
            logging.info("Gmail polling disabled by config.")
            return

        def _loop() -> None:
            while True:
                try:
                    ingest_gmail()
                except Exception:
                    logging.exception("Gmail polling failed")
                time.sleep(config.gmail_poll_interval)

        thread = threading.Thread(target=_loop, daemon=True)
        thread.start()

    @app.route("/health")
    def health() -> Any:
        return {"status": "ok"}

    @app.route("/")
    def dashboard() -> Any:
        auth_response = _auth_required()
        if auth_response:
            return auth_response
        status = request.args.get("status")
        messages = list_messages(config.sqlite_path, status=status)
        return render_template("list.html", messages=messages, status=status)

    @app.route("/message/<int:message_id>")
    def message_detail(message_id: int) -> Any:
        auth_response = _auth_required()
        if auth_response:
            return auth_response
        message = get_message(config.sqlite_path, message_id)
        if not message:
            return ("Not found", 404)
        return render_template("detail.html", message=message)

    @app.route("/message/<int:message_id>/draft", methods=["POST"])
    def save_draft(message_id: int) -> Any:
        auth_response = _auth_required()
        if auth_response:
            return auth_response
        draft = request.form.get("draft_text", "")
        update_draft(config.sqlite_path, message_id, draft)
        return redirect(url_for("message_detail", message_id=message_id))

    @app.route("/message/<int:message_id>/approve", methods=["POST"])
    def approve_message(message_id: int) -> Any:
        auth_response = _auth_required()
        if auth_response:
            return auth_response
        message = get_message(config.sqlite_path, message_id)
        if not message:
            return ("Not found", 404)
        if not _is_sendable(message):
            return ("Not eligible for sending", 400)
        if not message.get("draft_text"):
            set_status(config.sqlite_path, message_id, "failed", "Draft is empty")
            return redirect(url_for("message_detail", message_id=message_id))

        if message["channel"] == "gmail":
            metadata = message.get("metadata") or {}
            try:
                gmail_client.send_reply(
                    to_email=message.get("sender", ""),
                    subject=message.get("subject", ""),
                    body=message.get("draft_text", ""),
                    thread_id=message.get("thread_id"),
                    message_id=metadata.get("message_id"),
                )
                set_status(config.sqlite_path, message_id, "sent")
            except Exception as exc:
                set_status(config.sqlite_path, message_id, "failed", str(exc))
        elif message["channel"] == "whatsapp":
            ok, reason = whatsapp_client.send_message(
                message.get("sender", ""), message.get("draft_text", "")
            )
            if ok:
                set_status(config.sqlite_path, message_id, "sent")
            else:
                set_status(config.sqlite_path, message_id, "failed", reason)
        else:
            set_status(config.sqlite_path, message_id, "failed", "Unknown channel")

        return redirect(url_for("message_detail", message_id=message_id))

    @app.route("/message/<int:message_id>/reject", methods=["POST"])
    def reject_message(message_id: int) -> Any:
        auth_response = _auth_required()
        if auth_response:
            return auth_response
        message = get_message(config.sqlite_path, message_id)
        if not message:
            return ("Not found", 404)
        if message.get("status") in {"sent", "rejected"}:
            return ("Not eligible for rejection", 400)
        set_status(config.sqlite_path, message_id, "rejected")
        return redirect(url_for("message_detail", message_id=message_id))

    @app.route("/ingest/gmail", methods=["POST"])
    def ingest_gmail_route() -> Any:
        auth_response = _auth_required()
        if auth_response:
            return auth_response
        new_count = ingest_gmail(limit=20)
        return jsonify({"new_messages": new_count})

    @app.route("/webhook/whatsapp", methods=["GET", "POST"])
    def whatsapp_webhook() -> Any:
        if not whatsapp_client.enabled:
            return ("WhatsApp disabled", 503)
        if request.method == "GET":
            mode = request.args.get("hub.mode", "")
            token = request.args.get("hub.verify_token", "")
            challenge = request.args.get("hub.challenge", "")
            response = whatsapp_client.verify_webhook(mode, token, challenge)
            if response is None:
                return ("Unauthorized", 403)
            return response

        payload = request.get_json(silent=True) or {}
        parsed = whatsapp_client.parse_webhook(payload)
        if not parsed:
            return ("No message", 200)

        message_id = insert_message(
            config.sqlite_path,
            channel="whatsapp",
            external_id=parsed.get("id", ""),
            sender=parsed.get("sender", ""),
            subject="",
            body=parsed.get("body", ""),
            received_at=parsed.get("received_at", ""),
            metadata={},
        )
        if message_id:
            message = get_message(config.sqlite_path, message_id)
            if message and not message.get("draft_text"):
                draft_text = _create_draft(message)
                update_draft(config.sqlite_path, message_id, draft_text)
        return ("ok", 200)

    start_gmail_poller()
    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host=os.getenv("APP_HOST", "127.0.0.1"), port=int(os.getenv("APP_PORT", 5000)))
