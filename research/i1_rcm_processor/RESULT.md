# A1-S one-shot environment outcome — NOT EXECUTED / NOT PASS

2026-12-30 11:09 Taipei. Owner approved exact A1-S at 11:02. Source freeze `e07e960fc34a67f81b9d54748a53a687e8af5684`, verified remotely before any qualification. Main remained `457beea838c33975fde96de752dfb9693c8d16e6`.

The sole authorized compile-phase launcher invocation used the frozen external taskset/prlimit/timeout command in README. It exited **125**, wall 0.396202051 s (execution tool). The inner abstract-free guard preflight returned exit 0, emitted its exact expected marker (PID1, CPU0, AS96MiB, source/root readonly, socket/pair/fork EPERM, no inherited extra fd), and produced no stderr; inner wall 0.282314376 s, partial wait4 CPU 0.021125 s / maxRSS 48000 KiB (not aggregate). Its exported 128B BPF denies socket, socketpair, clone, fork, vfork, execveat, io_uring_setup and clone3 (x86_64; architecture mismatch kill). But the outer process observation reported **2 processes**, below the frozen minimum of 3, so the qualification gate refused to proceed (`RuntimeError: preflight evidence incomplete`). This is a guard-evidence failure, not an actual violation of 480 MiB bound, nor evidence it was fully established. Process visibility/topology may differ from ordinary upstream bwrap; no relaxation or retry was done.

- No cc1plus, assembler, linker or A1-S verification executable invoked. No source experiment, 0 accepted updates and 0 verified fixture rows; the six fixed sequences/41 planned rows remain **UNVERIFIED**.
- No candidate.s, candidate.o, candidate.bin, COMPILE_READY.json or ACTUAL_ONCE exists. One-shot attempt stopped at the preregistered environmental gate even though no scientific fixture started.
- Original files + directory + outer log: 7,656 logical bytes, 20,480 allocated bytes measured immediately after the failed attempt, below 8 MiB; no discarded or repacked original. Actual scratch no native world/solver, DB/IPC traffic, GPU, training or new dataset.

| Original | SHA256 |
|---|---|
| compile-launch.txt | 284130af199cf3449df77ae5859ad8658612da0f765294426de9482f62fdd552 |
| originals/preexec.bpf | 06a3b5a7af5133cee056939b91995124e3bb58b1ed13959783ff455ea36399be |
| originals/preflight.json | 41ea10055a34d5c442629d6ad7fd86e2c25b0024ae0f0bca5d1f91c49852dc03 |
| originals/preflight.stderr (empty) | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 |
| originals/preflight.stdout | c0d590d375ff099d607c678c4a4c1100454d93874b2698f2f261f3fcd0aa9cf6 |

No claim of processor correctness or learned autonomous memory, and no formal First Mind/First Genesis or HOLD change. Preserve source freeze and all originals, independently review the precise environment discrepancy and only plan a distinct future lawful activity. A2 and A3 remain not admitted.
