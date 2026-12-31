"""Render progress messages. The release workflow also uses publish()."""
import json
import re
import time
import urllib.error
import urllib.request

SITE = "https://ashimpure.github.io/WO3UDEXL/"
PATH = "site/progress.json"


def projects(items):
    for item in items:
        yield item["id"], {k: v for k, v in item.items() if k != "substreams"}
        yield from projects(item.get("substreams", []))


def update_text(note):
    return (f'**{note["title"][:180]}** · {note["date"][:10]}\n'
            f'{note["detail"][:1450]}\n[Development log]({SITE}#updates)')


def page_text(keys, current):
    links = []
    for key in keys:
        if key not in current:
            continue
        item = current[key]
        if not re.fullmatch(r"[a-z0-9-]+", key):
            raise ValueError("Invalid tracker ID")
        links.append(f'• [{item["title"][:100]}]({SITE}project.html?id={key})')
    return "**Updated project pages**\n" + "\n".join(links) if links else None


def publish(url, text):
    if not re.fullmatch(r"https://discord\.com/api/webhooks/[0-9]+/[\w.-]+", url):
        raise SystemExit("Set DISCORD_PROGRESS_WEBHOOK to the progress channel webhook")
    data = json.dumps({"content": text, "allowed_mentions": {"parse": []},
                       "flags": 4}).encode()
    request = urllib.request.Request(url + "?wait=true", data, {
        "Content-Type": "application/json", "User-Agent": "WO3UDEXL-Tracker/1.0"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                response.read()
                return
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 3:
                raise SystemExit(f"Discord returned HTTP {error.code}") from None
            time.sleep(float(json.load(error)["retry_after"]) + 1)
        except OSError:
            raise SystemExit("Discord request failed. Check delivery before retrying.") from None
