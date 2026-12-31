"""Publish new build notes from GitHub Releases. Manual dispatch never posts."""
import json
import os
import re
import urllib.request
from pathlib import Path

SERVER = "1588139519629070399"
CHANNELS = {"issues": "1588170844356739072", "alpha": "1588170909762592969"}
VERSION = re.compile(r"v?\d+(?:\.\d+){1,3}(?:[-.]?(alpha|beta|rc|dev)[.-]?\d*[a-z]?)?", re.I)
CHANGES = {"added", "changed", "fixed", "removed", "changes", "fixes", "improved",
           "new", "improvements", "what's changed", "what's new", "bug fixes"}


def sections(body):
    # Only use bullets under explicit headings. Ignore introductions, footers,
    # checksums, code samples and HTML comments.
    section = ""
    fence = None
    for raw in re.sub(r"<!--.*?(?:-->|\Z)", "", body, flags=re.S).splitlines():
        line = raw.strip()
        if line.startswith(("~~~", chr(96) * 3)):
            if not fence:
                fence = line[:3]
            elif line.startswith(fence):
                fence = None
            continue
        if fence:
            continue
        heading = re.fullmatch(r"#{1,6}\s+(.+)", line)
        if heading:
            section = heading[1].strip("* #:").lower().replace("’", "'")
        elif re.match(r"^[-*+]\s+", line):
            if section and not re.search(r"sha-?256|/api/webhooks/|discord\.gg/", line, re.I):
                yield section, line[2:].strip()
        elif line:
            section = ""


def message(feed, release, *, existing=False):
    tag = release.get("tag_name", "")
    version = VERSION.fullmatch(tag)
    if not version or release.get("draft", True) or not release.get("published_at"):
        return
    if feed == "alpha" and (version[1] or "").lower() != "alpha":
        return
    groups = {}
    for title, item in sections(release.get("body") or ""):
        if title in ({"known issues"} if feed == "issues" else CHANGES):
            groups.setdefault(title, []).append(item)
    if feed == "issues" and not groups and not existing:
        print("::warning::No Known issues bullets. No public post made.")
        return
    label = "Known issues" if feed == "issues" else "Alpha changelog"
    text = f"**{label} • {tag}**\n"
    if feed == "issues" and not groups:
        text += "The current release notes don't list any known issues for this build.\n"
    footer = f"\n[Release notes](<https://github.com/ashimpure/WO3UDEXL/releases/tag/{tag}>)"
    if feed == "alpha":
        footer += " · <#1588142054960140370>"
    else:
        footer += " · <#1588146106598952960>"
    lines = []
    for title, items in groups.items():
        for i, item in enumerate(items):
            prefix = f"\n**{title.capitalize()}**\n" if i == 0 and feed == "alpha" else ""
            lines.append(prefix + "- " + item + "\n")
    for line in lines:
        if len((text + line + footer).encode("utf-16-le")) > 3820:
            text += "\nSee the release notes for the full list.\n"
            break
        text += line
    return text + footer


def verify(feed, url):
    if not re.fullmatch(r"https://discord\.com/api/webhooks/[0-9]+/[\w.-]+", url):
        raise SystemExit("Missing or invalid channel webhook")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "WO3UDEXL/1.0"})
        with urllib.request.urlopen(req, timeout=15) as response:
            meta = json.load(response)
    except Exception:
        raise SystemExit("Could not verify Discord destination") from None
    if meta.get("guild_id") != SERVER or meta.get("channel_id") != CHANNELS[feed]:
        raise SystemExit("Wrong Discord server or channel. Nothing sent.")
    print("Verified destination", feed, CHANNELS[feed])


if __name__ == "__main__":
    feed = os.environ["FEED"]
    url = os.environ["ALPHA_WEBHOOK" if feed == "alpha" else "WEBHOOK"]
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    if os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch":
        verify(feed, url)
        from discord_note_sync import check_branch
        check_branch()
    elif event.get("action") in ("published", "edited"):
        from discord_note_sync import sync
        sync(feed, url, event, message, verify)
