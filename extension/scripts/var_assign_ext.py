"""Var Assign - extension (always-on) version for Forge / A1111-style WebUIs.

Same expansion semantics as the selectable-script version, plus memory:

- The current definitions / definitions-file path / wildcard seed are
  auto-saved to state.json next to this extension on every generation and
  restored into the UI fields on startup, so they survive restarts and
  ui-config resets.
- Named presets: definition sets stored as plain .txt files in the
  extension's presets/ folder, switchable from the UI (and editable with
  any text editor).

The expansion itself happens in before_process(), i.e. before other
always-on scripts' process() hooks (such as Dynamic Prompts) run, so
{a|b} groups and __wildcards__ coming from definitions are still handled
by Dynamic Prompts exactly as with the script version.
"""

import importlib.util
import json
import os
import random

import gradio as gr

from modules import scripts

EXT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(EXT_DIR, "state.json")
PRESET_DIR = os.path.join(EXT_DIR, "presets")
EXPANDER_PATH = os.path.join(SCRIPT_DIR, "var_expand.py")

STATE_DEFAULTS = {"defs_text": "", "defs_file": "", "wc_seed": -1, "last_preset": ""}


# ---------------------------------------------------------------- state

def load_state():
    state = dict(STATE_DEFAULTS)
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for key in STATE_DEFAULTS:
                if key in data:
                    state[key] = data[key]
    except (OSError, ValueError):
        pass
    return state


def save_state(state):
    merged = dict(STATE_DEFAULTS)
    merged.update({k: v for k, v in state.items() if k in STATE_DEFAULTS})
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_PATH)
    return merged


# ---------------------------------------------------------------- presets

def _preset_path(name):
    name = (name or "").strip()
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise ValueError("Preset name must be a plain name (no path separators).")
    return os.path.join(PRESET_DIR, name + ".txt")


def list_presets():
    if not os.path.isdir(PRESET_DIR):
        return []
    return sorted(
        os.path.splitext(fn)[0] for fn in os.listdir(PRESET_DIR) if fn.endswith(".txt")
    )


def load_preset(name):
    with open(_preset_path(name), encoding="utf-8-sig") as f:
        return f.read()


def save_preset(name, text):
    os.makedirs(PRESET_DIR, exist_ok=True)
    with open(_preset_path(name), "w", encoding="utf-8") as f:
        f.write(text or "")


def delete_preset(name):
    path = _preset_path(name)
    if os.path.exists(path):
        os.remove(path)


# ---------------------------------------------------------------- UI callbacks

def ui_load_preset(name):
    if not name:
        raise gr.Error("Choose a preset to load.")
    text = load_preset(name)
    state = load_state()
    state["last_preset"] = name
    state["defs_text"] = text
    save_state(state)
    return text


def ui_save_preset(name, defs_text):
    name = (name or "").strip()
    if not name:
        raise gr.Error("Enter a preset name.")
    save_preset(name, defs_text)
    state = load_state()
    state["last_preset"] = name
    state["defs_text"] = defs_text or ""
    save_state(state)
    return gr.update(choices=list_presets(), value=name)


def ui_delete_preset(name):
    if not name:
        raise gr.Error("Choose a preset to delete.")
    delete_preset(name)
    state = load_state()
    if state.get("last_preset") == name:
        state["last_preset"] = ""
        save_state(state)
    return gr.update(choices=list_presets(), value=None)


def ui_refresh_presets(current):
    choices = list_presets()
    value = current if current in choices else None
    return gr.update(choices=choices, value=value)


# ---------------------------------------------------------------- expansion

