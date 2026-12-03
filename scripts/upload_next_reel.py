#!/usr/bin/env python3
"""Pick the next pending Reel from REELS_MANIFEST.md (max 10/day) and trigger Zapier webhook."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
MANIFEST_PATH = Path(__file__).resolve().parent.parent / "REELS_MANIFEST.md"
MAX_PER_DAY = 10

ROW_RE = re.compile(
    r"^\|\s*(?P<num>\d+)\s*\|\s*`(?P<orig>[^`]+)`\s*\|\s*`(?P<file>[^`]+)`\s*\|\s*(?P<day>Day \d+)\s*\|\s*(?P<time>\d{2}:\d{2})\s*\|\s*(?P<status>[^|]+?)\s*\|\s*`(?P<url>[^`]+)`\s*\|$"
)


def extract_caption(text: str, filename: str) -> str:
    marker = f"### {filename}\n"
    idx = text.find(marker)
    if idx == -1:
        return ""
    rest = text[idx + len(marker) :]
    lines: list[str] = []
    for line in rest.splitlines():
        if line.startswith("### ") or line.startswith("---"):
            break
        if line.startswith(">"):
            lines.append(line[1:].lstrip(" "))
    return "\n".join(lines).strip()


def main() -> int:
    webhook_url = os.environ.get("ZAPIER_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print("ZAPIER_WEBHOOK_URL is not set", file=sys.stderr)
        return 1

    text = MANIFEST_PATH.read_text(encoding="utf-8")
    now_ist = datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")
    posted_today = len(re.findall(rf"`posted \({re.escape(today_str)}\b", text))
    if posted_today >= MAX_PER_DAY:
        print(f"Daily cap reached ({posted_today}/{MAX_PER_DAY} posted on {today_str}).")
        return 0

    lines = text.splitlines()
    target_idx = None
    target_match = None
    for i, line in enumerate(lines):
        m = ROW_RE.match(line.strip())
        if m and m.group("status").strip("` ") == "pending":
            target_idx = i
            target_match = m
            break

    if target_idx is None or target_match is None:
        print("No pending Reels left in REELS_MANIFEST.md.")
        return 0

    filename = target_match.group("file")
    video_url = target_match.group("url")
    caption = extract_caption(text, filename)

    payload = json.dumps({"video_url": video_url, "caption": caption}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        print(f"Webhook triggered for {filename}: HTTP {resp.status} {body}")

    stamp = now_ist.strftime("%Y-%m-%d %H:%M IST")
    lines[target_idx] = (
        f"| {target_match.group('num')} "
        f"| `{target_match.group('orig')}` "
        f"| `{filename}` "
        f"| {target_match.group('day')} "
        f"| {target_match.group('time')} "
        f"| `posted ({stamp})` "
        f"| `{video_url}` |"
    )
    MANIFEST_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Marked {filename} as posted ({stamp}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
