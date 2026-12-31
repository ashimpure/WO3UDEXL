"""Keep Discord progress notes in sync with the latest published main snapshot."""
import base64
import json
import os
import re

from discord_progress import PATH, projects, page_text, update_text
from discord_note_sync import API, BRANCH, request

STATE = API + "/contents/progress.json"
CHANNEL = "1588145679895887902"
SERVER = "1588139519629070399"


def identify(old, new, keys, revision):
    """Keep explicit IDs even across total rewrites. Accept new notes without IDs."""
    if len(keys) != len(old) or len(set(keys)) != len(keys):
        raise ValueError("Invalid tracker checkpoint")
    result = [n.get("id") for n in new]
    explicit = [k for k in result if k is not None]
    if any(not re.fullmatch(r"[a-z0-9-]{1,80}", k) for k in explicit) or len(set(explicit)) != len(explicit):
        raise ValueError("Use a unique, stable update ID")
    remaining = {k: n for k, n in zip(keys, old) if k not in explicit}
    for fields in (("title", "date", "detail"), ("title",), ("detail",)):
        for i, note in enumerate(new):
            if result[i]:
                continue
            def matches(other):
                return all(other[f] == note[f] for f in fields)
            candidates = [k for k, n in remaining.items() if matches(n)]
            if len(candidates) == 1 and sum(matches(n) for j, n in enumerate(new) if not result[j]) == 1:
                result[i] = candidates[0]
                del remaining[candidates[0]]
    for i, key in enumerate(result):
        if not key:
            if remaining:
                raise ValueError("Ambiguous update. Keep the original ID or supply a unique ID for a new entry.")
            result[i] = f"auto-{revision}-{i}"
    if len(set(result)) != len(result):
        raise ValueError("Conflicting update IDs")
    return result


def plan(old, new, state, revision, check=False):
    before = dict(zip(state["keys"], old["updates"]))
    keys = identify(old["updates"], new["updates"], state["keys"], revision)
    work = {}
    for key, note in reversed(list(zip(keys, new["updates"]))):
        name = "note-" + key
        if key in before:
            if name not in state["messages"]:
                continue  # Never backfill old entries without a Discord post.
            if not check and update_text(before[key]) == update_text(note):
                continue
        work[name] = update_text(note)

    prior = dict(projects(old["streams"]))
    current = dict(projects(new["streams"]))
    if len(current) != len(list(projects(new["streams"]))):
        raise ValueError("Duplicate project IDs")
    covered = set()
    for name, page_ids in state["groups"].items():
        covered.update(page_ids)
        text = page_text(page_ids, current)
        if text and (check or text != page_text(page_ids, prior)
                     or state["messages"].get(name) == "pending"):
            work[name] = text
    # Existing links always open live pages. Only add another link post for
    # pages without an existing Discord link, never for a wording correction.
    fresh = [k for k, v in current.items() if k not in covered and prior.get(k) != v]
    for i in range(0, len(fresh), 6):
        name = f"pages-{revision}-{i}"
        state["groups"][name] = fresh[i:i+6]
        work[name] = page_text(state["groups"][name], current)
    return keys, work


def decode(record):
    return json.loads(base64.b64decode(record["content"]))


def deliver(work, state, url, save, preview):
    for key, text in work.items():
        mid = state["messages"].get(key)
        payload = {"content": text, "flags": 4, "allowed_mentions": {"parse": []}}
        if len(text.encode("utf-16-le")) > 4000:
            raise ValueError("Discord message too long")
        if mid:
            if not re.fullmatch(r"[0-9]{16,21}", mid):
                raise SystemExit("Unconfirmed delivery. Check Discord before retrying.")
            endpoint = f"{url}/messages/{mid}"
            message = request(endpoint)
            if message["channel_id"] != CHANNEL or message["id"] != mid:
                raise SystemExit("Unexpected Discord message")
            if message["content"] == text:
                print("Matched", key, mid)
                continue
            print("Would edit" if preview else "Editing", key, mid)
            if not preview and request(endpoint, "PATCH", payload)["id"] != mid:
                raise SystemExit("Unexpected Discord edit response")
        elif not preview:
            state["messages"][key] = "pending"
            save()
            posted = request(url + "?wait=true", "POST", payload)
            if posted["channel_id"] != CHANNEL or not re.fullmatch(r"[0-9]{16,21}", posted["id"]):
                raise SystemExit("Unexpected Discord delivery")
            state["messages"][key] = posted["id"]
            save()
            print("Posted", key)
        else:
            print("Would post", key)


def main():
    url = os.environ["DISCORD_URL"]
    if not re.fullmatch(r"https://discord\.com/api/webhooks/[0-9]+/[\w.-]+", url):
        raise SystemExit("Missing progress webhook")
    meta = request(url)
    if meta.get("channel_id") != CHANNEL or meta.get("guild_id") != SERVER:
        raise SystemExit("Wrong progress channel")
    record = request(STATE + "?ref=" + BRANCH)
    state, sha = decode(record), record["sha"]
    snapshot = state["snapshot"]
    if not re.fullmatch("[0-9a-f]{40}", snapshot):
        raise ValueError("Invalid snapshot")
    latest = request(f"{API}/contents/{PATH}?ref=main")
    old = decode(request(f"{API}/git/blobs/{snapshot}"))
    preview = os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch"
    keys, work = plan(old, decode(latest), state, latest["sha"], check=preview)

    def save():
        nonlocal sha
        raw = (json.dumps(state, sort_keys=True, indent=2) + "\n").encode()
        data = {"branch": BRANCH, "message": "Checkpoint Discord tracker IDs",
                "sha": sha, "content": base64.b64encode(raw).decode()}
        sha = request(STATE, "PUT", data)["content"]["sha"]

    deliver(work, state, url, save, preview)
    if not preview and snapshot != latest["sha"]:
        state.update(snapshot=latest["sha"], keys=keys)
        save()
    print("Preview complete" if preview else "Progress synced", len(work))


if __name__ == "__main__":
    main()
