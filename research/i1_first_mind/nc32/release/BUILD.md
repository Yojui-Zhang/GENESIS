# Portable source build

The package's source-only tree contains the exact allowlisted repository files under `source/research/`. The release's normal user path needs no experiment fixture, teacher, answers, Python, GPU, model weights, database or network. A prebuilt executable when included is a convenience for its actual build platform, not a claim of binary compatibility across distributions.

The supported research platform is Linux x86-64 with Bash, C++17-capable g++, standard libstdc++, POSIX filesystem APIs, OpenSSL libcrypto and development headers. Use a host where the prerequisites already exist; this release does not install system software or change services. Build from the release root:

```bash
bash ./build.sh
```

This invokes g++ `-std=c++17 -Wall -Wextra -Werror -O2` with exact source files: existing native `individual.cpp`, `checkpoint.cpp`, `teaching.cpp`, NC18 curiosity, NC19 autobiography/self model, NC20 activity, evidence source/actor/NC16 inquiry, unchanged NC31 controller helper, and NC32 controller/checkpoint/runtime/main; links `-lcrypto`, writes `bin/genesis_mind`. `build.sh` requires a clean or explicitly chosen package build directory; it does not run the binary. The root release assembler provides hashes for actual compiled binary/source files; verify package manifest before running.

If rebuilding from the original GENESIS repository, preserve the actual relative tree described above and use the same file list. No research input/output is required. Build failure is reported rather than silently falling back to another implementation. Only the measured Linux build in this research batch is evidenced; macOS, Windows, ARM and other ABI/library versions remain unverified.
