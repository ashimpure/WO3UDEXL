"""Send only new public tracker notes and links to changed project pages."""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request

SITE = "https://ashimpure.github.io/WO3UDEXL/"
PATH = "site/progress.json"


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8").strip()


def projects(items):
    for item in items:
        yield item["id"], {k: v for k, v in item.items() if k != "substreams"}
        yield from projects(item.get("substreams", []))


def messages(old, new):
    prior = dict(projects(old["streams"]))
    for note in reversed(new["updates"]):
        if note not in old["updates"]:
            yield (f'**{note["title"][:180]}** · {note["date"][:10]}\n'
                   f'{note["detail"][:1450]}\n[Development log]({SITE}#updates)')
    links = []
    for key, item in projects(new["streams"]):
        if prior.get(key) == item:
            continue
        if not re.fullmatch(r"[a-z0-9-]+", key):
            raise ValueError("Invalid tracker ID")
        links.append(f'• [{item["title"][:100]}]({SITE}project.html?id={key})')
    for i in range(0, len(links), 6):
        yield "**Updated project pages**\n" + "\n".join(links[i:i + 6])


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


if __name__ == "__main__":
    base = os.environ.get("BEFORE") or git("log", "-1", "--format=%H", "--", PATH) + "^"
    if not re.fullmatch(r"[a-f0-9]{40}\^?", base):
        raise SystemExit("Invalid comparison revision")
    old = json.loads(git("show", f"{base}:{PATH}"))
    new = json.loads(git("show", f"HEAD:{PATH}"))
    preview = os.environ.get("PREVIEW", "true").lower() == "true"
    if not preview and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        # A manual live run is a single announcement, never a bulk replay.
        latest = max(new["updates"], key=lambda item: item["date"])
        new["updates"] = [latest]
        old = {"updates": [], "streams": new["streams"]}
    for message in messages(old, new):
        if preview:
            print(message)
        else:
            publish(os.environ.get("DISCORD_URL", ""), message)
            time.sleep(1)
