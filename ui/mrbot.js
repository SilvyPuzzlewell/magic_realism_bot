// Browser port of the mrbot package (grammar.py, inflect.py, cleanup.py).
// It reads the same grammar/ files, so templates and word lists stay in one place.

const PRONOUNS = {
  he: { m: "he", f: "she", n: "it" },
  him: { m: "him", f: "her", n: "it" },
  his: { m: "his", f: "her", n: "its" },
  himself: { m: "himself", f: "herself", n: "itself" },
};

// ---- parsing ---------------------------------------------------------------

function splitTop(s) {
  const parts = [];
  let depth = 0, cur = "";
  for (const ch of s) {
    if ("[{".includes(ch)) depth++;
    else if ("]}".includes(ch)) depth--;
    if (ch === "|" && depth === 0) { parts.push(cur); cur = ""; } else cur += ch;
  }
  parts.push(cur);
  return parts;
}

function parseSlot(spec) {
  let m = spec.match(/^#(,?)(\d+)-(\d+)(?:~(\d+))?$/);
  if (m) return { t: "num", lo: +m[2], hi: +m[3], step: +(m[4] || 1), commas: !!m[1] };
  if (spec.startsWith("$")) return { t: "recall", v: spec.slice(1) };
  if (PRONOUNS[spec.toLowerCase()]) return { t: "pro", key: spec.toLowerCase(), cap: spec[0] !== spec[0].toLowerCase() };
  m = spec.match(/^(\w+)(\.s)?(!)?(?:=(\w+))?$/);
  if (!m) throw new Error(`bad slot {${spec}}`);
  return { t: "slot", name: m[1], plural: !!m[2], rebind: !!m[3], save: m[4] };
}

export function parse(src) {
  let pos = 0;
  const seq = (stops) => {
    const nodes = [];
    let buf = "";
    const flush = () => { if (buf) { nodes.push({ t: "text", v: buf }); buf = ""; } };
    while (pos < src.length && !stops.includes(src[pos])) {
      const ch = src[pos];
      if (ch === "{") {
        const end = src.indexOf("}", pos);
        flush();
        nodes.push(parseSlot(src.slice(pos + 1, end)));
        pos = end + 1;
      } else if (ch === "[") {
        pos++;
        const options = [seq("|]")];
        while (src[pos] === "|") { pos++; options.push(seq("|]")); }
        if (pos >= src.length) throw new Error(`unclosed [ in ${src}`);
        pos++;
        flush();
        nodes.push({ t: "choice", options });
      } else { buf += ch; pos++; }
    }
    flush();
    return nodes;
  };
  const nodes = seq("");
  if (pos !== src.length) throw new Error(`unbalanced brackets in ${src}`);
  return nodes;
}

function parseAlternative(line) {
  let weight = 1, gender = null, m;
  if ((m = line.match(/^(.*?)\s+\*(\d+(?:\.\d+)?)$/))) { line = m[1]; weight = +m[2]; }
  if ((m = line.match(/^(.*?)\s+@(m|f|n|mf)$/))) { line = m[1]; gender = m[2]; }
  return { seq: parse(line), weight, gender, source: line };
}

const lines = (text) => text.split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));

function parseRules(text) {
  const rules = {};
  let name = null;
  for (const line of lines(text)) {
    let body;
    const m = line.match(/^(\w+)\s*=(.*)$/);
    if (m) { name = m[1]; body = m[2]; rules[name] = []; }
    else if (line.startsWith("|") && name) body = line.slice(1);
    else throw new Error(`cannot parse rules line: ${line}`);
    for (const alt of splitTop(body)) rules[name].push(parseAlternative(alt.trim()));
  }
  return rules;
}

function parseLexicon(text) {
  let fallback = null;
  const entries = [];
  for (let line of lines(text)) {
    if (line.startsWith("@gender")) { fallback = line.split(/\s+/)[1]; continue; }
    let gender = fallback, m;
    if ((m = line.match(/^(.*?)\s+@(\w+)$/))) { line = m[1]; gender = m[2]; }
    const [word, plural] = line.split(" / ").map((s) => s.trim());
    entries.push({ text: word, plural: plural || null, gender });
  }
  return entries;
}

function parseNeverTogether(text) {
  const groups = lines(text).join(" ").split(/(?:^|\s+)\w+ = /).slice(1);
  return groups.map((group) => new RegExp(group.split(/\s+\|\s+/).join("|"), "i"));
}

function slotNames(seq, out = new Set()) {
  for (const n of seq) {
    if (n.t === "slot") out.add(n.name);
    else if (n.t === "choice") n.options.forEach((o) => slotNames(o, out));
  }
  return out;
}

// ---- plurals -----------------------------------------------------------------

