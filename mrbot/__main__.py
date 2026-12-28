"""Print generated tweets: python -m mrbot [-n COUNT] [--seed N] [--max-len N]."""

import argparse
import random

from . import load


def main():
    ap = argparse.ArgumentParser(prog="mrbot", description="Generate @MagicRealismBot-style tweets.")
    ap.add_argument("-n", "--count", type=int, default=1)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--max-len", type=int, default=140, help="140 matches the original bot's era")
    args = ap.parse_args()

    grammar = load()
    rng = random.Random(args.seed)
    for _ in range(args.count):
        print(grammar.generate(rng, max_len=args.max_len))


if __name__ == "__main__":
    main()
