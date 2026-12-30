# NC15 source admission (primary v4.0, source-only)

Exact historical Git originals, no generated evidence. The source-specific parser is not a natural-language model. It identifies only the two documented clause styles, parses version and explicit predecessor from the acquired raw text, and separates formal architecture from actual planning authority.

## Pinned sources
The static source projection verifies the fixed path's regular Git blob, exact byte size and SHA-256 and three adjacent Git ancestor relations before writing the five originals. No expected claim values are in the identity table.

| ID | Revision | Git blob | SHA-256 | Bytes |
|---|---|---|---|---:|
| AL12 | 85942a6b5da4277f279688750b3c57ec00accc86 | c06f1a607037a27363c9356763783883297432c6 | 8171f9d001eba376de9dd29fc6919411c5c82721b1f78019912607fec92928f6 | 22949 |
| AL13 | 5e5b5ce5a9ae1b7d5716578bbb256d53c4206320 | 36fa1b894abccc3dea55cef6bd6af392341d764e | 7ae151fa90f28b9b64c30a5b3e84d34132075f08335fbad8321bc6ad06b675c3 | 29862 |
| AL13C | a1583544cc963d719d1c5c9cf467efc3ef05c8b7 | c8195c73084c9ae2509f10c44ee80375a057b5a6 | 5eca76393d887cd99313cf0193c4f0d3be80c0155b1e2cac8350d96c3cc73b2f | 38183 |
| AL14 | 84bdae1c01d192e359b5934386b651e1001d9bbe | 724ded5fb25d997d5715f7dd21f6294b0e9f19b5 | b71b2e4f6da7758fb931d7586154b64c57c6afa39dab4a0be3add00621c5259d | 40129 |
| PLAN14 | 84bdae1c01d192e359b5934386b651e1001d9bbe | bf1f5d0ea96dc417add1b29e7bd12e2c0b2483ac | 28331df7f7c6a3ab370068d51eb5a0afdf31f76077df4f99953ab2a6349c6ecb | 8311 |

AL12–AL14 refer to `docs/ARCHITECTURE_LOCK.md`; PLAN14 refers to `PROJECT_PLAN.md`. The three ancestor checks AL12→AL13→AL13C→AL14 passed. These are historical snapshots, not claims about any unacquired version or today's formal project state. Preserve all raw bytes in `sources/` (139,434 total). Source projection reproduction, in a fresh empty directory only:

```sh
mkdir /some/empty/source-directory
python3 project_sources.py /some/empty/source-directory
```

## Scope and actual transitions

- Architecture, formal mainline: each L3 states its version, owner approval and explicit supersession; L5 identifies the unique architecture authority. AL12 L7 states world core and G2 co-evolution; AL13 L7 declares option G and L3 explicitly supersedes AL-1.2; AL14 L7 declares option I and L3 explicitly supersedes AL-1.3. Thus two genuine changes are traceable.
- AL13C is a different exact source revision, same formal AL-1.3 version, same L3 and same L7. It gives corroboration, not a third transition or a same-version conflict. No conflicting claim was fabricated.
- PLAN14 L5 says the architecture controls the contract and formal upgrades while the plan controls execution order, receipts and stop-loss. L9 heads the schedule; L14 explicitly specifies the ordered First Mind research segments M, C and R. The date is in L3. This is a real planning-scope claim, not an additional architecture vote or architecture revision. It has no explicit supersession. No current work assignment is inferred from that historical schedule.

## Acquisition boundary

`acquire(directory,id,observed_order)` accepts only one named bundle from a trusted directory, rejects unknown IDs or bad order/shape/length/digest, rehashes all actual raw bytes with existing system OpenSSL SHA256 (one function; link `source.cpp` with `-lcrypto`; no new dependency installation). It then extracts its own authority and claim from the pinned clauses, including full actual evidence line, formal version or plan date, any explicit predecessor, source path, Git revision, raw digest, and caller acquisition order. It neither loads nor parses another source before that source is acquired. The actor receives records, not source paths as a general filesystem interface.

Claim scopes/keys are `architecture/mainline` and `research_plan/first_mind_sequence`. The source parser's joint architecture clause normalizes to WORLD_CORE_G2, option clauses parse their single uppercase option token, and the plan parser extracts three uppercase segment symbols separated by the authored arrows. These are fixed source-specific syntax mappings, not a source ID→truth table. Unsupported or malformed source grammar fails closed. No true unsuperseded same-scope counterclaim is in these five originals; contrast cases for such a conflict cannot be claimed from them.

**Status:** static source projection/ancestor/byte verification completed 5/5 and 3/3, respectively. The runtime parser, actor and CLI remain uncompiled/unexecuted by this lane.
