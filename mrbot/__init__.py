"""A reconstruction of @MagicRealismBot's template generator."""

from pathlib import Path

from .grammar import Grammar

GRAMMAR_DIR = Path(__file__).resolve().parent.parent / "grammar"


def load(root=GRAMMAR_DIR):
    return Grammar.load(root)
