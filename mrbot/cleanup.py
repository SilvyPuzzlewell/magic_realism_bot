"""Post-processing: a/an, capitalisation and spacing."""

import re

# Vowel-initial words that sound consonant-initial, and the reverse.
_A_WORDS = re.compile(
    r"(uni|use|usu|uto|ura|uri|ure|uku|ufo|eu|ewe|one\b|once\b|u\b|ubiq|utop|uteru|utili)",
    re.I,
)
_AN_WORDS = re.compile(r"(hour|honest|honou?r|heir)", re.I)
# Letters whose names start with a vowel sound, for initialisms like HR or SQL.
_VOWEL_LETTERS = set("AEFHILMNORSX")


def _wants_an(word):
    bare = word.strip("\"'“‘(")
    if not bare:
        return False
    digits = bare.replace(",", "")
    if digits[:1].isdigit():
        num = re.match(r"\d+", digits)[0]
        return num.startswith("8") or (num[:2] in ("11", "18") and len(num) % 3 == 2)
    if re.fullmatch(r"[A-Z]{2,}s?", bare.rstrip(".,;:!?")):
        return bare[0] in _VOWEL_LETTERS
    if _AN_WORDS.match(bare):
        return True
    if bare[0].lower() in "aeiou":
        return not _A_WORDS.match(bare)
    return False


def fix_articles(text):
    def repl(m):
        art, nxt = m[1], m[2]
        an = _wants_an(nxt)
        if art[0] == "A":
            new = "An" if an else "A"
        else:
            new = "an" if an else "a"
        return f"{new} {nxt}"

    return re.sub(r"\b([Aa]n?) (\S+)", repl, text)


def capitalise(text):
    def up(m):
        return m[1] + m[2].upper()

    text = re.sub(r"^(\W*)(\w)", up, text)
    return re.sub(r"([.!?:]\s+[\"'“‘]?)([a-z])", up, text)


def clean(text):
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r" ([,.;:!?])", r"\1", text)
    text = fix_articles(text)
    return capitalise(text)
