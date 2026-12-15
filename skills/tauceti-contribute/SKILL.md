---
name: tauceti-contribute
description: Select a Tau Ceti Lean roadmap target, coordinate an Intention when applicable, develop and verify the proof locally, and prepare or submit a pull request.
---

<!-- agent-workbench: managed portable-skill -->

# Contribute a Lean proof to Tau Ceti

Use the skill's route in the Agent Guide and resolve it through the active platform binding.

1. **Select a target.** Read Tau Ceti's current rules, find the canonical roadmap area and exact target in the roadmap's Lean statements, and check open upstream PRs and Intentions for overlapping statements. Reuse existing code or select an available target if equivalent work is already active. Existing-code improvements follow the scope rules in `AGENTS.md`. For substantial work, prepare an Intention using the roadmap repository's issue template and its `claim` command. With authorization for both public actions, post them and verify the assignment. [Tau Ceti rules](https://github.com/TauCetiProject/TauCeti/blob/main/AGENTS.md) [Roadmap and Intention procedure](https://github.com/TauCetiProject/TauCetiRoadmap#coordinating-work-intentions-and-claims)
2. **Prepare the checkout.** Reuse a compatible project checkout with enough space for caches and builds. Check `git status --short`, the canonical upstream remote, and the intended fork and identity before staging or publishing. Start a standalone branch from current canonical `main`. Keep other work separate. Use the repository's `lean-toolchain` and pinned Mathlib. Check the prerequisites for the documented cache downloads and build before setting up the checkout. Use GitHub's normal sign-in flow for a fork or PR when needed. [Tau Ceti build instructions](https://github.com/TauCetiProject/TauCeti#building)
3. **Write the proof.** Discuss the mathematical statement and strategy as needed. Follow the repository's AI authorship rules, reuse existing declarations, and keep the contribution within the permitted source scope. Verify the exact target and adhere to current axiom, import and source guards. Build the changed modules during development and keep the change independent of unmerged PRs.
4. **Run the required checks.** Re-read the upstream build instructions for the checkout. Run the documented `lake build --iofail`, `lake test` and `lake lint` checks on the final candidate against the correct canonical base, along with the template's declaration quality checks. Save evidence tied to the candidate commit. After any source or base changes, repeat the affected checks. Keep local verification, PR CI and staging status distinct.
5. **Prepare and submit.** Prepare the title and PR body using the current template, including the standalone `Roadmap:` attribution line, exact target where applicable, and the completed quality pass. Review the diff and outbound text for private information, and verify the branch, commit and fork. Commit, push, open a PR or post comments only within explicit user authorization. Use the host's GitHub connector or the installed Git/GitHub CLI verified for this fork. After submitting, report the link, head, checks and current GitHub status. [Tau Ceti pull request template](https://github.com/TauCetiProject/TauCeti/blob/main/.github/pull_request_template.md)

Adapted from the [SAIR Tau Ceti contribution skill](https://skills.openmathmodel.org/_versions/tauceti-contribute/2f7cb16cb343375aa83f6033aa3464b8e7c75388ff1667f89d9a4fd505c707c8/SKILL.md). This adaptation uses native Git, GitHub and Lake and omits the platform setup helper. [Apache-2.0 license](LICENSE)
