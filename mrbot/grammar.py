"""Template grammar: parsing grammar files and expanding templates."""

import random
import re
from dataclasses import dataclass, field
from pathlib import Path

from .cleanup import clean
from .inflect import pluralize

PRONOUNS = {
    "he": {"m": "he", "f": "she", "n": "it"},
    "him": {"m": "him", "f": "her", "n": "it"},
    "his": {"m": "his", "f": "her", "n": "its"},
    "himself": {"m": "himself", "f": "herself", "n": "itself"},
}


@dataclass
class Text:
    value: str


@dataclass
class Slot:
    name: str
    plural: bool = False
    save_as: str | None = None
    rebind: bool = False


@dataclass
class Recall:
    var: str


@dataclass
class Pronoun:
    key: str
    capital: bool


@dataclass
class Number:
    lo: int
    hi: int
    step: int = 1
    commas: bool = False


@dataclass
class Choice:
    options: list


@dataclass
class Entry:
    text: str
    plural: str | None = None
    gender: str | None = None


@dataclass
class Alternative:
    seq: list
    weight: float = 1.0
    source: str = ""
    gender: str | None = None


class GrammarError(Exception):
    pass


def _split_top(s, sep="|"):
    parts, depth, cur = [], 0, []
    for ch in s:
        if ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return parts


def _parse_slot(spec):
    m = re.fullmatch(r"#(,?)(\d+)-(\d+)(?:~(\d+))?", spec)
    if m:
        return Number(int(m[2]), int(m[3]), int(m[4] or 1), bool(m[1]))
    if spec.startswith("$"):
        return Recall(spec[1:])
    if spec.lower() in PRONOUNS:
        return Pronoun(spec.lower(), spec[0].isupper())
    m = re.fullmatch(r"(\w+)(\.s)?(!)?(?:=(\w+))?", spec)
    if not m:
        raise GrammarError(f"bad slot {{{spec}}}")
    return Slot(m[1], bool(m[2]), m[4], bool(m[3]))


def parse(src):
    """Parse template text into a sequence of nodes."""
    pos = 0

    def seq(stops):
        nonlocal pos
        nodes, buf = [], []
        while pos < len(src) and src[pos] not in stops:
            ch = src[pos]
            if ch == "{":
                end = src.index("}", pos)
                if buf:
                    nodes.append(Text("".join(buf)))
                    buf = []
                nodes.append(_parse_slot(src[pos + 1:end]))
                pos = end + 1
            elif ch == "[":
                pos += 1
                options = [seq("|]")]
                while pos < len(src) and src[pos] == "|":
                    pos += 1
                    options.append(seq("|]"))
                if pos >= len(src):
                    raise GrammarError(f"unclosed [ in {src!r}")
                pos += 1
                if buf:
                    nodes.append(Text("".join(buf)))
                    buf = []
                nodes.append(Choice(options))
            else:
                buf.append(ch)
                pos += 1
        if buf:
            nodes.append(Text("".join(buf)))
        return nodes

    nodes = seq("")
    if pos != len(src):
        raise GrammarError(f"unbalanced brackets in {src!r}")
    return nodes


def _parse_alternative(line):
    """Split off the optional trailing "@gender" and "*weight" markers."""
    weight, gender = 1.0, None
    m = re.fullmatch(r"(.*?)\s+\*(\d+(?:\.\d+)?)", line)
    if m:
        line, weight = m[1], float(m[2])
    m = re.fullmatch(r"(.*?)\s+@(m|f|n|mf)", line)
    if m:
        line, gender = m[1], m[2]
    return Alternative(parse(line), weight, line, gender)


def _parse_never_together(text):
    lines = [line.strip() for line in text.splitlines()]
    body = " ".join(line for line in lines if line and not line.startswith("#"))
    groups = re.split(r"(?:^|\s+)\w+ = ", body)[1:]
    return [re.compile("|".join(re.split(r"\s+\|\s+", group)), re.I) for group in groups]


def _head(seq):
    """Index of the node a plural modifier applies to: the last slot or choice."""
    for i in range(len(seq) - 1, -1, -1):
        if isinstance(seq[i], (Slot, Choice)):
            return i
    return None


@dataclass
class _Ctx:
    rng: random.Random
    gender: str | None = None
    vars: dict = field(default_factory=dict)
    depth: int = 0


