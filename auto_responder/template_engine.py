from __future__ import annotations

from typing import Any, Dict, List, Optional
import yaml


def load_templates(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return list(data.get("templates", []))


def pick_template(
    message: Dict[str, Any],
    templates: List[Dict[str, Any]],
    default_language: str = "mix",
) -> Optional[Dict[str, Any]]:
    channel = (message.get("channel") or "").lower()
    subject = (message.get("subject") or "").lower()
    body = (message.get("body") or "").lower()

    for template in templates:
        tmpl_channel = (template.get("channel") or "").lower()
        if tmpl_channel and tmpl_channel != channel:
            continue
        if not _keyword_match(subject, template.get("subject_keywords")):
            continue
        if not _keyword_match(body, template.get("body_keywords")):
            continue
        return template

    for template in templates:
        if template.get("is_default") and (
            template.get("language") in (None, "", default_language)
        ):
            return template

    return None


def render_template(template: Dict[str, Any], message: Dict[str, Any]) -> str:
    text = template.get("reply", "")
    safe_message = {
        "sender": message.get("sender", ""),
        "subject": message.get("subject", ""),
        "body": message.get("body", ""),
    }
    try:
        return text.format_map(safe_message)
    except KeyError:
        return text


def _keyword_match(text: str, keywords: Optional[List[str]]) -> bool:
    if not keywords:
        return True
    for keyword in keywords:
        if keyword.lower() in text:
            return True
    return False
