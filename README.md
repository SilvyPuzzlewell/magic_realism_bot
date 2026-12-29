# Magic Realism Bot: a reconstruction

A rebuild of the generator behind [@MagicRealismBot](https://twitter.com/MagicRealismBot), the
Twitter bot by Chris Rodley and Ali Rodley ([@yeldora_](https://twitter.com/yeldora_)) that
tweeted a magic-realist micro-story every few hours from 2015 on.

```
$ python3 -m mrbot -n 6 --seed 2015
An arrogant Brazilian soldier writes a sonnet that is made out of Hegel.
A 100-year-old architect whispers to metaphors.
A software developer appears in a garbage dump in Alaska. She starts to cry.
A rainbow crawls out of a dancer's mouth. It has escaped from a maze in Las Vegas.
A 94-year-old alchemist turns into every PhD thesis in Arkansas.
A silent movie producer switches bodies with a traffic jam.
```

## Is the original source code available?

No. I searched GitHub, Botwiki and interviews with the creators, and found no published code
or word lists. What the creators have said about how it works:

- Chris Rodley wrote "the syntax, phrases and vocab lists, but not the code"; Ali Rodley wrote the code.
- It is "a template-based technique akin to Apples to Apples or Cards Against Humanity": abstract
  sentence templates with the key words missing, filled from "very carefully tagged vocabulary
  lists", with "wild cards and other features" for variety.
- A separate clean-up step fixed grammar, plurals and "a" vs "an".

Related projects that turned up, none of them the original:

- [jeffposnick/magic-realism-dream-bot](https://github.com/jeffposnick/magic-realism-dream-bot)
  reads the bot's tweets and illustrates them with Stable Diffusion. It does not generate them.
- [diegopastor/MRBS3](https://github.com/diegopastor/MRBS3) is an independent Spanish homage
  (@botrealmagico) built on the same design: template "bases" plus tagged SQL word tables.
- [huggingtweets/magicrealismbot](https://huggingface.co/huggingtweets/magicrealismbot) is a
  GPT-2 model fine-tuned on the bot's tweets. Its training data is where the corpus here comes from.

## How this was reconstructed

1. **Corpus.** 7,793 different real tweets, about a third of the 22,000 or so the bot posted:
   - `corpus/tweets.txt`: 3,249 from the public W&B training-data artifact behind the
     HuggingTweets model. They run from about August 2020 to early 2022, because Twitter's API
     only returned an account's latest 3,200 or so.
   - `corpus/archive.txt` and `corpus/heldout.txt`: 4,544 more from Wayback Machine captures,
     dated September 2015 to April 2023. A fixed 20% (850) is held out: it was not used to
     build the grammar, only to score it.
   - `corpus/wayback.jsonl`: everything collected from the Wayback Machine, with tweet ids.
2. **Templates.** The tweets were grouped by sentence frame and turned into
   `grammar/templates.txt` (550 templates). Recurring variations are folded into one
   template with inline choices.
3. **Vocabulary.** The templates were compiled into regexes and matched against the corpus to
   harvest the real slot fillers. These were sorted into the tagged word lists in
   `grammar/lexicon/` (69 lists, about 2,400 entries).
4. **Weights.** Each template is weighted by `1 + the number of real tweets it reproduces`,
   so the mix of story shapes follows the original.

`python3 tools/coverage.py --strict` checks fidelity. It counts a real tweet only if the grammar
can produce it word for word.

| Tweets | First version | Now |
| --- | --- | --- |
| Held out, not used to build the grammar (850) | 58% | **80%** |
| Learned from: `tweets.txt` (3,249) | 86% | 93% |
| Learned from: `archive.txt` (3,694) | 61% | 93% |

The held-out score is the one to trust. The others are high partly because the vocabulary was
mined from those same tweets. (The first version was built from `tweets.txt` alone, so
`archive.txt` was new to it.)

Several of the tweets it can't reproduce are bugs in the original bot ("A diamond necklace made
of appears in Barcelona", "…sees every the dawn of time…"). Those are the failures you'd expect
from tagged-list slot filling, which supports this design.

## Usage

Needs Python 3.10+ and no dependencies.

```
python3 -m mrbot                 # one tweet
python3 -m mrbot -n 20 --seed 1  # twenty, reproducibly
python3 -m mrbot --max-len 280   # allow longer tweets (the original kept to 140)
python3 tools/coverage.py --strict --unmatched   # real tweets the grammar can't yet produce
python3 tools/coverage.py --strict --corpus corpus/heldout.txt   # the held-out score
python3 tools/scrape_wayback.py  # collect more archived tweets (slow, resumable)
```

From Python:

```python
import mrbot
print(mrbot.load().generate())
```

Tests: `python3 -m pytest tests`.

**Posting to Bluesky.** `tools/post_bluesky.py` prints a tweet; with `--post` it publishes it. Use an
app password (Bluesky settings, "App passwords"), never the account's own.

```
export BLUESKY_HANDLE=yourbot.bsky.social BLUESKY_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx
python3 tools/post_bluesky.py              # dry run, sends nothing
python3 tools/post_bluesky.py --label-bot  # once: mark the account as automated
python3 tools/post_bluesky.py --post
```

Bluesky requires fan accounts to say so in both the display name and the bio.

`.github/workflows/post.yml` posts about every four hours once the repository is on GitHub with a
`BLUESKY_APP_PASSWORD` secret. GitHub delays or drops many scheduled runs, so it tries every hour and
skips if the last post is too recent. The "Run workflow" button on the Actions tab posts one straight away.

**Browser UI.** `ui/` holds a small page and `ui/mrbot.js`, a JavaScript port of the engine that
reads the same `grammar/` files. Run it locally with `python3 tools/serve.py`, which serves
<http://127.0.0.1:8000/ui/> and opens your browser (`--port N`, `--no-browser`).

## Grammar format

**`grammar/templates.txt`**: one template per line. An optional `*N` at the end weights the line.

| Syntax | Meaning |
| --- | --- |
| `{animal}` | a random entry from a word list or rule |
| `{animal.s}` | the same, pluralised (rules pluralise their last slot) |
| `[in\|on top of]` | inline choice; may nest and contain slots |
| `{he} {him} {his} {himself}` | pronouns, capitalised as `{He}` etc., following the subject's gender |
| `{occupation!}` | make this slot set the pronoun gender, even after the subject has |
| `{thing=x}` … `{$x}` | save a value and repeat it later |
| `{#2-99}`, `{#,1000-9000~100}` | random numbers; `,` adds thousands separators, `~` sets the step |

Write "a" everywhere. The clean-up pass turns it into "an" where needed and capitalises
sentence starts.

**`grammar/rules.txt`**: `name = alt | alt | …`, with continuation lines starting with `|`.
Alternatives take `*N` weights and an `@m`/`@f` tag that sets the pronoun gender.

**`grammar/lexicon/NAME.txt`**: one entry per line, used as `{NAME}`. Write `entry / plural`
for an irregular plural and `entry @m|@f|@n|@mf` for gender. An `@gender mf` line at the top
sets a default (`mf` picks randomly). Only people-like lists carry gender. The first gendered
slot in a tweet, normally the subject, decides the pronouns.

**`grammar/never_together.txt`**: groups of regular expressions. A tweet matching every group is
thrown away and rolled again. It keeps children out of sexual and romantic tweets, which the original
bot didn't always do. The coverage score counts such tweets as not reproducible.

## Credits

The concept, templates and every tweet in `corpus/` are the work of Chris Rodley and Ali Rodley.
This is an unofficial fan reconstruction.
