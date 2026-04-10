#!/usr/bin/env python3
"""
Universal API key tester.

Supports quick verification for:
- OpenAI / ChatGPT
- Anthropic Claude
- Google Gemini
- Custom APIs

Usage:
  python3 universal_api_tester.py

Non-interactive examples:
  python3 universal_api_tester.py --provider openai --api-key YOUR_KEY
  python3 universal_api_tester.py --provider claude --api-key YOUR_KEY
  python3 universal_api_tester.py --provider gemini --api-key YOUR_KEY
  python3 universal_api_tester.py --provider custom --api-key YOUR_KEY --endpoint https://api.example.com/check
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Dict, Optional, Set, Tuple


USER_AGENT = "universal-api-key-tester/1.0"


@dataclass
class RequestConfig:
    provider: str
    endpoint: str
    method: str
    headers: Dict[str, str]
    body: Optional[str]
    valid_statuses: Set[int]


def parse_status_codes(raw: str) -> Set[int]:
    values: Set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        values.add(int(part))
    if not values:
        raise ValueError("At least one status code is required.")
    return values


def mask_key(key: str) -> str:
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}...{key[-4:]}"


def prompt_provider() -> str:
    print("Select API provider:")
    print("  1) openai (ChatGPT)")
    print("  2) claude (Anthropic)")
    print("  3) gemini (Google)")
    print("  4) custom")

    mapping = {
        "1": "openai",
        "2": "claude",
        "3": "gemini",
        "4": "custom",
        "openai": "openai",
        "chatgpt": "openai",
        "claude": "claude",
        "anthropic": "claude",
        "gemini": "gemini",
        "google": "gemini",
        "custom": "custom",
    }

    while True:
        raw = input("Provider: ").strip().lower()
        provider = mapping.get(raw)
        if provider:
            return provider
        print("Invalid choice. Try again.")


def get_api_key(provider: str, provided_key: Optional[str]) -> str:
    if provided_key:
        return provided_key.strip()

    env_keys = {
        "openai": ["OPENAI_API_KEY", "API_KEY"],
        "claude": ["ANTHROPIC_API_KEY", "API_KEY"],
        "gemini": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "API_KEY"],
        "custom": ["API_KEY"],
    }

    for env_name in env_keys.get(provider, ["API_KEY"]):
        value = os.getenv(env_name)
        if value:
            return value.strip()

    return getpass.getpass("API key: ").strip()


def get_any_api_key(provided_key: Optional[str]) -> str:
    if provided_key:
        return provided_key.strip()

    for env_name in ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "API_KEY"]:
        value = os.getenv(env_name)
        if value:
            return value.strip()

    return getpass.getpass("API key: ").strip()


def detect_provider_from_key(api_key: str) -> Optional[str]:
    key = api_key.strip()
    if key.startswith("sk-ant-"):
        return "claude"
    if key.startswith("AIza"):
        return "gemini"
    if key.startswith("sk-"):
        return "openai"
    return None


def build_config(provider: str, api_key: str, args: argparse.Namespace) -> RequestConfig:
    provider = provider.lower()

    if provider == "openai":
        endpoint = args.endpoint or "https://api.openai.com/v1/models"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        return RequestConfig(
            provider="openai",
            endpoint=endpoint,
            method=args.method.upper(),
            headers=headers,
            body=args.body,
            valid_statuses=parse_status_codes(args.valid_statuses),
        )

    if provider == "claude":
        endpoint = args.endpoint or "https://api.anthropic.com/v1/models"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        return RequestConfig(
            provider="claude",
            endpoint=endpoint,
            method=args.method.upper(),
            headers=headers,
            body=args.body,
            valid_statuses=parse_status_codes(args.valid_statuses),
        )

    if provider == "gemini":
        endpoint_base = args.endpoint or "https://generativelanguage.googleapis.com/v1beta/models"
        separator = "&" if "?" in endpoint_base else "?"
        endpoint = f"{endpoint_base}{separator}key={urllib.parse.quote(api_key, safe='')}"
        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        return RequestConfig(
            provider="gemini",
            endpoint=endpoint,
            method=args.method.upper(),
            headers=headers,
            body=args.body,
            valid_statuses=parse_status_codes(args.valid_statuses),
        )

    # custom mode
    endpoint = args.endpoint
    header = args.header
    prefix = args.prefix

    if not endpoint:
        endpoint = input("Custom endpoint (required): ").strip()
    if not endpoint:
        raise ValueError("Custom mode requires endpoint.")

    if not header:
        header = input("Auth header name [Authorization]: ").strip() or "Authorization"

    if prefix is None:
        prefix_raw = input("Auth prefix [Bearer] (leave empty for none): ").strip()
        prefix = prefix_raw if prefix_raw else "Bearer"

    method = args.method.upper()
    if not method:
        method = "GET"

    body = args.body
    if method in {"POST", "PUT", "PATCH"} and body is None:
        body = input("Optional JSON body (leave empty for none): ").strip() or None

    if not args.valid_statuses:
        raw_status = input("Valid status codes [200]: ").strip() or "200"
    else:
        raw_status = args.valid_statuses

    auth_value = api_key if not prefix else f"{prefix} {api_key}"
    headers = {
        header: auth_value,
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }

    return RequestConfig(
        provider="custom",
        endpoint=endpoint,
        method=method,
        headers=headers,
        body=body,
        valid_statuses=parse_status_codes(raw_status),
    )


def run_test(config: RequestConfig, timeout: int) -> Tuple[str, Optional[int], str]:
    data = None
    if config.body:
        data = config.body.encode("utf-8")
        config.headers.setdefault("Content-Type", "application/json")

    request = urllib.request.Request(
        config.endpoint,
        method=config.method,
        headers=config.headers,
        data=data,
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            code = response.getcode()
            if code in config.valid_statuses:
                return "VALID", code, f"Accepted (HTTP {code})."
            return "UNKNOWN", code, f"Unexpected success status (HTTP {code})."

    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="ignore")
        except Exception:
            body = ""

        if exc.code in (401, 403):
            return "INVALID", exc.code, f"Rejected by server (HTTP {exc.code})."

        if exc.code == 429:
            return "VALID", exc.code, "Possibly valid key, but rate limited (HTTP 429)."

        details = ""
        if body:
            clean_body = " ".join(body.split())[:220]
            details = f" Body: {clean_body}"

        return "UNKNOWN", exc.code, f"HTTP error {exc.code}.{details}"

    except urllib.error.URLError as exc:
        return "UNKNOWN", None, f"Network/URL error: {exc.reason}"

    except Exception as exc:
        return "UNKNOWN", None, f"Unexpected error: {exc}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Test API keys for OpenAI, Claude, Gemini, or custom APIs.")
    parser.add_argument("--provider", choices=["openai", "claude", "gemini", "custom"], help="Target provider")
    parser.add_argument("--api-key", help="API key (if omitted, env or prompt is used)")
    parser.add_argument("--endpoint", help="Override endpoint (or required in custom mode)")
    parser.add_argument("--header", help="Custom mode auth header name")
    parser.add_argument("--prefix", help="Custom mode auth prefix, e.g., Bearer. Use empty string for no prefix.")
    parser.add_argument("--method", default="GET", help="HTTP method (default: GET)")
    parser.add_argument("--body", help="Optional JSON body for request")
    parser.add_argument("--valid-statuses", default="200", help="Comma-separated valid status codes (default: 200)")
    parser.add_argument("--timeout", type=int, default=12, help="Timeout in seconds (default: 12)")
    parser.add_argument("--json", action="store_true", help="Print result as JSON")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    provider = args.provider

    if not args.api_key and not any(
        os.getenv(k)
        for k in ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "API_KEY"]
    ):
        print("Paste your API key to start testing.")

    if provider:
        api_key = get_api_key(provider, args.api_key)
    else:
        api_key = get_any_api_key(args.api_key)
        provider = detect_provider_from_key(api_key)
        if provider:
            print(f"Detected provider: {provider}")
        else:
            provider = prompt_provider()

    if not api_key:
        print("Error: API key is required.", file=sys.stderr)
        return 2

    if args.prefix == "":
        args.prefix = ""

    try:
        config = build_config(provider, api_key, args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(f"Testing {config.provider} API key ({mask_key(api_key)})...")
    result, status_code, message = run_test(config, timeout=args.timeout)

    output = {
        "provider": config.provider,
        "result": result,
        "status_code": status_code,
        "message": message,
        "endpoint": config.endpoint,
        "method": config.method,
    }

    if args.json:
        print(json.dumps(output, indent=2))
    else:
        status_text = f"HTTP {status_code}" if status_code is not None else "no-http-status"
        print(f"[{result}] {status_text} - {message}")

    if result == "VALID":
        return 0
    if result == "INVALID":
        return 1
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
