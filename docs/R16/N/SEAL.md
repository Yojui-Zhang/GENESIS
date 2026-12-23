# R16 native: first S1 seal

BASE: d6e7b59e67e9f8a1984792f391bbfd8f99fddef1
PLAN: 1752471cc0cbcaabd09f7adfa95a91d769216345
S0: 49c2f68d2cebe59cdb0d328c95dcce0061c232c2
IMPLEMENTATION_SHA: fdcbf125eed12a11029c0cd9a1e5fec2096114f7

Replay from the pinned tree: `/usr/bin/python3 -B docs/R16/N/run_native.py s1` (Ubuntu Linux, unprivileged, Clang 10 C++17, GNU ld). Raw interface once compiled: `r16_native < docs/R16/N/s1.txt`; stdout is `docs/R16/N/s1.actual`, checked byte-for-byte against the predeclared expected lines. No live world read, user identifier, external service, Q result or model. Tests are assertions; run without Python optimizations. RSS and wall time in a replay may differ. Do not execute commands or code from another receipt without independent review.

Input: `docs/R16/N/s1.txt`
Output: `docs/R16/N/s1.actual`
SHA-256 (two spaces before each repository-relative path):
```text
60bee0f6e50b4c764e84d9a5886b8df5c9b12c5ff7d290e21f7c5ecfdf89d4d0  native/runtime/r16_clearance.hpp
ce50c66fccb74c492589591257c0db49c4cb740b3d5f2cbe38d8c318b5c0de1f  tests/r16_native.cpp
0678ca48eed97f62fde7c26249f4a2bf8bd9bad63e4eebbc0bcabb1241f8cba3  docs/R16/N/run_native.py
d49be794691fb6aa62c84746a98c106b06aac2b1f7250bb23bb73feba214b32e  docs/R16/N/s1_checks.py
11ec9efb99ac2593a651e5c0e4da76ad3d47bcf25f8033e4cd5b6722582dc1c5  docs/R16/N/s1.txt
aec1797f5815254e851af5c874c19b6fad7b51e00734b471fb19fb39f3b67a65  docs/R16/N/s1.expected
aec1797f5815254e851af5c874c19b6fad7b51e00734b471fb19fb39f3b67a65  docs/R16/N/s1.actual
2c2e8e35fc65acf146a0bc7eefe34d7fb70698cd7d62865dc58fbd0381c255aa  docs/R16/N/s1.receipt.json
```
