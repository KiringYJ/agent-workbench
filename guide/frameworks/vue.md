# Vue Agent Guide

This module supplements the TypeScript and frontend guides for Vue 3 applications. It does not assume that the project uses Vuetify or another component library.

## Version and Project Conventions

- Read the installed `vue` version and relevant framework integrations from the package manifest or lockfile before changing component APIs or configuration.
- Inspect nearby single-file components, routing, state management, testing, and build conventions before introducing a new pattern.
- Confirm unfamiliar or version-sensitive Vue behavior against the official documentation for the installed version and the local TypeScript types. Do not assume a pattern from another Vue major version applies.
- Preserve the project's established component registration and import strategy unless the task explicitly changes it.

## Single-File Component Architecture

- Use Vue 3 Composition API with `<script setup lang="ts">` for new or substantially rewritten single-file components unless the project documents another established convention.
- Keep single-file component sections ordered as `<script>`, `<template>`, then `<style>`.
- Keep source state minimal and derive presentation values with `computed`.
- Use watchers for actual side effects or synchronization boundaries, not as a substitute for derived state.
- Keep props read-only and use typed emits for upward communication.
- Follow the project's established `v-model` contract and type every public prop, emit, slot, and exposed method that the local tooling supports.
- Split repeated or substantial presentation blocks into focused child components.
- Keep page or modal orchestration separate from reusable form, list, and row presentation.
- Do not create a composable for a pure one-off formatting helper.

## Behavior and Lifecycle

- Preserve public props, emits, slots, routes, state-store contracts, and loading or error behavior unless the task explicitly changes them.
- Keep ownership clear: parents coordinate data and navigation; focused children render reusable UI and emit intentional events.
- Clean up timers, listeners, observers, and other external effects when their owning component or scope is disposed.
- Do not mutate props or hide cross-component state in module-level variables.

## Vue Verification

In addition to the frontend verification guide, run the project's Vue-aware type check, targeted component tests, lint checks, and production build as appropriate. Verify changed prop and emit contracts, reactive updates, mount and unmount behavior, router or store integration, and relevant loading, empty, error, and disabled states.

### Strict Vue Checks with Oxlint

Use the strict Oxlint configuration from the TypeScript guide and enable the built-in Vue plugin for supported SFC script rules. Verify type-aware rule coverage in SFCs before relying on it. Oxlint currently lints the script blocks of Vue SFCs. [Oxlint framework support](https://oxc.rs/compatibility.html) · [Oxlint built-in plugins](https://oxc.rs/docs/guide/usage/linter/plugins.html)

Add `vue-tsc` for the separate type check. Set `compilerOptions.strict` and `vueCompilerOptions.strictTemplates` to `true` in the application config that includes the `.vue` files, or inherit them through `extends`. A solution config that only references the application config does not pass its settings down. The Vue check covers invalid prop types, unknown props and events, and `v-model` bindings. [Vue compiler options](https://github.com/vuejs/language-tools/wiki/Vue-Compiler-Options#stricttemplates)

For example, use these `package.json` scripts for an npm project with `tsconfig.app.json`.

```json
{
  "scripts": {
    "lint": "oxlint --vue-plugin",
    "typecheck": "vue-tsc --noEmit -p tsconfig.app.json"
  }
}
```

Run `lint`, `typecheck`, and the project's production build in CI. The build compiles Vue templates and rejects malformed template syntax. Template policies such as banning `v-html` require a separate check if the project mandates them, because Vue supports that directive. [Vue SFC syntax](https://vuejs.org/api/sfc-spec.html#template) · [Vue `v-html` directive](https://vuejs.org/api/built-in-directives.html#v-html)

While the installed `vue-tsc` requires the TypeScript 6 API, keep `typescript` on a supported 6.x release for that checker. Oxlint uses its own TypeScript 7 engine through `oxlint-tsgolint`. If the project also uses the standalone TypeScript 7 CLI, install it under a package alias such as `"@typescript/native": "npm:typescript@^7"`. Confirm which executable `tsc --version` selects. [Vue TypeScript 7 tracking](https://github.com/vuejs/language-tools/issues/6124) · [Oxlint type-aware linting](https://oxc.rs/docs/guide/usage/linter/type-aware.html)

When a type-aware Oxlint rule reports a false positive at a `.vue` import boundary such as `createApp(App)`, confirm that `vue-tsc` resolves the component. Scope any suppression to the affected line and rule, and explain the reason in the comment.
