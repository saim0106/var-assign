# Var Assign — Extension version

Always-on extension version of Var Assign for Forge / A1111-style WebUIs.
Same expansion semantics as the selectable script (see the main project:
https://github.com/saim0106/var-assign), plus memory:

- **Auto-save**: the definitions box, definitions-file path and wildcard
  seed are saved to `state.json` in this extension folder on every
  generation and restored into the UI on startup. They survive restarts
  and ui-config resets.
- **Presets**: named definition sets stored as plain text files in
  `presets/`; load / save / delete from the Var Assign accordion. The
  files can also be edited with any text editor.
- Expansion runs in `before_process()`, before Dynamic Prompts'
  `process()`, so `{a|b}` groups and `__wildcards__` produced by
  definitions behave exactly as with the script version. Being always-on,
  it no longer occupies the selectable-script slot, so it can be combined
  with other selectable scripts (e.g. Cast Expand).

## Install

Copy this folder as `extensions/var-assign/` in the WebUI root and
restart the WebUI. `scripts/var_expand.py` (the expansion engine) is
bundled; the extension is self-contained.

## Notes

- The definitions file, when set, is read first and the definitions box
  is merged on top (box wins), same as the script version.
- A missing definitions file raises an error instead of silently
  generating with different definitions.
- Only the positive prompt is expanded (parity with the script version).