const IRREGULAR = {
  man: "men", woman: "women", child: "children", person: "people", foot: "feet", tooth: "teeth",
  goose: "geese", mouse: "mice", ox: "oxen", louse: "lice", die: "dice", elf: "elves", wolf: "wolves", werewolf: "werewolves",
  leaf: "leaves", knife: "knives", life: "lives", wife: "wives", loaf: "loaves", thief: "thieves",
  shelf: "shelves", calf: "calves", half: "halves", self: "selves", scarf: "scarves", dwarf: "dwarves",
  hoof: "hooves", fish: "fish", tunafish: "tunafish", sheep: "sheep", deer: "deer", moose: "moose",
  salmon: "salmon", bison: "bison", series: "series", species: "species",
  aircraft: "aircraft", cactus: "cacti", fungus: "fungi", octopus: "octopuses", platypus: "platypuses",
  hippopotamus: "hippopotamuses", rhinoceros: "rhinoceroses", thesis: "theses", crisis: "crises",
  phenomenon: "phenomena", criterion: "criteria", axis: "axes", volcano: "volcanoes", potato: "potatoes",
  tomato: "tomatoes", torpedo: "torpedoes", echo: "echoes", hero: "heroes", mosquito: "mosquitoes",
  domino: "dominoes", flamingo: "flamingoes", mango: "mangoes", banjo: "banjoes", tornado: "tornadoes",
  zero: "zeroes", veto: "vetoes", supernova: "supernovae", succubus: "succubuses", burrito: "burritoes", "sous chef": "sous chefs",
  chef: "chefs", chief: "chiefs", roof: "roofs", belief: "beliefs", proof: "proofs", cliff: "cliffs",
  giraffe: "giraffes", safe: "safes", "café": "cafés", "dwarf star": "dwarf stars", fez: "fezzes",
  quiz: "quizzes", mantis: "mantises", "praying mantis": "praying mantises", beau: "beaux",
  plateau: "plateaus", "gâteau": "gâteaux", corps: "corps", pyjamas: "pyjamas", trousers: "trousers",
  stomach: "stomachs", eunuch: "eunuchs", monarch: "monarchs", patriarch: "patriarchs", dingo: "dingoes",
};
const MAN_EXCEPTIONS = new Set(["shaman", "human", "talisman", "german", "caiman", "ottoman", "walkman", "cayman", "roman"]);
const POSTMODIFIER = / (of|in|from|with|for|made|that|who|which|on|at|to) /;

function pluralWord(w) {
  const lower = w.toLowerCase();
  if (IRREGULAR[lower]) {
    const p = IRREGULAR[lower];
    return w[0] !== w[0].toLowerCase() ? w[0] + p.slice(1) : p;
  }
  if (lower.endsWith("man") && !MAN_EXCEPTIONS.has(lower)) return w.slice(0, -3) + "men";
  if (/(s|x|z|ch|sh)$/.test(lower)) return w + "es";
  if (/[^aeiou]y$/.test(lower) && w[0] === w[0].toLowerCase()) return w.slice(0, -1) + "ies";
  return w + "s";
}

export function pluralize(text) {
  if (IRREGULAR[text.toLowerCase()]) return pluralWord(text);
  const m = POSTMODIFIER.exec(text);
  const head = m ? text.slice(0, m.index) : text;
  const rest = m ? text.slice(m.index) : "";
  if (IRREGULAR[head.toLowerCase()]) return IRREGULAR[head.toLowerCase()] + rest;
  const words = head.split(" ");
  words[words.length - 1] = pluralWord(words[words.length - 1]);
  return words.join(" ") + rest;
}

// ---- clean-up: a/an, capitalisation, spacing -------------------------------

const A_WORDS = /^(uni|use|usu|uto|ura|uri|ure|uku|ufo|eu|ewe|one\b|once\b|u\b|ubiq|utop|uteru|utili)/i;
const AN_WORDS = /^(hour|honest|honou?r|heir)/i;
const VOWEL_LETTERS = "AEFHILMNORSX";

