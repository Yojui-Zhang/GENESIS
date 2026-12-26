# WRM01 host invocation (frozen source; do not run before approval)
The supervisor is a trusted, externally launched host shell. From root of the
fresh sparse stage checkout, with an existing empty private output directory
outside it and source manifest verified, invoke once:

```bash
timeout -s KILL 25s prlimit --fsize=524288:524288 --core=0:0 -- \
  bash research/i1_world_restart_memory/run_batch.sh "$OUT"
```

Record the exact private output path and outer launch/exit status independently;
if timeout kills the shell, absence of the final complete line and missing exit
markers is INCOMPLETE, not proof of actor failure. Preserve all extant originals;
no retry. This single cap includes the one preflight, producer, extraction, new
consumer and host close. Host parser uses only standard library; the consumer
mount is exact checkpoint data read-only, never prior environment/process state,
logs, raw source data or output directory. Use the same bounded bwrap worker as
previous cloud tests. All actor/project work occurs inside that worker.

Output: execution.txt, preflight.log, producer.log, checkpoint.json, transfer.json,
consumer.log. The host records separately waited exits and custody metadata.
Per-file size cap is not a host quota; bounded stage output, small fixed preflight
and logs, and final byte accounting limit the listed originals. A partial batch
remains an incomplete result. No formal persistence, security or authority claim.
