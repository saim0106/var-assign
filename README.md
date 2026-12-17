# Var Assign

A generic symbol-substitution script for **Stable Diffusion WebUI Forge Neo**
(developed and verified on Forge Neo; it uses the standard WebUI script API).

Define reusable text fragments — a character, a prop, an environment,
anything — under short symbols in the script's UI field, then refer to
them in the prompt as `{$SYMBOL}`. There are no positions and no person
limit, unlike cast/position-based systems.

## Installation

### Extension version (recommended)

Copy the `extension/` folder as `extensions/var-assign/` in your WebUI
root and restart the WebUI. The extension is always on, so it does not
occupy the selectable-script slot and can be combined with other
selectable scripts (such as Cast Expand). It also adds memory:

- **Auto-save**: the definitions box, definitions-file path and wildcard
  seed are saved on every generation and restored on startup, surviving
  restarts and ui-config resets.
- **Presets**: named definition sets (plain text files in `presets/`)
  that can be loaded, saved and deleted from the Var Assign accordion.

Expansion semantics are identical to the script version below.

### Script version

1. Copy `var_assign_script.py` and `var_expand.py` into your WebUI's
   `scripts/` folder (the two files must sit next to each other).
2. Restart the WebUI.
3. In txt2img, choose **Var Assign** from the Script dropdown.

## Definitions

One definition per line, written in the script's Definitions field
(or loaded from a text file via the Definitions file field; field
definitions override the file's):

```
A = Arona | light blue hair, heterochromia, white sailor uniform
SWORD = a glowing blue greatsword
ROOM = a classroom at sunset | warm sunlight through the windows
```

The form is `SYMBOL = short | added detail`. The **full form is
composed**: `short` + the added detail, so the short form is written
only once. Without a `|`, the whole text is used as-is.

## References

| Reference     | Expands to                                        |
|---------------|---------------------------------------------------|
| `{$A}`        | First use: the full form. Later uses: the short form. |
| `{$A.full}`   | Always the full form.                             |
| `{$A.short}`  | Always the short form.                            |

Example — with the definitions above, the prompt

```
{$A} holds {$SWORD} in {$ROOM}. {$A} smiles.
```

becomes

```
Arona, light blue hair, heterochromia, white sailor uniform holds
a glowing blue greatsword in a classroom at sunset, warm sunlight
through the windows. Arona smiles.
```

Referencing an undefined symbol stops the generation with an error
listing the defined symbols, so typos fail loudly instead of silently.

Definitions may reference other symbols (`PARTY = {$A} {$B}`), and a
definition's text may contain `{a|b}` choice groups: those pass through
untouched and are resolved afterwards by sd-dynamic-prompts.

## Choice definitions

Separate options with `||` to make a symbol stand for one of several
alternatives:

```
HERO = __cast/alpha__ || __cast/beta__ || a wandering knight
```

Var Assign picks **one option per symbol per generation**, using the
Wildcard seed (a fixed seed reproduces the pick), and every reference
in that generation expands to the picked option — the symbol keeps
one identity, exactly like a wildcard draw. Each option may itself
use the `short | detail` form, `{$OTHER}` references and wildcards.
A `{a|b}` group is not a choice definition: the `||` only counts
outside `{}` groups.

## Wildcards in definitions

A definition may contain sd-dynamic-prompts wildcards, e.g.
`A = __my_wildcards/characters__`. Var Assign always draws such
wildcards **itself, once per symbol per Generate**:

- Within one generation the symbol keeps a single identity — every
  `{$A}` refers to the same drawn text (A = A).
- Different symbols drawing from the same wildcard file get different
  lines where possible.
- The whole batch shares the draw.

The **Wildcard seed** field controls the draw:

- `-1` (default): a fresh draw on every Generate press, independent of
  the image seed. Fix the image seed to iterate on a prompt while the
  character keeps changing.
- A fixed number: the same draw is reproduced every time.

Wildcard files are read from `extensions/sd-dynamic-prompts/wildcards/`
(plain `.txt` files, one entry per line; blank lines and `#` comments
are skipped).

Wildcards written **directly in the prompt body** are not touched by
Var Assign; they remain sd-dynamic-prompts' per-image draws.

## Known limitations

- The script version, being a selectable script, cannot be combined
  with another selectable script (such as Cast Expand) in the same
  generation. The extension version has no such restriction.
- If you group symbols into a set definition (`PARTY = {$A} {$B} {$C}`),
  which member receives the full form can shift when the same symbols
  are also referenced elsewhere in the prompt. List sets directly in
  the prompt body, or use the `.full` forms inside the set
  (`PARTY = {$A.full} {$B.full} {$C.full}`).
- To draw the same wildcard several times independently, use several
  symbols (e.g. `ITEM1`, `ITEM2`); one symbol always keeps one draw.

## License

MIT — see `LICENSE`.