function wantsAn(word) {
  const bare = word.replace(/^["'“‘(]+|["'“‘(]+$/g, "");
  if (!bare) return false;
  const digits = bare.replaceAll(",", "");
  if (/^\d/.test(digits)) {
    const num = digits.match(/^\d+/)[0];
    return num.startsWith("8") || (["11", "18"].includes(num.slice(0, 2)) && num.length % 3 === 2);
  }
  if (/^[A-Z]{2,}s?$/.test(bare.replace(/[.,;:!?]+$/, ""))) return VOWEL_LETTERS.includes(bare[0]);
  if (AN_WORDS.test(bare)) return true;
  if ("aeiou".includes(bare[0].toLowerCase())) return !A_WORDS.test(bare);
  return false;
}

export function clean(text) {
  text = text.replace(/\s+/g, " ").trim().replace(/ ([,.;:!?])/g, "$1");
  text = text.replace(/\b([Aa]n?) (\S+)/g, (_, art, next) => {
    const an = wantsAn(next);
    return `${art[0] === "A" ? (an ? "An" : "A") : (an ? "an" : "a")} ${next}`;
  });
  text = text.replace(/^(\W*)(\w)/, (_, p, c) => p + c.toUpperCase());
  return text.replace(/([.!?:]\s+["'“‘]?)([a-z])/g, (_, p, c) => p + c.toUpperCase());
}

// ---- expansion ---------------------------------------------------------------

export function seededRandom(seed) {
  let h = 1779033703 ^ seed.length;
  for (const ch of seed) h = Math.imul(h ^ ch.charCodeAt(0), 3432918353), h = (h << 13) | (h >>> 19);
  let a = h >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const pick = (rng, items) => items[Math.floor(rng() * items.length)];

function pickWeighted(rng, alts) {
  const total = alts.reduce((s, a) => s + a.weight, 0);
  let r = rng() * total;
  for (const a of alts) if ((r -= a.weight) < 0) return a;
  return alts[alts.length - 1];
}

function head(seq) {
  for (let i = seq.length - 1; i >= 0; i--) if (seq[i].t === "slot" || seq[i].t === "choice") return i;
  return -1;
}

export class Grammar {
  constructor(templates, rules, lexicon, neverTogether = []) {
    Object.assign(this, { templates, rules, lexicon, neverTogether });
  }

  forbidden(text) {
    return this.neverTogether.length > 0 && this.neverTogether.every((rx) => rx.test(text));
  }

  generate(rng = Math.random, maxLen = 140, attempts = 50) {
    let tooLong = null;
    for (let i = 0; i < attempts; i++) {
      const ctx = { rng, gender: null, vars: {}, depth: 0 };
      const text = clean(this.seq(pickWeighted(rng, this.templates).seq, ctx, false));
      if (this.forbidden(text)) continue;
      if (text.length <= maxLen) return text;
      tooLong = text;
    }
    if (tooLong === null) throw new Error(`every one of ${attempts} attempts was forbidden`);
    return tooLong;
  }

  seq(seq, ctx, plural) {
    const h = plural ? head(seq) : -1;
    return seq.map((n, i) => this.node(n, ctx, i === h)).join("");
  }

  node(n, ctx, plural) {
    switch (n.t) {
      case "text": return n.v;
      case "choice": return this.seq(pick(ctx.rng, n.options), ctx, plural);
      case "num": {
        const k = Math.floor(ctx.rng() * (Math.floor((n.hi - n.lo) / n.step) + 1));
        const v = n.lo + k * n.step;
        return n.commas ? v.toLocaleString("en-US") : String(v);
      }
      case "recall": return ctx.vars[n.v] ?? "";
      case "pro": {
        if (!["m", "f", "n"].includes(ctx.gender)) ctx.gender = pick(ctx.rng, ["m", "f"]);
        const w = PRONOUNS[n.key][ctx.gender];
        return n.cap ? w[0].toUpperCase() + w.slice(1) : w;
      }
    }
    const out = this.slot(n, ctx, plural || n.plural);
    if (n.save) ctx.vars[n.save] = out;
    return out;
  }

  slot(n, ctx, plural) {
    if (++ctx.depth > 40) throw new Error(`recursion too deep at {${n.name}}`);
    try {
      if (this.lexicon[n.name]) {
        const e = pick(ctx.rng, this.lexicon[n.name]);
        bind(e.gender, ctx, n.rebind);
        return plural ? e.plural || pluralize(e.text) : e.text;
      }
      if (this.rules[n.name]) {
        const alt = pickWeighted(ctx.rng, this.rules[n.name]);
        if (n.rebind) ctx.gender = null;
        bind(alt.gender, ctx, false);
        return this.seq(alt.seq, ctx, plural);
      }
      throw new Error(`undefined slot {${n.name}}`);
    } finally {
      ctx.depth--;
    }
  }
}

function bind(gender, ctx, rebind) {
  if (!gender || (ctx.gender && !rebind)) return;
  ctx.gender = gender === "mf" ? pick(ctx.rng, ["m", "f"]) : gender;
}

// Loads grammar files through `read(path)`, which returns a file's text.
// Word lists are found from the slot names that aren't rules, so no manifest is needed.
export async function load(read, onProgress = () => {}) {
  const [templatesText, rulesText, neverTogetherText] = await Promise.all(
    ["templates.txt", "rules.txt", "never_together.txt"].map((path) => read(path)));
  const templates = lines(templatesText).map(parseAlternative);
  const rules = parseRules(rulesText);
  const names = new Set();
  for (const alt of [...templates, ...Object.values(rules).flat()]) slotNames(alt.seq, names);
  const lists = [...names].filter((n) => !rules[n]);
  let done = 0;
  const lexicon = Object.fromEntries(await Promise.all(lists.map(async (name) => {
    const entries = parseLexicon(await read(`lexicon/${name}.txt`));
    onProgress(++done, lists.length);
    return [name, entries];
  })));
  return new Grammar(templates, rules, lexicon, parseNeverTogether(neverTogetherText));
}
