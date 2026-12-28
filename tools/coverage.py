"""Match the grammar's templates against the real tweets.

Reports how many real tweets some template can produce, and can dump the
words each slot captured (useful for growing the word lists).

    python tools/coverage.py                 # coverage summary (slots match anything)
    python tools/coverage.py --strict        # a tweet counts only if the grammar can produce it exactly
    python tools/coverage.py --unmatched     # list tweets no template covers
    python tools/coverage.py --fillers DIR   # write captured slot fillers to DIR/<slot>.txt
    python tools/coverage.py --strict --corpus corpus/heldout.txt
                                             # score tweets the grammar was not built from
    python tools/coverage.py --strict --write-weights
                                             # weight each template by 1 + the real tweets it produces
"""

import argparse
import collections
import functools
import multiprocessing
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mrbot import load  # noqa: E402
from mrbot.grammar import Choice, Number, Pronoun, Recall, Slot, Text, _head  # noqa: E402
from mrbot.inflect import pluralize  # noqa: E402

LEARNED = [ROOT / "corpus" / "tweets.txt", ROOT / "corpus" / "archive.txt"]
PRONOUN_RE = r"(?:he|she|it|him|her|his|its|himself|herself|itself)"


def _literal(text):
    return re.sub(r"\b[Aa]\\ ", r"an?\\ ", re.escape(text))


class StrictPatterns:
    """Regex for everything a slot can expand to, so slots match only real grammar output."""

    def __init__(self, grammar):
        self.grammar = grammar
        self.cache = {}

    def slot(self, name, plural):
        key = (name, plural)
        if key not in self.cache:
            self.cache[key] = "(?!)"  # guards against recursive rules
            g = self.grammar
            if name in g.lexicon:
                words = {(e.plural or pluralize(e.text)) if plural else e.text for e in g.lexicon[name]}
                alts = [_literal(w) for w in sorted(words, key=len, reverse=True)]
            else:
                alts = [self.seq(a.seq, plural) for a in g.rules[name]]
            self.cache[key] = "(?:" + "|".join(alts) + ")"
        return self.cache[key]

    def seq(self, seq, plural):
        head = _head(seq) if plural else None
        return "".join(self.node(n, plural and i == head) for i, n in enumerate(seq))

    def node(self, node, plural):
        if isinstance(node, Text):
            return _literal(node.value)
        if isinstance(node, Choice):
            return "(?:" + "|".join(self.seq(o, plural) for o in node.options) + ")"
        if isinstance(node, Number):
            return r"[\d,]+"
        if isinstance(node, Pronoun):
            return PRONOUN_RE
        if isinstance(node, Recall):
            return r".+?"
        return self.slot(node.name, plural or node.plural)


def to_regex(seq, groups, strict=None):
    out = []
    for node in seq:
        if isinstance(node, Text):
            out.append(_literal(node.value))
        elif isinstance(node, Choice):
            out.append("(?:" + "|".join(to_regex(o, groups, strict) for o in node.options) + ")")
        elif isinstance(node, Number):
            out.append(r"[\d,]+")
        elif isinstance(node, Pronoun):
            out.append(PRONOUN_RE)
        elif isinstance(node, Recall):
            out.append(r".+?")
        elif isinstance(node, Slot):
            name = f"g{len(groups)}"
            groups.append((name, node.name + (".s" if node.plural else "")))
            inner = strict.slot(node.name, node.plural) if strict else ".+?"
            out.append(f"(?P<{name}>{inner})")
    return "".join(out)


def compile_template(template, strict=None):
    groups = []
    pattern = to_regex(template.seq, groups, strict)
    return re.compile(pattern + r"\.?$", re.I), groups


@functools.cache
def _grammar():
    grammar = load()
    return grammar, [compile_template(t) for t in grammar.templates], StrictPatterns(grammar)


@functools.cache
def _strict(index):
    grammar, _, patterns = _grammar()
    return compile_template(grammar.templates[index], patterns)


def match(tweet, strict):
    """Return (template source, captured slots) for the first template that fits, or None."""
    grammar, loose, _ = _grammar()
    if strict and grammar.forbidden(tweet):
        return None
    for i, (rx, groups) in enumerate(loose):
        m = rx.match(tweet)
        # Exact patterns are huge, so only build and try those whose shape already fits.
        if m and strict:
            rx, groups = _strict(i)
            m = rx.match(tweet)
        if m:
            return grammar.templates[i].source, [(slot, m[g]) for g, slot in groups if m[g] is not None]
    return None


def write_weights(used):
    path = ROOT / "grammar" / "templates.txt"
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            line = re.sub(r"\s+\*\d+(\.\d+)?$", "", line)
            line = re.sub(r"\s+@(m|f|n|mf)$", "", line)
            n = used.get(line.strip(), 0)
            if n:
                line = f"{line} *{n + 1}"
        out.append(line)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, nargs="+", default=LEARNED)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--unmatched", action="store_true")
    ap.add_argument("--fillers", type=Path)
    ap.add_argument("--write-weights", action="store_true")
    args = ap.parse_args()

    tweets = [t for path in args.corpus for t in path.read_text(encoding="utf-8").splitlines()]
    with multiprocessing.Pool() as pool:
        matches = pool.map(functools.partial(match, strict=args.strict), tweets, chunksize=25)
    fillers = collections.defaultdict(collections.Counter)
    used = collections.Counter()
    unmatched = []
    for tweet, found in zip(tweets, matches):
        if found is None:
            unmatched.append(tweet)
            continue
        used[found[0]] += 1
        for slot, text in found[1]:
            fillers[slot][text] += 1

    covered = len(tweets) - len(unmatched)
    print(f"{covered}/{len(tweets)} real tweets ({covered / len(tweets):.0%}) match a template")
    print(f"{len(used)}/{len(_grammar()[0].templates)} templates match at least one real tweet")
    if args.unmatched:
        print("\n".join(unmatched))
    if args.write_weights:
        write_weights(used)
    if args.fillers:
        args.fillers.mkdir(parents=True, exist_ok=True)
        for slot, counts in fillers.items():
            lines = (f"{n}\t{w}" for w, n in counts.most_common())
            (args.fillers / f"{slot}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