class Grammar:
    def __init__(self, templates, rules, lexicon, never_together=()):
        self.templates = templates
        self.rules = rules
        self.lexicon = lexicon
        self.never_together = never_together
        clash = set(rules) & set(lexicon)
        if clash:
            raise GrammarError(f"defined as both rule and word list: {sorted(clash)}")

    @classmethod
    def load(cls, root):
        root = Path(root)
        templates = []
        for line in (root / "templates.txt").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                templates.append(_parse_alternative(line))

        rules = {}
        name = None
        for line in (root / "rules.txt").read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            m = re.match(r"(\w+)\s*=(.*)", stripped)
            if m:
                name, body = m[1], m[2]
                if name in rules:
                    raise GrammarError(f"rule {name} defined twice")
                rules[name] = []
            elif stripped.startswith("|") and name:
                body = stripped[1:]
            else:
                raise GrammarError(f"cannot parse rules line: {line!r}")
            rules[name].extend(_parse_alternative(alt.strip()) for alt in _split_top(body))

        lexicon = {}
        for path in sorted((root / "lexicon").glob("*.txt")):
            default_gender, entries = None, []
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("@gender"):
                    default_gender = line.split()[1]
                    continue
                gender = default_gender
                m = re.fullmatch(r"(.*?)\s+@(\w+)", line)
                if m:
                    line, gender = m[1], m[2]
                text, _, plural = (p.strip() for p in line.partition(" / "))
                entries.append(Entry(text, plural or None, gender))
            lexicon[path.stem] = entries

        path = root / "never_together.txt"
        never_together = _parse_never_together(path.read_text(encoding="utf-8")) if path.exists() else ()
        return cls(templates, rules, lexicon, never_together)

    def missing_names(self):
        """Slot names referenced somewhere but defined nowhere."""
        used = set()

        def walk(seq):
            for n in seq:
                if isinstance(n, Slot):
                    used.add(n.name)
                elif isinstance(n, Choice):
                    for o in n.options:
                        walk(o)

        for alt in self.templates:
            walk(alt.seq)
        for alts in self.rules.values():
            for alt in alts:
                walk(alt.seq)
        return sorted(used - set(self.rules) - set(self.lexicon))

    def forbidden(self, text):
        """Whether the text combines everything never_together.txt says must stay apart."""
        return bool(self.never_together) and all(rx.search(text) for rx in self.never_together)

    def generate(self, rng=None, max_len=140, attempts=50):
        rng = rng or random.Random()
        weights = [t.weight for t in self.templates]
        too_long = None
        for _ in range(attempts):
            template = rng.choices(self.templates, weights)[0]
            text = self.expand(template.seq, rng)
            if self.forbidden(text):
                continue
            if len(text) <= max_len:
                return text
            too_long = text
        if too_long is None:
            raise GrammarError(f"every one of {attempts} attempts was forbidden")
        return too_long

    def expand(self, seq, rng):
        return clean(self._seq(seq, _Ctx(rng), plural=False))

    def _seq(self, seq, ctx, plural):
        head = _head(seq) if plural else None
        return "".join(self._node(n, ctx, plural and i == head) for i, n in enumerate(seq))

    def _node(self, node, ctx, plural):
        if isinstance(node, Text):
            return node.value
        if isinstance(node, Choice):
            return self._seq(ctx.rng.choice(node.options), ctx, plural)
        if isinstance(node, Number):
            n = ctx.rng.randrange(node.lo, node.hi + 1, node.step)
            return f"{n:,}" if node.commas else str(n)
        if isinstance(node, Recall):
            return ctx.vars.get(node.var, "")
        if isinstance(node, Pronoun):
            if ctx.gender not in ("m", "f", "n"):
                ctx.gender = ctx.rng.choice("mf")
            word = PRONOUNS[node.key][ctx.gender]
            return word.capitalize() if node.capital else word
        out = self._slot(node, ctx, plural or node.plural)
        if node.save_as:
            ctx.vars[node.save_as] = out
        return out

    def _slot(self, slot, ctx, plural):
        ctx.depth += 1
        if ctx.depth > 40:
            raise GrammarError(f"recursion too deep at {{{slot.name}}}")
        try:
            if slot.name in self.lexicon:
                entry = ctx.rng.choice(self.lexicon[slot.name])
                self._bind(entry.gender, ctx, slot.rebind)
                if plural:
                    return entry.plural or pluralize(entry.text)
                return entry.text
            if slot.name in self.rules:
                alts = self.rules[slot.name]
                alt = ctx.rng.choices(alts, [a.weight for a in alts])[0]
                if slot.rebind:
                    ctx.gender = None
                self._bind(alt.gender, ctx, False)
                return self._seq(alt.seq, ctx, plural)
            raise GrammarError(f"undefined slot {{{slot.name}}}")
        finally:
            ctx.depth -= 1

    @staticmethod
    def _bind(gender, ctx, rebind):
        if not gender or (ctx.gender and not rebind):
            return
        ctx.gender = ctx.rng.choice("mf") if gender == "mf" else gender
