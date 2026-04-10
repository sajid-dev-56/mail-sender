#!/usr/bin/env python3
"""
Claude API key verifier.

Run the script, paste your Claude API key, and it will test the key instantly.

Examples:
    python3 verify_api_key.py

    python3 verify_api_key.py --api-key sk-ant-xxxx

    ANTHROPIC_API_KEY=sk-ant-xxxx python3 verify_api_key.py
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Optional, Tuple


CLAUDE_MODELS_ENDPOINT = "https://api.anthropic.com/v1/models"
ANTHROPIC_VERSION = "2023-06-01"


def verify_claude_api_key(api_key: str, timeout: int = 10) -> Tuple[str, Optional[int], str]:
    """
    Returns:
      (result, status_code, message)

    result:
          VALID   -> key appears valid for Claude API
      INVALID -> key rejected (usually 401/403)
      UNKNOWN -> request failed for non-auth reason
    """
    headers = {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "Accept": "application/json",
        "User-Agent": "claude-key-verifier/1.0",
    }

    request = urllib.request.Request(CLAUDE_MODELS_ENDPOINT, method="GET", headers=headers)

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            code = response.getcode()
            if code == 200:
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
            return "VALID", exc.code, "Key seems valid, but rate limited (HTTP 429)."

        details = ""
        if body:
            # Keep output short and avoid leaking too much data.
            cleaned = " ".join(body.split())[:180]
            details = f" Body: {cleaned}"

        return "UNKNOWN", exc.code, f"HTTP error {exc.code}.{details}"

    except urllib.error.URLError as exc:
        return "UNKNOWN", None, f"Network/URL error: {exc.reason}"

    except Exception as exc:
        return "UNKNOWN", None, f"Unexpected error: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify if a Claude API key is valid.")
    parser.add_argument("--api-key", help="Claude API key (optional; if not set, you will be prompted)")
    parser.add_argument("--timeout", type=int, default=10, help="Request timeout in seconds (default: 10)")
    parser.add_argument("--json", action="store_true", help="Print output in JSON")
    args = parser.parse_args()

    api_key = args.api_key or os.getenv("ANTHROPIC_API_KEY") or os.getenv("API_KEY")
    if not api_key:
        print("Claude API Key Tester")
        print("Paste your key below to start testing.")
        api_key = getpass.getpass("Claude API key: ").strip()

    if not api_key:
        print("Error: API key is required.", file=sys.stderr)
        return 2

    print("Testing key with Claude API...")
    result, status_code, message = verify_claude_api_key(api_key=api_key, timeout=args.timeout)

    output = {
        "result": result,
        "status_code": status_code,
        "message": message,
        "endpoint": CLAUDE_MODELS_ENDPOINT,
    }

    if args.json:
        print(json.dumps(output, indent=2))
    else:
        status_part = f"HTTP {status_code}" if status_code is not None else "no-http-status"
        print(f"[{result}] {status_part} - {message}")

    if result == "VALID":
        return 0
    if result == "INVALID":
        return 1
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
