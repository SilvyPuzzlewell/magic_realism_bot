import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from scrape_wayback import parse  # noqa: E402

STATUS_URL = "https://twitter.com/MagicRealismBot/status/1000397953863839745"


def test_old_layout_keeps_only_the_bots_own_tweets():
    page = """
    <div data-tweet-id="111" data-screen-name="MagicRealismBot">
      <p class="TweetTextSize js-tweet-text tweet-text" lang="en">A king&#39;s <b>owl</b>.</p></div>
    <div data-tweet-id="222" data-screen-name="someone_else">
      <p class="TweetTextSize js-tweet-text tweet-text" lang="en">lol</p></div>"""
    assert parse(page, STATUS_URL) == {"111": "A king's owl."}


def test_new_status_page_is_not_confused_by_replies():
    page = """
    <meta content="Magic Realism Bot on X" property="og:title"/>
    <meta content="A sea serpent." property="og:description"/>
    <a href="/MagicRealismBot/status/1000397953863839745"><time>1h</time></a>
    <div data-testid="tweetText">a reply</div>"""
    assert parse(page, STATUS_URL) == {"1000397953863839745": "A sea serpent."}


def test_page_saved_without_content_yields_nothing():
    assert parse("<html>JavaScript is not available.</html>", STATUS_URL) == {}
