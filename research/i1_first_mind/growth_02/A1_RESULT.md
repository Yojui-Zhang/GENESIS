# GROWTH-02 Stage A1 — official artifact qualification

2026-12-31 Taipei. Primary v7.6 turn 01a2cadc-68c6-7f63-97c6-be91c338259a, base 19f5b91eaa263d24863b86dce47eea4cc13c99f8. Only six official wheels from pypi.org / files.pythonhosted.org, no installation or execution. Scope: offline evaluation qualification, never a new World implementation.

## 01 — Acquisition and integrity: PASS

Exact artifact URLs, file names, sizes and SHA-256 in A1_ARTIFACTS.json, SHA256 5d3c9be115e54289fdd7103a1eba030e51b9c4c365946c5593c238b23b025427. All six non-yanked official release JSON records matched the previously frozen SHA, exact files acquired only once. Total 13,723,866 B (<20MiB). Initial metadata-only precheck failed incorrectly on the dual manylinux2014_x86_64.manylinux_2_17_x86_64 filename; no download happened in that attempt. Recorded false negative; corrected only the tag parser to split the platform tag on dots, no version/hash/platform change. Subsequent actual acquisition passed all SHA/length checks. Root acquisition CPU .10+.02 (precheck), .21+.06 seconds (actual), measured wall 1.08+4.92 seconds, RSS peak 35,456 KiB. Local private temporary folder 13,730,318 B including pins (no extraction); binaries not committed or redistributed.

Independent lane01: whole hashes/size again exact, 907 ZIP members (33 explicit dirs), 874 regular files equal 874 unique RECORD paths, 868/868 non-self file digests and lengths exact, 32,873,325 uncompressed bytes excluding six unsigned RECORD self rows. No duplicates, absolute/traversal/backslash/drive-prefixed paths, links or encrypted entries. Internal WHEEL tags agree filename sets, five py3-none-any; pygame cp312-cp312-manylinux2014_x86_64 and cp312-cp312-manylinux_2_17_x86_64. Actual counts: MiniGrid 68/68/67 (files/RECORD/hashed), Gymnasium225/225/224, pygame563/563/562, cloudpickle7/7/6, Farama6/6/5, typing5/5/4. CPU .29+.02s, wall .37s, RSS30904 KiB rc0. No import/extract/install.

## 02 — Dependency closure PASS (metadata only); core license conflict confirmed, STOP runtime qualification

Actual wheel METADATA for CPython3.12/Linux, no extras: MiniGrid requires NumPy>=2.0, Gymnasium>=1.1, pygame-ce>=2.4; Gymnasium NumPy>=1.21, cloudpickle>=1.2, typing-extensions>=4.3, Farama-Notifications>=0.0.1. Four remaining wheels have no Requires-Dist. Existing local NumPy2.1.3 qualifies version metadata only, not runtime compatibility. No unlisted base mandatory dependencies in metadata.

MiniGrid 3.4.0 actual wheel METADATA `License: MIT License` / MIT classifier / License-File LICENSE but sole packaged dist-info/licenses/LICENSE 2507B/40 lines SHA256 6c2915ffe9ac7ad36b26a36d03c2297ccc42a3dd914c902b28bfd5ff08c21b7c is Apache 2.0 heading, sections 1 and 9 only plus literal diff marker `@@ -154,49 +194,23 @@`; missing copyright/patent grant and redistribution sections; no MIT instrument. Ten BabyAI Python files incl the specified tasks/verifier attribute copying/adaptation from mila-iqia/babyai (upstream BSD3 license from Stage A). No distinct BabyAI BSD notice in exact wheel. Thus upstream discrepancy not merely website formatting. Official author clarification for exact release would be needed; do not independently change version or contact maintainer without separate authority. This is an evidence/permission gate, not a declaration of illegality.

