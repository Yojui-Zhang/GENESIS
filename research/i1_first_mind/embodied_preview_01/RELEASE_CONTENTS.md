# Release contents / 發行內容

**Release gate.** This inventory describes the v0.1 archive **only when released**: one real bounded smoke using the exact distributed binary plus independent review. A checkout of these sources, a successful build, or a draft of this inventory is not evidence the release passed. The smoke is an interface/persistence check, not a general intelligence benchmark.

| Path in archive | Purpose |
|---|---|
| `genesis_individual` | Exact Linux native binary used in the archived two-process smoke; not recompiled during packaging. |
| `START.sh`, `README.md`, `RELEASE_CONTENTS.md` | Local user-workdir launcher, bilingual quickstart and this inventory. |
| `MANIFEST.sha256` | SHA-256 list of the released files, excluding the manifest itself; detects accidental changes, not a publisher signature. |
| `smoke/` | Original commands, stdout/stderr and execution/check records from the **one** release smoke. Commands, ownership/sensor traces, costs, refusal and restoration are real, not reconstructed or selected from alternative runs. |
| `src/embodied_preview_01/` | `BUILD.sh`, `cli.cpp`, `render.hpp`, `render.cpp`. The build script supports the release and the adjacent research layout. |
| `src/growth_09/` | Unchanged core: `world.cpp/.hpp`, `terrain.cpp/.hpp`, `learner.cpp/.hpp`, `individual.cpp/.hpp`, `joint.cpp/.hpp`, `codec.hpp` (11 files). Relative includes are preserved. |

The regular runtime is local and single-user. It requires a compatible Linux userspace/CPU; no GPU, external model, package download, internet access or Python is used by the native program. Source rebuilding is optional and requires GNU C++17 and standard Linux build utilities. A rebuilt binary is not the exact tested release binary merely because it compiles.

**刻意不隨包發行：** 私人 Genesis-01、研究者或使用者存檔、截斷測試副本、任何 `.gnle` 或 `.bridge`、模型權重、完整研究封存及歷史分支。使用者自行建立新個體；存檔留在本機專用目錄。發布包中的 smoke 記錄保留失敗嘗試（拒絕零步存檔、不安全路徑及損壞的副本）及其結果，而不是把這些檔案當作可載入範例。

上一階段的 16 個記憶對照僅有 3 個改變下一步，低於預登記的 4 個。完整性與延續機制不能替代此項未達標的能力證據。This preview does not release or modify formal World Core, an individual consciousness claim, any HOLD, or the main branch.
