# JCO memory-cut audit · prospective

Owner asks practical continued autonomous R&D, with Dot/Codex/Work roles and an iterative gap→proposal→implementation→test→review→next-gap cycle (not GENESIS self-modification). AL-1.4/I1/HOLD/main unchanged. Parent c290605de3dbc54944f39b8fc24213a6948f4e48, protected main fcbde6610abfccebcaf9d721c39286f4e956f990. Prior JCO01 result a36063fb925a024993f2d87a21e3daecee7cf828 closed narrow known-family acquisition, same-information strong baseline tie. No new physical run, no rerun/tuning of JCO, no new action or authority. New question follows PROJECT_PLAN 主控決策讀取覆核: does the *actual logged proposal* depend on an older lawful observation even after matching recent input (including previous command, marker, goal and timing), and can the original constrained decision be represented with a minimal retained observation?

## Fixed source and cuts

Use only the prior frozen JCO source 0dc49c67776b3f7d4b6e9c93439a2f3e11001468 and already owner-authorized original trace.bin (233280 bytes SHA256 1fdafc50920e0a52c6a023c86c96aa0f17aa03ed745aa4f12f3d97340d600cb5) and result.json (29688 bytes SHA256 c9f0e2887c548e42bc020be30ce7ec49d2e2ef86617c0974f265e8049539724a), exact raw backup f1d8bbe621e51b0ad15b729d22e7d3b0af02bfb3, separately mounted read-only, not new branch ancestry. Before seeing raw for this new analysis, freeze source-derived record sequence/formats, full denominator 18 roots x 5 modes = 90 trajectories, 1440 records, 180 d precommits, 1170 W24 packets, valid/delivered receipt flags, exact next commanded mask and result-row linkage. Each W24 contains kind/tick/paid, command, marker, goal, fresh. No generic actor identity in W24; occurrence binding is evaluator-side from fixed original trace, not a new private receipt. Root ordinal, arm index (mode public within group), hidden state, rig, support score, d label, future outcome excluded from inputs. No solver/actor/verify import, replay effect, baseline fitting or label fabrication.

For each mode separately at d4 (before query), exact current key C3/R3/G3 bytes; at d5 (before final), R3/G3/C4/R4 bytes. These include public goal, recent current/prior marker, actual command and timing. Sensitivity at d5 adds full C3 (which echoes earlier B marker); exact entire prefix before d is the consistency negative control. Count total and mixed classes/occurrences, action counts and minimum retrospective disagreement any deterministic map of exactly that cut must make: sum(n-max n_action). No cross-mode pooling, no row ID in key. Full-prefix conflicts invalidate, zero current-cut conflicts is a useful negative (no necessity shown at that cut). Report chosen original outcomes and UNKNOWN counts descriptively in mixed classes, never unchosen outcomes or estimated intervention effect. Preserve original nine same-full-history differing terminal outcomes as UNKNOWN; verify from recorded final masks/receipt histories and result same_history_controls.

## Prospective compact C decision readout, not a full actor

At t3 R3 marker, query 5 iff C marker x>0,y=0; else 3 iff x=0,y<0. At t4 validate current actual mixed mask m in {3,5}, R4 sign x+y nonzero; retain one bit from own previously consumed R1 marker: A_is_Y iff x>0,y=0. If sign positive, final m with certainty1; if negative and m=5, final6 UNKNOWN; if negative and m=3, final5 iff A_is_Y else6 UNKNOWN. R1 must be present/valid, no missing/ambiguous default; R3 consistent with m; m5 cannot coexist with A_is_Y. Also compute deterministic simple recent two-pair comparator using embedded B marker in C3 (B=X implies A=Y when m3; B=Y implies A≠Y). Record exact mask and certainty agreement vs actual precommits; no retraining. Query predicted no historical ambiguity; primary final may have mixed classes, longer cut predicted sufficient; all outputs may tie. If candidate mismatches, fail closed/no adoption. One bit is a task-specific retained *decision statistic*, not full actor/session/provenance state, general learning, long-term memory necessity or improvement relative to recent FIFO. Neither observed groups nor matching chosen outcomes identify an alternative action payoff. Original formal/physics authority and JCO outcome remain unchanged.

Three independent native Dot source reviewers concur: exact previous close audited full histories but not this current-cut sufficiency; P0 d9e6f14 projection/broker is incompatible (own axial W7, real DB authority), never import/reopen or infer ACK. Strong counterargument: query can be computed from current marker alone; two-pair recent window sufficient by source algebra, so no long-memory claim. No generic trace viewer, no extra test matrix, no new data/seed, no automatic adoption. Gemini unavailable on cloud (NO-REVIEW).

One new retrospective deterministic audit only after remote prereg+freeze and static review. Existing cloud read-only isolated CPU boundary helper reused exactly from c290605. New project-free preflight and one stdlib-only read-only audit; 1 CPU, single worker AS<=512MiB, no child/socket/dump, outer 25s hard kill, combined log <=512KiB, total retained new logs+metadata <=1MiB; raw input read-only exact hash, no project import or simulation, no external transfer by worker. If boundary or hash/parse fails, retain outcome, no retry. Report actual output, independent raw review and close; backup required artifacts on this branch only, main unchanged.

## Frozen invocation (same single-process cloud boundary as prior verified check)

Runner uses prior unchanged boundary helper SHA256 6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1. Two input originals, previously backed up and now separately hydrated only after frozen source publication, never copied into this new branch. Preflight appends --preflight, reads neither original. Verify source checkout clean/exact and originals size/hash outside before mount; worker repeats hash validation. One preflight and one actual audit only, merged logs in new private directory. Source, runtime and input mount read-only, private authentication workspace not visible; same CPU/resource restrictions, no project import or physical run. Static AST parsed; record sizes b/e/d/c/r/W = 3/27/14/244/252/24. Two decision cuts lengths 8/10 W24 packets (192/240B), original equal-history negative is through C5 264B, not a decision input.

```sh
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
# INPUT is the separately verified directory with only trace.bin and result.json.
timeout -s KILL 25s prlimit --fsize=524288:524288 --core=0:0 -- \
  bwrap --unshare-pid --die-with-parent --clearenv \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
    --ro-bind "$runtime" "$runtime" --ro-bind "$PWD" /src \
    --ro-bind "$INPUT" /inputs --dev /dev --proc /proc --chdir /src \
    --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
    --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
    /usr/bin/taskset -c 0 /usr/bin/prlimit --as=536870912:536870912 \
      --nproc=0:0 --core=0:0 --fsize=524288:524288 -- \
      "$runtime/bin/python3.12" -I -B /src/research/i1_jco_memory_cut/audit.py
```
