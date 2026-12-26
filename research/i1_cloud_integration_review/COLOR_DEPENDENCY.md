# Cloud passive inspection · dependency admission (prospective)

Parent efce1712fa812ae0babbef42cdd14c3fba4da9ce (unchanged four operator-range checks); protected main fcbde6610abfccebcaf9d721c39286f4e956f990. Candidate branch dot/cloud-passive-color-dependency-01. This is an isolated engineering dependency check, not algorithm adoption or a formal sensor, renderer-quality upgrade, world effect, private receipt, P1/J2/DB/IPC admission, or First Mind acceptance. No existing HOLD or architecture change.

## Decision and reverse reviews

Cloud already has NumPy, Pydantic, Pillow; PyTorch and pytest are absent. Static import audit: render.py imports two pure NumPy color conversions from materials.py, which eagerly loads torch and neural model definitions. The exact existing hit body does not use those colors. Package initializers empty; contracts/geometry/mesh/SDF/autonomy/schema, appearance (io imports torch only inside save_checkpoint), shading and tonemap do not eagerly import torch. No need to install torch or extract/duplicate ray geometry.

Three independent Dot source reviews favor the minimal shared *color* move: move exactly srgb_to_linear and linear_to_srgb, including signatures and bodies, into genesis_lite/color.py; import/re-export from both existing modules, so function calls and both import paths remain. Do not modify ReferenceRenderer.hit/render bodies, passive_range.py, test_passive_range.py, geometry, thresholds, fixtures or any authority docs. Lazy import removes the old render module names; another ray helper needlessly changes an already shared geometry path. Reexports preserve names, not absolute reflection/pickle metadata or eager material side effects; materials still requires torch. Full pixel equivalence, actual full renderer, full materials import and old ecosystem reflection remain unverified. Gemini CLI unavailable on current cloud; NO-REVIEW.

## Prospective gates

Before execution: push this preregistration, then exact source+runner freeze and confirm remote/main; static comparison of original function definitions and unchanged renderer method bodies, unchanged four checks, three intended source file changes only. Existing checks remain the sole behavioral panel: off-beam contrast, first/occluded hit, yaw and immutable snapshot, unsupported/missing/overbound UNKNOWN. Additionally verify render aliases refer to the two leaf functions and torch does not enter sys.modules; no import of materials or actual render() call. No actual motion, solver, native mesh call, external source, GPU, or new learning experiment.

One attempt only if the environment gate is met: preflight OS read-only/PID separation and a non-privileged process-local socket/process-deny filter before importing project code, no new system settings, install or network. Initial harmless bwrap unshare-all probe returned permission denied during loopback setup; a separate read-only/PID-only probe succeeded. Network must be denied independently inside the test process; do not relax or retry prohibited namespace setup. Run from exact frozen checkout with bytecode disabled, one CPU/BLAS thread, address space <=512 MiB (stronger single-process bound on RSS), no core dumps, outer <=30 s, merged stdout/stderr capped <=512 KiB with total retained metadata + output <=1 MiB. No runtime path writes beyond scoped log; no fork/exec/socket; fail closed at preflight/limits. Record command, limits, exit, peak RSS, elapsed, expected count, raw log hash and exceptions. No second attempt, silent fallback or tuning. Read-only static review can finish if the runtime boundary remains unverified; report NOT RUN rather than fake a pass.

Passing permits only the existing operator-side four synthetic checks and demonstrates lightweight imports, not full renderer parity or cognition. Keep negatives and unknowns. If this does not close a practical observation contract gap, stop rather than grow infrastructure.

## Frozen invocation

On this cloud, Python 3.12.16 under /opt/codex/runtimes/codex-primary-runtime/dependencies/python, allowed CPUs 0–8, nonroot uid1000/no capabilities. Use a non-project import preflight with the exact runner and append `--preflight` to the command; only after that returns 0, execute the same command without that flag once. The isolated root mounts only the runtime, libraries, source read-only and minimal proc/dev, no host workspace/auth directory; environment cleared. The worker applies no-dump and libseccomp process/socket deny before project imports. These are test-process limits, not a claim of whole-host or P1 crash-output custody.

```sh
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
# From the frozen sparse worktree. Redirect combined output to one new private log.
timeout -s KILL 25s prlimit --fsize=524288:524288 --core=0:0 -- \
  bwrap --unshare-pid --die-with-parent --clearenv \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
    --ro-bind "$runtime" "$runtime" --ro-bind "$PWD" /src \
    --dev /dev --proc /proc --chdir /src \
    --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 \
    --setenv MKL_NUM_THREADS 1 --setenv NUMEXPR_NUM_THREADS 1 \
    /usr/bin/taskset -c 0 /usr/bin/prlimit --as=536870912:536870912 \
      --nproc=0:0 --core=0:0 --fsize=524288:524288 -- \
      "$runtime/bin/python3.12" -I -B /src/research/i1_cloud_integration_review/run_passive_check.py
```

Static check: two identical FunctionDef ASTs; all remaining material AST nodes identical except re-export, renderer file byte-for-byte identical except import line, existing fixtures and inspection byte-for-byte unchanged. Runner AST parses; no test/import performed at freeze. If preflight fails no behavioral run.
