"""Var Expand - generic symbol substitution for prompts (trial).

Definitions are plain text lines, written in the Forge script's UI field
(or loaded from a definitions file):

    SYMBOL = text
    SYMBOL = short form | added detail

The full form is COMPOSED: full = short + added detail, so the short
form is written only once. If the added detail already starts with the
short form (the long way of writing it), it is used as-is.

A symbol can stand for anything: a character (name + look), a prop, an
environment, a style block. There are no positions and no person limit.

References in the prompt:

    {$SYM}        first use expands to the full form, later uses to the
                  short form (when no "|" is given, short == full)
    {$SYM.full}   always the full form
    {$SYM.short}  always the short form

The '$' marker is deliberate: it is unused by other prompt syntaxes,
so a bare {word} group is never claimed by this expander and stays
available to sd-dynamic-prompts.

Rules:
  * Blank lines and lines starting with '#' in the definitions are
    ignored. A later definition of the same symbol overrides an
    earlier one.
  * The short/full split is the first '|' that is not inside {}.
  * Choice definitions: 'SYMBOL = option1 || option2 || ...' (the
    '||' separator counts only outside {} groups). One option is
    picked ONCE per symbol per expansion -- the same draw the
    wildcard rule below makes -- and stays fixed for every reference
    in that generation, so a choice symbol keeps one identity like
    any other symbol. The pick uses the wildcard seed's RNG, so a
    fixed Wildcard seed reproduces it. Each option may itself use
    the 'short | detail' form, {$OTHER} references and __wildcards__.
  * {a|b} choice groups pass through untouched for sd-dynamic-prompts,
    as do __wildcards__.
  * A definition's text may itself contain {$OTHER} references; they
    are expanded iteratively (at most MAX_PASSES rounds). A reference
    cycle raises ValueError.
  * Referencing an undefined symbol raises ValueError listing the
    defined symbols, so typos fail loudly instead of silently.
"""

MAX_PASSES = 10

import random
import re

_REF_RE = re.compile(r"\{\$([^\s{}|.]+)(?:\.(full|short))?\}")
_WC_RE = re.compile(r"__(.+?)__")


def _split_short_full(value):
    """Split 'short | added detail' on the first '|' outside any {} group.

    Returns (short, full) where full is composed as short + detail.
    If the detail already starts with the short form, the detail is
    the full form as written (no doubling)."""
    depth = 0
    for i, ch in enumerate(value):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif ch == "|" and depth == 0:
            short = value[:i].strip()
            detail = value[i + 1:].strip()
            if not detail or detail.startswith(short):
                return short, detail or short
            sep = " " if short.endswith((",", "、")) else ", "
            return short, short + sep + detail
    text = value.strip()
    return text, text


def _split_choices(value):
    """Split 'opt1 || opt2 || ...' on '||' outside any {} group.

    Returns the list of options, or None when there is no top-level
    '||'. A single '|' is the short/full separator, never a choice."""
    parts = []
    depth = 0
    start = 0
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif ch == "|" and depth == 0 and value[i + 1:i + 2] == "|":
            parts.append(value[start:i])
            i += 2
            start = i
            continue
        i += 1
    if not parts:
        return None
    parts.append(value[start:])
    return [p.strip() for p in parts]


