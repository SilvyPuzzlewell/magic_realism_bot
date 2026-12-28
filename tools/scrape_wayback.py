"""Collect @MagicRealismBot tweets from Wayback Machine captures.

Resumable: rerun it to carry on where it stopped.

    python tools/scrape_wayback.py              # everything
    python tools/scrape_wayback.py --limit 40   # a small trial
"""

import argparse
import errno
import html
import http.client
import json
import re
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HANDLE = "MagicRealismBot"
CDX = "https://web.archive.org/cdx/search/cdx?output=txt&fl=original,timestamp,statuscode,mimetype,length&url="
# Every tweet sampled in this id range (Aug 2020 to Nov 2021) was already in corpus/tweets.txt.
IN_CORPUS = range(1290933290224873472, 1465482969859035138 + 1)
STATUS_RE = re.compile(rf"/{HANDLE}/status(?:es)?/(\d{{17,}})", re.I)


def clean(fragment):
    fragment = re.sub(r'<img[^>]*\balt="([^"]*)"[^>]*>', r"\1", fragment)
    fragment = re.sub(r'<a[^>]*u-hidden[^>]*>.*?</a>', "", fragment, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def _meta(page, prop):
    for tag in re.findall(r"<meta[^>]*>", page):
        if f'property="{prop}"' in tag and (m := re.search(r'content="([^"]*)"', tag)):
            return html.unescape(m[1])
    return ""


def parse(page, url):
    """Return {tweet id: text} for the bot's own tweets on an archived page."""
    found = {}
    parts = re.split(r'data-tweet-id="(\d+)"', page)
    for tweet_id, body in zip(parts[1::2], parts[2::2]):
        author = re.search(r'data-screen-name="(\w+)"', body)
        text = re.search(r'<p class="[^"]*\btweet-text\b[^"]*"[^>]*>(.*?)</p>', body, re.S)
        if author and text and author[1].lower() == HANDLE.lower():
            found[tweet_id] = clean(text[1])
    if found:
        return found

    focal = STATUS_RE.search(url)
    if focal:
        # The focal tweet's own link comes after its text here, so the timeline
        # split below would pair its id with the first reply.
        text = _meta(page, "og:description").strip()
        if _meta(page, "og:title").startswith("Magic Realism Bot") and text:
            found[focal[1]] = re.sub(r"^“(.*)”$", r"\1", html.unescape(text), flags=re.S)
        return found

    parts = re.split(r'href="[^"]*?/(\w+)/status/(\d+)"[^>]*>\s*<time', page)
    for author, tweet_id, body in zip(parts[1::3], parts[2::3], parts[3::3]):
        text = re.search(r'(?:itemProp="articleBody"|data-testid="tweetText")[^>]*>(.*?)</div>', body, re.S)
        if text and author.lower() == HANDLE.lower():
            found[tweet_id] = clean(text[1])
    return found


def _offline(error):
    return isinstance(error, socket.gaierror) or getattr(error, "errno", None) in (errno.ENETUNREACH, errno.EHOSTUNREACH)


class Fetcher:
    """One request at a time: the archive blocks an address for minutes after about 20 quick ones."""

    def __init__(self, interval):
        self.interval = interval
        self.last = float("-inf")

    def get(self, url, timeout=60):
        attempt = 0
        while attempt < 7:
            time.sleep(max(0.0, self.last + self.interval - time.monotonic()))
            self.last = time.monotonic()
            try:
                with urllib.request.urlopen(url, timeout=timeout) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code not in (429, 502, 503, 504):
                    return ""
                reason, blocked = e.code, e.code == 429
            except (OSError, http.client.HTTPException) as e:
                reason, blocked = getattr(e, "reason", e), False
                if _offline(reason):
                    print(f"{time.strftime('%H:%M')} no network ({reason}); checking again in 300s", flush=True)
                    time.sleep(300)
                    continue
                blocked = isinstance(reason, ConnectionRefusedError)
            if blocked:
                self.interval = min(self.interval * 1.5, 30)
            pause = min((600 if blocked else 60) * 2 ** attempt, 3600)
            print(f"{time.strftime('%H:%M')} {'blocked' if blocked else 'failed'} ({reason}); waiting {pause}s", flush=True)
            time.sleep(pause)
            attempt += 1
        raise SystemExit("archive unreachable; rerun later to resume")


def load_index(fetcher, cache):
    rows = []
    for name, target in [("profile", f"twitter.com/{HANDLE}"), ("status", f"twitter.com/{HANDLE}/status/*")]:
        path = cache / f"{name}.cdx"
        if not path.exists():
            listing = fetcher.get(CDX + target, timeout=120)
            if not listing:
                raise SystemExit(f"no {name} index returned; rerun later")
            path.write_text(listing, encoding="utf-8")
        for line in path.read_text(encoding="utf-8").splitlines():
            f = line.split()
            if len(f) == 5 and f[2] == "200" and f[3] == "text/html":
                rows.append((name, f[0], f[1], int(f[4])))
    return rows


def plan(rows, have, done):
    """Profile pages first (about 20 tweets each), then tweets still missing, those likely to be new first."""
    profiles = [(u, ts) for kind, u, ts, _ in rows if kind == "profile"]
    yield "profiles", [c for c in profiles if c not in done]
    captures = {}
    for kind, u, ts, size in rows:
        m = STATUS_RE.search(u)
        if kind == "status" and m and (u, ts) not in done:
            captures.setdefault(m[1], []).append((size, u, ts))
    # Pages saved without their content are the smallest captures, so try the largest first.
    ranked = {i: [c[1:] for c in sorted(cs, reverse=True)] for i, cs in captures.items()}
    for label, in_corpus in [("tweets", False), ("tweets already in the corpus", True)]:
        group = {i: cs for i, cs in ranked.items() if (int(i) in IN_CORPUS) == in_corpus}
        for n in range(3):
            yield f"{label}, try {n + 1}", [cs[n] for i, cs in group.items() if len(cs) > n and i not in have]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "corpus" / "wayback.jsonl")
    ap.add_argument("--cache", type=Path, default=ROOT / ".wayback")
    ap.add_argument("--interval", type=float, default=5.0, help="minimum seconds between requests")
    ap.add_argument("--limit", type=int, help="stop after this many pages")
    args = ap.parse_args()

    args.cache.mkdir(exist_ok=True)
    done_path = args.cache / "done.txt"
    done = {tuple(l.split()) for l in done_path.read_text().splitlines()} if done_path.exists() else set()
    have = {json.loads(l)["id"] for l in args.out.open(encoding="utf-8")} if args.out.exists() else set()

    fetcher = Fetcher(args.interval)
    rows = load_index(fetcher, args.cache)
    left = args.limit if args.limit is not None else len(rows)

    with args.out.open("a", encoding="utf-8") as out, done_path.open("a") as log:
        for label, captures in plan(rows, have, done):
            captures = captures[:left]
            left -= len(captures)
            print(f"{label}: {len(captures)} pages to fetch", flush=True)
            for n, (url, ts) in enumerate(captures, 1):
                page = fetcher.get(f"https://web.archive.org/web/{ts}id_/{url}")
                for tweet_id, text in parse(page, url).items():
                    if tweet_id not in have:
                        have.add(tweet_id)
                        out.write(json.dumps({"id": tweet_id, "text": text}, ensure_ascii=False) + "\n")
                log.write(f"{url} {ts}\n")
                out.flush()
                log.flush()
                if n % 100 == 0:
                    print(f"  {n}/{len(captures)} pages, {len(have)} tweets", flush=True)
    print(f"{len(have)} tweets in {args.out}")


if __name__ == "__main__":
    main()
