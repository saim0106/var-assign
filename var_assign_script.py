"""Var Assign - Forge Neo script (generic symbol substitution, trial).

Selectable script (Script dropdown -> "Var Assign"). Definitions are
written directly in the script's UI field (or loaded from a text file),
one per line:

    A = Arona | light blue hair, heterochromia, sailor uniform
    SWORD = a glowing blue greatsword
    ROOM = a classroom at sunset
    HERO = __cast/alpha__ || __cast/beta__

(full form is composed: short + added detail)

A '||' choice definition picks ONE of its options per symbol per
generation (drawn with the Wildcard seed, so a fixed seed reproduces
the pick); every reference in that generation then expands to the
same option, with the usual first-full / later-short rule applied
to the picked option.

A symbol can stand for anything: a character, a prop, an environment.
References in the positive prompt:

    {$A}         first use = full form, later uses = short form
    {$A.full}    always the full form
    {$A.short}   always the short form

Expansion runs in run() before process_images(), so sd-dynamic-prompts
sees the expanded text: {a|b} choices pass through untouched and are
resolved afterwards, exactly like Cast Expand. Wildcards that appear
inside DEFINITIONS are always drawn by this script, once per symbol
per Generate, so a symbol keeps one identity within a generation
(A = A). The Wildcard seed field chooses the draw mode: -1 (default)
draws fresh on every Generate, independent of the image seed; a fixed
number reproduces the same draw. Wildcards written directly in the
prompt body are NOT touched here -- they remain sd-dynamic-prompts'
per-image draws. See var_expand.py for the full rule set.
"""
import importlib.util
import os

import gradio as gr

from modules import scripts
from modules.processing import process_images

_EXPANDER_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "var_expand.py")


def _load_expander():
    if not os.path.exists(_EXPANDER_PATH):
        raise FileNotFoundError("var_expand.py not found next to this script: "
                                + _EXPANDER_PATH)
    spec = importlib.util.spec_from_file_location("var_expand_shared",
                                                  _EXPANDER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _wildcard_loader():
    """Return a loader(name) -> [lines] reading sd-dynamic-prompts
    wildcard .txt files (blank lines and '#' comments are skipped)."""
    forge_root = os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))
    candidates = [
        os.path.join(forge_root, "extensions", "sd-dynamic-prompts",
                     "wildcards"),
        os.path.join(forge_root, "wildcards"),
    ]
    base = next((c for c in candidates if os.path.isdir(c)), candidates[0])
    cache = {}

    def loader(name):
        if name in cache:
            return cache[name]
        path = os.path.join(base, *name.split("/")) + ".txt"
        entries = []
        if os.path.exists(path):
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                entries = [ln.strip() for ln in f
                           if ln.strip() and not ln.strip().startswith("#")]
        cache[name] = entries
        return entries

    return loader


class Script(scripts.Script):
    def title(self):
        return "Var Assign"

    def ui(self, is_img2img):
        defs_text = gr.Textbox(
            label="Definitions (one per line: SYMBOL = short | added detail)",
            lines=6, value="",
            placeholder="A = Arona | light blue hair, sailor uniform")
        defs_file = gr.Textbox(
            label="Definitions file (optional)",
            value="",
            info="A text file with the same definition lines. "
                 "Definitions above override the file's.")
        wc_seed = gr.Number(
            label="Wildcard seed (-1 = random on every Generate)",
            value=-1, precision=0,
            info="Wildcards inside definitions are always drawn once "
                 "per symbol, so a symbol keeps one identity within a "
                 "generation. -1 draws fresh on every Generate, "
                 "independent of the image seed; fix a number to "
                 "reproduce the same draw.")
        return [defs_text, defs_file, wc_seed]

    def run(self, p, defs_text, defs_file, wc_seed):
        expander = _load_expander()
        merged = ""
        if defs_file and defs_file.strip():
            with open(defs_file.strip().strip('"'), encoding="utf-8") as f:
                merged = f.read()
        if defs_text and defs_text.strip():
            merged = merged + "\n" + defs_text if merged else defs_text
        defs = expander.load_definitions(merged)
        original = p.prompt
        seed = int(wc_seed)
        import random as _random
        rng = _random.Random(seed) if seed >= 0 else _random.Random()
        wc = {"loader": _wildcard_loader(), "rng": rng}
        p.prompt = expander.expand(original, defs, wc=wc)
        mode = f"fixed seed={seed}" if seed >= 0 else "random per Generate"
        print(f"[Var Assign] {len(defs)} definition(s); definition "
              f"wildcards drawn per symbol ({mode})")
        print(f"[Var Assign] {original!r} -> {p.prompt!r}")
        return process_images(p)