def _load_expander():
    spec = importlib.util.spec_from_file_location("var_assign_expand", EXPANDER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _forge_root():
    # <root>/extensions/var-assign/scripts/var_assign_ext.py -> <root>
    return os.path.dirname(os.path.dirname(EXT_DIR))


def _wildcard_loader():
    folder = os.path.join(
        _forge_root(), "extensions", "sd-dynamic-prompts", "wildcards"
    )

    def load(name):
        path = os.path.join(folder, name + ".txt")
        if not os.path.isfile(path):
            raise ValueError(
                "Wildcard file not found: __%s__ (looked in %s)" % (name, folder)
            )
        lines = []
        with open(path, encoding="utf-8-sig") as f:
            for raw in f:
                line = raw.strip()
                if line and not line.startswith("#"):
                    lines.append(line)
        if not lines:
            raise ValueError("Wildcard file has no usable lines: __%s__" % name)
        return lines

    return load


# ---------------------------------------------------------------- script

class VarAssignExt(scripts.Script):
    alwayson = True

    def title(self):
        return "Var Assign"

    def show(self, is_img2img):
        return scripts.AlwaysVisible

    def ui(self, is_img2img):
        state = load_state()
        with gr.Group():
            with gr.Accordion("Var Assign", open=False):
                enabled = gr.Checkbox(label="Enable Var Assign", value=True)
                defs_text = gr.Textbox(
                    label="Definitions (SYMBOL = short | added detail; "
                    "choices: SYMBOL = opt1 || opt2). Auto-saved on generate.",
                    value=state["defs_text"],
                    lines=6,
                    placeholder="GIRL = 1girl, alice | long blonde hair, blue dress",
                )
                defs_file = gr.Textbox(
                    label="Definitions file (optional; the box above "
                    "overrides the file's definitions)",
                    value=state["defs_file"],
                    placeholder=r"Q:\mugi\cast\my_defs.txt",
                )
                wc_seed = gr.Number(
                    label="Wildcard seed (-1 = fresh draw every Generate; "
                    "a fixed number reproduces the draw)",
                    value=state["wc_seed"],
                    precision=0,
                )
                with gr.Row():
                    preset = gr.Dropdown(
                        label="Preset",
                        choices=list_presets(),
                        value=state["last_preset"] or None,
                        allow_custom_value=True,
                        scale=3,
                    )
                    load_btn = gr.Button("Load", scale=1)
                    delete_btn = gr.Button("Delete", scale=1)
                    refresh_btn = gr.Button("Refresh list", scale=1)
                with gr.Row():
                    preset_name = gr.Textbox(
                        label="Preset name (for saving)", value="", scale=3
                    )
                    save_btn = gr.Button("Save preset", scale=1)
                load_btn.click(fn=ui_load_preset, inputs=[preset], outputs=[defs_text])
                save_btn.click(
                    fn=ui_save_preset, inputs=[preset_name, defs_text], outputs=[preset]
                )
                delete_btn.click(fn=ui_delete_preset, inputs=[preset], outputs=[preset])
                refresh_btn.click(fn=ui_refresh_presets, inputs=[preset], outputs=[preset])
        return [enabled, defs_text, defs_file, wc_seed, preset]

    def before_process(self, p, enabled, defs_text, defs_file, wc_seed, preset):
        # Auto-save the current field values on every generation, whether
        # or not expansion runs: this is the extension's memory.
        state = load_state()
        state["defs_text"] = defs_text or ""
        state["defs_file"] = defs_file or ""
        try:
            state["wc_seed"] = int(wc_seed)
        except (TypeError, ValueError):
            state["wc_seed"] = -1
        if preset:
            state["last_preset"] = preset
        save_state(state)

        if not enabled:
            return

        expander = _load_expander()
        merged = ""
        path = (defs_file or "").strip().strip('"')
        if path:
            if not os.path.isfile(path):
                raise ValueError(
                    "Var Assign: definitions file not found: %s" % path
                )
            with open(path, encoding="utf-8-sig") as f:
                merged = f.read()
        box = defs_text or ""
        if box.strip():
            merged = merged + "\n" + box if merged else box
        defs = expander.load_definitions(merged)

        seed = state["wc_seed"]
        rng = random.Random(seed) if seed >= 0 else random.Random()
        wc = {"loader": _wildcard_loader(), "rng": rng}
        p.prompt = expander.expand(p.prompt, defs, wc=wc)
        mode = "fixed seed=%d" % seed if seed >= 0 else "random per Generate"
        print(
            "[Var Assign] %d definition(s); definition wildcards: %s"
            % (len(defs), mode)
        )