def load_definitions(text):
    """Parse definition lines into {symbol: (short, full)}.

    A choice definition ('A = x || y') is stored as
    ('choice', [option, ...]) instead; expand() resolves it."""
    defs = {}
    for lineno, raw in enumerate((text or "").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(
                f"definition line {lineno} has no '=': {raw!r} "
                "(expected: SYMBOL = text)")
        symbol, value = line.split("=", 1)
        symbol = symbol.strip()
        if not symbol or any(c in symbol for c in " \t{}|."):
            raise ValueError(
                f"definition line {lineno}: bad symbol {symbol!r} "
                "(no spaces, braces, '|' or '.' allowed)")
        if not value.strip():
            raise ValueError(
                f"definition line {lineno}: empty text for symbol {symbol!r}")
        options = _split_choices(value)
        if options is not None:
            if len(options) < 2 or any(not o for o in options):
                raise ValueError(
                    f"definition line {lineno}: choice for symbol "
                    f"{symbol!r} needs at least two non-empty options "
                    "separated by '||'")
            defs[symbol] = ("choice", options)
        else:
            defs[symbol] = _split_short_full(value)
    return defs


def expand(text, defs, wc=None):
    """Expand {$SYM} references in `text` using parsed `defs`.

    When `wc` is given ({"loader": fn, "rng": random.Random}), any
    __wildcard__ inside a symbol's text is drawn ONCE PER SYMBOL, the
    first time that symbol is referenced, and the same draw is reused
    for every later reference in this call -- a symbol keeps one
    identity per generation. Different symbols drawing from the same
    wildcard get different lines where possible (sampling without
    replacement per wildcard, like Cast Expand's random()).
    """
    introduced = set()
    undefined = set()
    resolved_forms = {}
    wc_memo = {}
    wc_used = {}
    choice_rng = wc["rng"] if wc else random.Random()

    def resolve_chunk(symbol, chunk):
        if wc is None or "__" not in chunk:
            return chunk

        def repl_wc(match):
            name = match.group(1).strip()
            key = (symbol, name)
            if key in wc_memo:
                return wc_memo[key]
            entries = wc["loader"](name)
            if not entries:
                raise ValueError(
                    f"wildcard {name!r} is missing or has no entries")
            used = wc_used.setdefault(name, set())
            candidates = [e for e in entries if e not in used] or entries
            pick = wc["rng"].choice(candidates)
            wc_memo[key] = pick
            used.add(pick)
            return pick

        out = chunk
        for _ in range(MAX_PASSES):
            new = _WC_RE.sub(repl_wc, out)
            if new == out:
                return out
            out = new
        raise ValueError("wildcards in a definition did not settle "
                         "(a wildcard cycle?)")

    def get_forms(symbol):
        if symbol not in resolved_forms:
            raw = defs[symbol]
            if isinstance(raw[1], list):
                # Choice definition: pick ONE option per symbol per
                # expansion (memoized in resolved_forms), so every
                # reference in this generation sees the same pick.
                raw = _split_short_full(choice_rng.choice(raw[1]))
            short, full = raw
            resolved_forms[symbol] = (resolve_chunk(symbol, short),
                                      resolve_chunk(symbol, full))
        return resolved_forms[symbol]

    def repl(match):
        symbol, form = match.group(1), match.group(2)
        if symbol not in defs:
            undefined.add(symbol)
            return match.group(0)
        short, full = get_forms(symbol)
        if form == "full":
            introduced.add(symbol)
            return full
        if form == "short":
            return short
        if symbol in introduced:
            return short
        introduced.add(symbol)
        return full

    out = text
    for _ in range(MAX_PASSES):
        new = _REF_RE.sub(repl, out)
        if undefined:
            raise ValueError(
                "unknown symbol(s): "
                + ", ".join(sorted(undefined))
                + " (defined: "
                + (", ".join(sorted(defs)) if defs else "none")
                + ")")
        if new == out:
            return out
        out = new
    raise ValueError(
        f"references did not settle after {MAX_PASSES} passes "
        "(a definition cycle such as A = {$B} / B = {$A}?)")


def resolve_wildcards(text, seed=None, loader=None, rng=None):
    """Resolve __name__ wildcards still present in `text` (loose ones
    written directly in the prompt body, not carried by a symbol).

    Each remaining occurrence is drawn separately here; wildcards that
    came from definitions should already have been resolved per symbol
    by expand(..., wc=...). Pass `rng` to continue a shared draw
    sequence, or `seed` to start a fresh random.Random(seed).
    loader(name) must return the wildcard's candidate lines; a missing
    or empty wildcard raises ValueError. Drawn lines may themselves
    contain __other__ references; those are resolved iteratively.
    """
    if rng is None:
        rng = random.Random(seed)

    def repl(match):
        name = match.group(1).strip()
        entries = loader(name)
        if not entries:
            raise ValueError(
                f"wildcard {name!r} is missing or has no entries")
        return rng.choice(entries)

    out = text
    for _ in range(MAX_PASSES):
        new = _WC_RE.sub(repl, out)
        if new == out:
            return out
        out = new
    raise ValueError(
        f"wildcards did not settle after {MAX_PASSES} passes "
        "(a wildcard cycle?)")
