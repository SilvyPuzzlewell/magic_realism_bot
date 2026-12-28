"""English plurals for word-list entries."""

import re

IRREGULAR = {
    "man": "men", "woman": "women", "child": "children", "person": "people",
    "foot": "feet", "tooth": "teeth", "goose": "geese", "mouse": "mice",
    "ox": "oxen", "louse": "lice", "die": "dice", "elf": "elves",
    "wolf": "wolves", "werewolf": "werewolves", "leaf": "leaves", "knife": "knives", "life": "lives",
    "wife": "wives", "loaf": "loaves", "thief": "thieves", "shelf": "shelves",
    "calf": "calves", "half": "halves", "self": "selves", "scarf": "scarves",
    "dwarf": "dwarves", "hoof": "hooves",
    "fish": "fish", "tunafish": "tunafish", "sheep": "sheep", "deer": "deer",
    "moose": "moose", "salmon": "salmon", "bison": "bison",
    "series": "series", "species": "species", "aircraft": "aircraft",
    "cactus": "cacti", "fungus": "fungi", "octopus": "octopuses",
    "platypus": "platypuses", "hippopotamus": "hippopotamuses",
    "rhinoceros": "rhinoceroses", "thesis": "theses", "crisis": "crises",
    "phenomenon": "phenomena", "criterion": "criteria", "axis": "axes",
    "volcano": "volcanoes", "potato": "potatoes", "tomato": "tomatoes",
    "torpedo": "torpedoes", "echo": "echoes", "hero": "heroes",
    "mosquito": "mosquitoes", "domino": "dominoes", "flamingo": "flamingoes",
    "mango": "mangoes", "banjo": "banjoes", "tornado": "tornadoes",
    "zero": "zeroes", "veto": "vetoes", "supernova": "supernovae",
    "succubus": "succubuses", "burrito": "burritoes", "sous chef": "sous chefs", "chef": "chefs",
    "chief": "chiefs", "roof": "roofs", "belief": "beliefs", "proof": "proofs",
    "cliff": "cliffs", "giraffe": "giraffes", "safe": "safes",
    "café": "cafés", "dwarf star": "dwarf stars", "fez": "fezzes",
    "quiz": "quizzes", "mantis": "mantises", "praying mantis": "praying mantises",
    "beau": "beaux", "plateau": "plateaus", "gâteau": "gâteaux",
    "corps": "corps", "pyjamas": "pyjamas", "trousers": "trousers",
    "stomach": "stomachs", "eunuch": "eunuchs", "monarch": "monarchs", "patriarch": "patriarchs",
    "dingo": "dingoes",
}

_MAN_EXCEPTIONS = {"shaman", "human", "talisman", "german", "caiman", "ottoman", "walkman", "cayman", "roman"}

# Plurals go on the head noun, which comes before these.
_POSTMODIFIER = re.compile(r" (of|in|from|with|for|made|that|who|which|on|at|to) ")


def _word(w):
    lower = w.lower()
    if lower in IRREGULAR:
        p = IRREGULAR[lower]
        return w[0] + p[1:] if w[0].isupper() else p
    if lower.endswith("man") and lower not in _MAN_EXCEPTIONS:
        return w[:-3] + "men"
    if re.search(r"(s|x|z|ch|sh)$", lower):
        return w + "es"
    if re.search(r"[^aeiou]y$", lower) and not w[0].isupper():
        return w[:-1] + "ies"
    return w + "s"


def pluralize(text):
    """Pluralize a noun phrase by inflecting its head noun."""
    if text.lower() in IRREGULAR:
        return _word(text)
    m = _POSTMODIFIER.search(text)
    head, rest = (text[: m.start()], text[m.start():]) if m else (text, "")
    words = head.split(" ")
    if head.lower() in IRREGULAR:
        return IRREGULAR[head.lower()] + rest
    words[-1] = _word(words[-1])
    return " ".join(words) + rest
