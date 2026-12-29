"""Post one generated tweet to Bluesky.

    python3 tools/post_bluesky.py               # dry run: print a tweet, send nothing
    python3 tools/post_bluesky.py --post        # publish a tweet
    python3 tools/post_bluesky.py --post --min-hours 4   # only if the last post is that old
    python3 tools/post_bluesky.py --label-bot   # run once: mark the account as automated

All but the dry run read BLUESKY_HANDLE and BLUESKY_APP_PASSWORD from the environment.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mrbot import load  # noqa: E402

SERVICE = "https://bsky.social"
MAX_LEN = 300  # Bluesky's limit


def call(method, token=None, body=None, **params):
    """Call an XRPC method: POST when there is a body, GET otherwise."""
    url = f"{SERVICE}/xrpc/{method}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} failed: {e.code} {e.read().decode(errors='replace')[:300]}")
    except OSError as e:
        # No retry: the request may have gone through, and a retry would post twice.
        sys.exit(f"{method} failed: {e}")


def login():
    handle, password = os.environ.get("BLUESKY_HANDLE"), os.environ.get("BLUESKY_APP_PASSWORD")
    if not handle or not password:
        sys.exit("Set BLUESKY_HANDLE and BLUESKY_APP_PASSWORD first.")
    return call("com.atproto.server.createSession",
                body={"identifier": handle.lstrip("@"), "password": password})


def publish(session, text):
    """Post the text and return its web address."""
    record = {
        "$type": "app.bsky.feed.post",
        "text": text,
        "createdAt": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "langs": ["en"],
    }
    created = call("com.atproto.repo.createRecord", session["accessJwt"],
                   {"repo": session["did"], "collection": record["$type"], "record": record})
    return f"https://bsky.app/profile/{session['handle']}/post/{created['uri'].rsplit('/', 1)[1]}"


def hours_since_last_post(session):
    """Return the age of the account's newest post, or infinity if it has none."""
    records = call("com.atproto.repo.listRecords", session["accessJwt"],
                   repo=session["did"], collection="app.bsky.feed.post", limit=1)["records"]
    if not records:
        return float("inf")
    last = datetime.fromisoformat(records[0]["value"]["createdAt"])
    return (datetime.now(timezone.utc) - last).total_seconds() / 3600


def label_bot(session):
    """Add the "bot" self-label to the profile, keeping everything else on it."""
    where = {"repo": session["did"], "collection": "app.bsky.actor.profile", "rkey": "self"}
    current = call("com.atproto.repo.getRecord", session["accessJwt"], **where)
    profile = current["value"]
    labels = profile.get("labels", {}).get("values", [])
    if {"val": "bot"} in labels:
        return
    profile["labels"] = {"$type": "com.atproto.label.defs#selfLabels", "values": [*labels, {"val": "bot"}]}
    call("com.atproto.repo.putRecord", session["accessJwt"],
         {**where, "record": profile, "swapRecord": current["cid"]})


def main():
    ap = argparse.ArgumentParser(description="Post one generated tweet to Bluesky.")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--post", action="store_true", help="publish instead of only printing")
    mode.add_argument("--label-bot", action="store_true", help="mark the account as automated")
    ap.add_argument("--min-hours", type=float, default=0, metavar="H",
                    help="with --post: do nothing if the last post is younger than this")
    args = ap.parse_args()

    if args.label_bot:
        label_bot(login())
        print("The account is labelled as a bot.")
        return

    grammar = load()
    text = grammar.generate()
    if len(text) > MAX_LEN or grammar.forbidden(text):
        sys.exit("Refusing to post an unsuitable tweet.")
    if not args.post:
        print(text)
        print("(dry run, nothing was posted)")
        return

    session = login()
    if args.min_hours and (age := hours_since_last_post(session)) < args.min_hours:
        print(f"The last post is {age:.1f} hours old, nothing was posted.")
        return
    print(text)
    print(publish(session, text))


if __name__ == "__main__":
    main()
