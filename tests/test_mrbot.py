import random

import pytest

from mrbot import load
from mrbot.cleanup import clean
from mrbot.grammar import Grammar, GrammarError
from mrbot.inflect import pluralize


@pytest.mark.parametrize("raw, expected", [
    ("a owl sees a cat.", "An owl sees a cat."),
    ("a university student finds a umbrella.", "A university student finds an umbrella."),
    ("a HR manager hears a SQL injection.", "An HR manager hears an SQL injection."),
    ("an 18th century king and a 100-year-old queen.", "An 18th century king and a 100-year-old queen."),
    ("a hour passes. it says: \"stop.\"", "An hour passes. It says: \"Stop.\""),
])
def test_cleanup_fixes_articles_and_capitalisation(raw, expected):
    assert clean(raw) == expected


@pytest.mark.parametrize("noun, plural", [
    ("goose", "geese"),
    ("butterfly", "butterflies"),
    ("sandwich", "sandwiches"),
    ("PhD thesis", "PhD theses"),
    ("fisherman", "fishermen"),
    ("shaman", "shamans"),
    ("werewolf", "werewolves"),
    ("giant squid", "giant squids"),
    ("professor of English literature", "professors of English literature"),
])
def test_pluralize_inflects_the_head_noun(noun, plural):
    assert pluralize(noun) == plural


def make_grammar(tmp_path, templates, rules="", **lists):
    (tmp_path / "lexicon").mkdir()
    (tmp_path / "templates.txt").write_text(templates)
    (tmp_path / "rules.txt").write_text(rules)
    for name, body in lists.items():
        (tmp_path / "lexicon" / f"{name}.txt").write_text(body)
    return Grammar.load(tmp_path)


def test_pronouns_follow_the_subject_gender(tmp_path):
    g = make_grammar(tmp_path, "a {ruler} loses {his} {pet}. {He} cries.\n",
                     ruler="queen @f\n", pet="goose\n")
    assert g.generate(random.Random(0)) == "A queen loses her goose. She cries."


def test_bang_rebinds_pronouns_to_a_later_person(tmp_path):
    g = make_grammar(tmp_path, "a {ruler} curses a {ruler!}. It makes {him} cry.\n",
                     ruler="king @m\nqueen @f\n")
    for seed in range(20):
        text = g.generate(random.Random(seed))
        victim = text.split(" curses a ")[1].split(".")[0]
        assert text.endswith("makes him cry." if victim == "king" else "makes her cry.")


def test_saved_values_are_recalled_verbatim(tmp_path):
    g = make_grammar(tmp_path, "out of {pet.s=x}, but runs out of {$x}.\n", pet="goose\nswan\n")
    first, second = g.generate(random.Random(1)).rstrip(".").split(", but runs out of ")
    assert first == f"Out of {second}"


@pytest.mark.parametrize("tweet, refused", [
    ("A little girl gets married to a hotel.", True),
    ("A 17-year-old judge is flirting with a cloud.", True),
    ("An 18-year-old judge is flirting with a cloud.", False),
    ("A little girl tickles a cloud.", False),
    ("A king marries a comet. They have one child: a daughter who is made of snow.", False),
])
def test_romance_and_minors_are_kept_apart(tweet, refused):
    assert load().forbidden(tweet) is refused


def test_forbidden_combinations_are_rolled_again(tmp_path):
    (tmp_path / "never_together.txt").write_text("young = child | teen\nromance = kiss\n  | marr\n")
    g = make_grammar(tmp_path, "a {who} [kisses|marries|sees] a cloud.\n", who="child\nking\n")
    tweets = {g.generate(random.Random(seed)) for seed in range(100)}
    assert tweets == {"A child sees a cloud.", "A king sees a cloud.",
                      "A king kisses a cloud.", "A king marries a cloud."}


def test_nothing_is_returned_when_every_tweet_is_forbidden(tmp_path):
    (tmp_path / "never_together.txt").write_text("young = child\nromance = kiss\n")
    with pytest.raises(GrammarError):
        make_grammar(tmp_path, "a child kisses a cloud.\n").generate(random.Random(0))


def test_real_grammar_is_complete_and_tweets_are_clean():
    grammar = load()
    assert grammar.missing_names() == []
    rng = random.Random(42)
    for _ in range(500):
        tweet = grammar.generate(rng)
        assert len(tweet) <= 140
        assert tweet[0].isupper()
        assert not set("{}[]") & set(tweet), tweet
        assert "  " not in tweet