pygame-ce metadata LGPL v2.1, embedded README clarifies LGPL-2.1-or-later. Wheel has pygame/docs/generated/LGPL.txt 26,430B SHA a190dc9c8043755d90f8b0a75fa66b9e42d4af4c980bf5ddc633f0124db3cee7, 29 bundled .libs shared libraries incl SDL2, SDL2_image/mixer/ttf, ALSA, FLAC, FreeType. Metadata points to docs/licenses; no such wheel tree/per-library standalone notices; legal-named members only LGPL.txt and 203B music credit. Do not infer absence of notices embedded in binary strings. Gymnasium MIT text, cloudpickle BSD3 text, Farama MIT text, typing_extensions PSF2 actual. No clearance to repackage native libraries or code. Lane02 measured CPU .16s, wall .19s, RSS18908 KiB rc0; not executed.

| Usage | A1 classification |
| --- | --- |
| Local isolated research | UNQUALIFIED, STOP on unresolved core license |
| External offline evaluation | UNQUALIFIED |
| GENESIS source integration | HOLD |
| Modification/republication | HOLD |
| Distribution in future preview | HOLD |
| Commercial deployment | Not evaluated |

## 03 — Exact-source interface checked; future A2 conditional paper specification

Lane03 exact wheel source: minigrid/__init__.py:697–699/817–819/871–872 registers GoToLocalS8N7-v0 (8,7), OpenDoorLoc-v0(select_by=loc), Pickup-v0, actual registry call L1173. core/actions.py:7–20 left0/right1/forward2/pickup3/drop4/toggle5/done6. minigrid_env.py:533–603 increments even blocked/no-op, drop moves carried object, default done no-op. L42,71–83,605–665 and core/grid.py:269–274 observation image uint8[7,7,3]=147B, dir0–3, mission str; hidden grid/mask/absolute pose forbidden. BabyAI verifier.py L26,270–285,290–316,341–359: default BABYAI_DONE_ACTIONS unset; success face matching object, take actual matching target while previously empty, toggle matching door to open. roomgrid_level.py L76–108 plus minigrid_env.py L595–603 positive goal reward and termination, failure terminal reward0, timeout truncated, both flags independent; zero reward alone is not failure. pygame+freetype mandatory imports minigrid_env.py L10–11 even headless; display only human branch L769–782; metadata L26–28 as above. Official MiniGrid L1175–1183 / Gymnasium __init__ L64–69 read Farama_notifications static dict (wheel __init__.py L1–8 empty). No unavoidable network/service identified in these selected source paths; actual native linking/offline behavior unverified. Lane03 CPython stdlib ZIP inspections CPU .08 user+.02sys wall .13s RSS12996 KiB, single core, no package imports or execution.

Conditional later A2 minimal specification (NOT authorized/executed here):
1. Exact three task IDs, one make/reset per task render_mode=None, one frozen evaluator-only seed per task disjoint from future held. Report actual create/reset and legitimate copied obs shape/dtype/147B/dir/UTF8 mission; no hidden state to actor.
2. One total prospective native decision and real step in preregistered first task. Non-learning probe chooses legal left/right using copied direction; commit owner, opaque episode/index, observation and action digest before step; one actual adjacent receipt and check observed modular direction change. Other two tasks zero steps; no globals/teacher/learning, separate flags. Same-process POD is a code-reviewed separation, not adversarial security sandbox.
3. Measure separate cold make/reset/one step CPU/wall/RSS/raw and allocated bytes; no extrapolated 60Hz/years or power without measurement; unknown headroom explicitly unknown. No expansion/retries.
4. A2 only after actual core license qualification plus specific primary admission; current gate STOP. Existing source A avoids artificial task selection and strongest same-info B0 must not be weakened. No claim growth, consciousness or First Mind.

## Disposition

ARTIFACT_INTEGRITY_PASS / BASE_DEPENDENCY_METADATA_CLOSURE_PASS / EXACT_SOURCE_INTERFACE_PASS / CORE_LICENSE_CONFLICT_CONFIRMED / RUNTIME_UNQUALIFIED / LEARNING_EXPERIMENT_HOLD. Root and three lanes used <1 CPU second for acquisition and static reads, 6 unique wheels 13.72MB, no package execution/download of other packages/compilation. No third-party binaries in Git. False precheck and real unresolved license retained. Request primary decide a distinct actionable route (for example the already-designated alternative environment when legitimately qualified) or single source-authorized clarification; no repetitive environment scans or version switching under this scope. Main, v0.3, private individual, AL-1.4, formal HOLD unchanged.
