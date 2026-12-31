"""Store only release/message IDs on a separate branch. No tag-based lookup."""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.request

API = "https://api.github.com/repos/ashimpure/WO3UDEXL"
BRANCH = "discord-message-ids"


def request(url, method="GET", payload=None, *, missing=False):
    github = url.startswith(API + "/")
    headers = {"User-Agent": "WO3UDEXL/1.0", "Content-Type": "application/json"}
    if github:
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data, headers, method=method)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404 and missing and github and method == "GET":
                return None
            # Concurrent updates to different files on the ID branch can conflict.
            if attempt < 3 and (error.code == 429 or
                                (github and method == "PUT" and error.code == 409)):
                time.sleep(2 ** attempt + 1)
                continue
            service = "GitHub" if github else "Discord"
            raise SystemExit(f"{service} {method} returned {error.code}. Check the saved ID before retrying.") from None
        except (OSError, ValueError):
            raise SystemExit(f"Could not confirm {method}. Check delivery before retrying.") from None


def check_branch():
    if request(f"{API}/branches/{BRANCH}")["name"] != BRANCH:
        raise SystemExit("Message ID branch unavailable")
    print("Verified ID branch")


def read_record(path):
    record = request(f"{path}?ref={BRANCH}", missing=True)
    if record is None:
        return None, None
    value = base64.b64decode(record["content"]).decode("ascii").strip()
    if value not in ("pending", "empty") and not re.fullmatch(r"[0-9]{16,21}", value):
        raise SystemExit("Unexpected message ID")
    return value, record["sha"]


def store(path, value, sha):
    data = {"branch": BRANCH, "message": "Track Discord release post",
            "content": base64.b64encode((value + "\n").encode()).decode()}
    if sha:
        data["sha"] = sha
    return request(path, "PUT", data)["content"]["sha"]


def sync(feed, url, event, render, verify):
    rid = event["release"]["id"]
    if type(rid) is not int or feed not in ("alpha", "issues"):
        raise SystemExit("Invalid release or feed")
    path = f"{API}/contents/{feed}/{rid}.txt"
    saved, sha = read_record(path)
    if saved is None and event["action"] != "published":
        print("Untracked release. Leaving earlier posts alone.")
        return
    if saved == "pending":
        raise SystemExit("Previous delivery uncertain. Reconcile the Discord message ID before retrying.")
    # Fetch the latest body even on reruns or when edits arrive out of order.
    release = request(f"{API}/releases/{rid}")
    if release["id"] != rid or release.get("draft", True) or not release.get("published_at"):
        return
    existing = saved not in (None, "empty")
    text = render(feed, release, existing=existing)
    if not text:
        if saved is None and feed == "issues" and render("issues", release, existing=True):
            store(path, "empty", None)
        return
    verify(feed, url)
    payload = {"content": text, "allowed_mentions": {"parse": []}, "flags": 4}
    if existing:
        endpoint = f"{url}/messages/{saved}"
        current = request(endpoint)
        if current["content"] == text:
            print("Already current")
            return
        if request(endpoint, "PATCH", payload)["id"] != saved:
            raise SystemExit("Discord returned an unexpected message ID")
        print("Edited existing release post")
        return
    # Reserve before POST. A failed write or a missing Discord message must
    # never turn a rerun into a second POST.
    sha = store(path, "pending", sha)
    mid = request(url + "?wait=true", "POST", payload)["id"]
    if not re.fullmatch(r"[0-9]{16,21}", mid):
        raise SystemExit("Missing Discord message ID")
    store(path, mid, sha)
    print("Created release post")
