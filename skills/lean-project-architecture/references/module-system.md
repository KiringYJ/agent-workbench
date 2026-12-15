# Lean module system

Adapted for agent-workbench. See [sources and changes](../NOTICE.md).

Follow the pinned Lean version and the project's conventions. This guidance applies where the module system is already used or its adoption is requested. A module cannot import an older non-module file, so port dependencies before consumers.

## Visibility and imports

In a modular file, place `module` after ordinary header comments, imports next, and the module documentation after imports. Use `public` or a `public section` for the exported API. Use `public import` when an import is required by the exported interface, and ordinary imports for proof dependencies. Verify the availability of instances and notation in client modules.

A public definition's body may need `@[expose]` where definitional reduction is part of the API. For an internal definition behind a public interface, prefer an equation, evaluation, or extensionality lemma when it supplies the intended downstream behavior. Test reduction and visibility in a client on the pinned toolchain. Tactic implementations or elaborator code can need `meta` declarations or imports. Follow local examples and confirm with the compiler.

## Port and verify

1. Inspect the import graph and dependency pins. Find the lowest unported dependencies and identify the public surface before editing. Obtain the project decision when porting would require a dependency or toolchain change.
2. Move modules from leaves upward, preserving public declarations and the behavior expected by importers. Restore visibility, export needed imports, and verify definitional reduction explicitly after each move. Narrow imports and exposure only with downstream checks.
3. Update affected checkers that parse declarations to account for module headers, decorated imports, `public` and `meta` modifiers, open sections, and `_root_` qualification. Use compiler-backed checks for claims about the environment.
4. Validate the full dependency path and consumers, and rerun any frozen-declaration checks under the project's change policy. For registry intake, consult the destination's current coverage and size limits, including its treatment of unused and generated files.
