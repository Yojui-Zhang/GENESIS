# NC17-01 private individual identity and ordinary local checkpoint

An individual begins blank with an explicit owner-local ID (A/B/test, no identity inference from phrase), zero confirmed experience sequence, no evidence, no goal or bindings. The private logical count includes session object, bounded owned strings, binding/experience records and actual NC15 actor logical payload without double-counting the embedded actor header. It is not transient allocation/RSS. Confirmed `remember` appends one nonempty operation/outcome and bounded detail, one monotone sequence; cap 32 experiences and 32KiB private; no silent eviction. Pending effects cannot be recorded as confirmed. The functional lane is responsible for transactional candidate changes and actual effect confirmation before calling it.

## Checkpoint schema 1

Fixed ordinary filenames `A.fm17`, `B.fm17`, or `test.fm17` only inside the coordinator-supplied existing directory. 48-byte header: eight bytes `FM17CP1\n`, little-endian uint32 schema=1, little-endian uint32 body length and raw 32-byte SHA256 of body (existing OpenSSL). Body is explicit ordered little-endian bounded data, never pointer/object layout; strings prefixed uint32 UTF-8 byte length, flags one byte 0/1. Order:

1. Identity, experience sequence, evidence order, pending flag (must be zero).
2. Up to12 exact phrase/op bindings.
3. Up to32 ordered confirmed records (sequence,operation,outcome,detail).
4. Up to32 exact previously observed verified evidence records with all NC15 fields, first observation order and eligibility. Only known fixed source path/revision/digest pins allowed; no duplicate acquisition or skipped order.
5. Active or retained goal scope/key/budget/used and last reason.

Validate file length/header/hash/schema/identity before decode; validate caps, scalar UTF-8, exact unique phrases, enum, chronological experience/evidence, source pin and scope, known goal/budget/flags and private logical bound; reject extra bytes. Only return the completed valid candidate. Rehydrate the same NC15 actor via `Actor::learn` and stored actual original records in original acquisition order; no source reread, evaluator/log read, automatic action or pending effect replay. Goal-used and budget are restored, not reinitialized. A corrupt/truncated/wrong-identity/pending checkpoint is rejected. SHA-256 checks accidental integrity, not authentication against a writer able to recompute the digest.

Save validates and encodes all bytes before filesystem activity, creates a unique regular temporary file in the same trusted directory via mkstemp (0600), writes and fsyncs it, closes, then atomically renames to the exact identity filename. Before rename every error leaves any existing target intact and removes temporary file. Final file cap 64KiB. Load checks regular file, O_NOFOLLOW and bounded size, reads exact bytes and detects trailing/changed length; no arbitrary runtime path selection from phrase/goal. This is one local trusted-writer atomic checkpoint, not a database, multiwriter CAS or power-loss guarantee. No source, formal architecture, main or authorization changes.

Status: author-only; no compiler, runtime, teaching fixture, checkpoint operation or experiment invoked by this lane. Link with already available system `-lcrypto` in shared actual runner.
