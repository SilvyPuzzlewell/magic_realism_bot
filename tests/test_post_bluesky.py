import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import post_bluesky  # noqa: E402

SESSION = {"accessJwt": "token", "did": "did:plc:abc", "handle": "bot.example"}


@pytest.fixture
def calls(monkeypatch):
    """Replace the network: record each call and answer with a canned reply."""
    made = []
    replies = {
        "com.atproto.repo.createRecord": {"uri": "at://did:plc:abc/app.bsky.feed.post/3kxyz"},
        "com.atproto.repo.getRecord": {"cid": "cid1", "value": {"displayName": "Bot", "avatar": "picture"}},
    }

    def fake_call(method, token=None, body=None, **params):
        made.append((method, body))
        return replies.get(method, {})

    monkeypatch.setattr(post_bluesky, "call", fake_call)
    return made


def test_dry_run_sends_nothing(calls, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["post_bluesky.py"])
    post_bluesky.main()
    assert calls == []
    assert "nothing was posted" in capsys.readouterr().out


def test_publish_creates_a_post_and_returns_its_address(calls):
    url = post_bluesky.publish(SESSION, "An owl sings.")
    assert url == "https://bsky.app/profile/bot.example/post/3kxyz"
    method, body = calls[0]
    assert method == "com.atproto.repo.createRecord"
    assert (body["repo"], body["collection"]) == ("did:plc:abc", "app.bsky.feed.post")
    assert body["record"]["text"] == "An owl sings."


def test_labelling_as_a_bot_keeps_the_rest_of_the_profile(calls):
    post_bluesky.label_bot(SESSION)
    method, body = calls[-1]
    assert method == "com.atproto.repo.putRecord"
    assert body["swapRecord"] == "cid1"
    assert body["record"] == {
        "displayName": "Bot",
        "avatar": "picture",
        "labels": {"$type": "com.atproto.label.defs#selfLabels", "values": [{"val": "bot"}]},
    }
