---
name: gap-groups-query
description: Identify finite groups from generators or standard constructors and query GAP's SmallGrp, TransGrp and PrimGrp libraries.
---

<!-- agent-workbench: managed portable-skill -->

# Query GAP finite groups

Use the skill's route in the Agent Guide and resolve it through the active platform binding.

Start an existing local GAP and load the packages needed for the question. Use `gap -r` to ignore user-specific roots and startup files when the packages are on an approved GAP root. Check that `LoadPackage("smallgrp")`, `LoadPackage("transgrp")` or `LoadPackage("primgrp")` succeeds. Report missing tools and data before proposing project-local setup. [Running GAP](https://docs.gap-system.org/doc/ref/chap3.html) [GAP packages](https://www.gap-system.org/packages/)

- **Identify an abstract group.** Construct it with fixed GAP operations, for example `g := Group((1,2,3,4), (1,3));` or `g := PSL(2,7);`. Validate permutation data and integer arguments. Never evaluate supplied source text. Compute `Size(g)` and the requested invariants such as `Size(Centre(g))` or `Exponent(g)`. Use `IdGroup(g)` when `IdGroupsAvailable(Size(g))` holds. `StructureDescription(g)` is a readable description and can be shared by distinct groups.
- **Look up and filter SmallGroups.** Check `SmallGroupsAvailable(n)` for representatives and `NumberSmallGroupsAvailable(n)` for counts. Use `NumberSmallGroups(n)`, `SmallGroup(n, i)` with a valid index, or selectors such as `IdsOfAllSmallGroups(64, IsAbelian, true)`. For predicates outside documented selectors, filter an explicitly bounded set and report the evaluated scope. [SmallGrp manual](https://docs.gap-system.org/pkg/smallgrp/doc/chap1_mj.html)
- **Identify a permutation action.** Fix the intended set of points, including any explicitly specified fixed points. Check transitivity on that set before seeking its transitive index and primitivity before seeking its primitive index. Use `TransitiveIdentification(g)` or `PrimitiveIdentification(g)` where implemented for the degree and action. GAP identification on moved points requires a matching action. A full permutation action and its restriction to moved points can give different conclusions.
- **Look up or filter by degree.** Check `TransitiveGroupsAvailable(n)` or `PrimitiveGroupsAvailable(n)`. Use `NrTransitiveGroups(n)` or `NrPrimitiveGroups(n)` before selecting `TransitiveGroup(n, i)` or `PrimitiveGroup(n, i)`. Use documented selectors such as `AllTransitiveGroups(NrMovedPoints, 6, IsPrimitive, true)`. Keep listings bounded. Some large degrees support lookup with separately installed data but have limited identification or filtering. [TransGrp manual](https://docs.gap-system.org/pkg/transgrp/doc/manual.pdf) [PrimGrp manual](https://docs.gap-system.org/pkg/primgrp/doc/manual.pdf)

Report the order, invariants, abstract ID `[n, i]` when available and permutation label (such as `6Ti`) with its degree when relevant. State coverage and any limits on filters. Cite the GAP version (`GAPInfo.Version`), the library versions (`PackageInfo("smallgrp")[1].Version`, with the applicable package name), and the library's credits for the table or degree queried.

Adapted from the [SAIR GAP groups skill](https://skills.openmathmodel.org/_versions/gap-groups-query/65dc96c1bd87850d5e694b60b3d0c71897efdc4df3aa0dea482ec7253890307d/SKILL.md). This adaptation uses native GAP commands and omits the wrapper. [Apache-2.0 license](LICENSE)
