# RD01 source freeze — NOT RUN

Pre-registration: 00080969a8777e59d8197e35e2445752bc140587; source manifest below. Exact RLC01 raw input: 128091 bytes, SHA256 4e6b5aa92ea6e64b57b87e6fe1e1637abbf0df200c7a9b24d592b07967a62cb4, read-only copy from original published commit 758ed9f1c6cc9d768658174a42e28381eb090d9b. Do not include that raw file in this branch.

Three separate reviews: implementation cloud task AST-only/bash-n PASS; independent Dot source semantics/denominator/future-data review FREEZE PASS; independent Dot isolation/cost/exit review FREEZE PASS conditioned on bounded outer invocation. Root inspected source and RLC01 event order separately. Candidate narrow pinned receipt validation, not general checkpoint restore. No candidate import or run at review.

After remote freeze verification, central launches precisely once with private empty 0700 OUT and exact 0400 input, verify manifest and original digest first: `taskset -c 0 timeout -s KILL 25s prlimit --core=0:0 --fsize=524288:524288 -- bash research/rd01/run_batch.sh "$INPUT" "$OUT"`. Central retains exact exit, outer timing and receipts, input remains read-only and outside source. No rerun; failure/unknown/incomplete retained. No new physical steps, no native authority.
