# Project decisions

Record consequential design and research-method choices here. Detailed current rules belong in their existing specification; implementation progress belongs in [PROJECT_STATE.md](PROJECT_STATE.md).

Each entry records the date, status, choice, reason, consequences and source. Status is **proposed**, **accepted**, **implemented** or **superseded**. Acceptance does not imply deployment. For a reversal, add an entry and link it from the superseded one. Do not copy participant-level adjudications, private evidence or conversation transcripts here.

Initial entries were recorded on 2026-11-07 UTC; later entries carry their own dates. Where an older decision's original date was not established, that is stated rather than reconstructed.

## Raw preparation: reject schema drift and bound historical compatibility

- **Date/status:** 2026-12-01; implemented in a local source candidate only.
- **Choice:** Offer opt-in raw preparation through the existing CLI, separate from live merged ingestion. Require complete consumed ImportIds for each reviewed role/wave/layout, permitting blank answers but refusing missing fields and unknown questions. Validate original normal-paper wave cells before missing-value coercion: Y remains T1, N/blank remain T0, other values require review.
- **Reason:** A changed source schema must not silently become analytical missingness or a different wave. An archive checksum authenticates bytes but cannot expand a previously approved coding exception.
- **Authority boundary:** The revised T0 compatibility lane requires the existing private replay handoff and an independently supplied accepted digest. Its pinned evidence, original archive, exact seven-response set and unchanged full response versions govern historical code 5. Future responses use the separately approved code 6; source manifests cannot select additional exceptions. No approval ledger or participant identifier is added to public source.
- **Consequences:** Preparation does not prove or alter native identity/date-version, correction, review or exclusion continuity. These remain existing 2.1.2 admission prerequisites. No rehearsal runner, export/recovery change, live activation or deployment is included.
- **Sources:** [Raw preparation runbook](STAGES.md#選用原始資料準備), `study2/raw_intake.py`, and synthetic CLI tests in `tests/test_raw_intake.py`.

## D001: Separate source, aggregate deployment and local research

- **Date/status:** Reaffirmed by the project owner on 2026-11-07; accepted.
- **Choice:** Maintain pipeline code, generic decision logic and algorithms in the public `anti-bullying-project` repository. Generate approved aggregate dashboard snapshots into the private `study2-dashboard-deployment` repository, then deploy that application to Vercel.
- **Reason:** Source changes should be reviewable and reusable without publishing research records. A code update and a research-data deployment have different consequences.
- **Consequences:** Raw data, databases, individual adjudications, local bindings and secrets remain private local assets. Public commit/push, snapshot creation, private commit/push and Vercel deployment are separately recorded stages.
- **Sources:** Project-owner workflow clarification; [repository boundary](REPOSITORY.md). The private deployment README/manifest records the actual snapshot, not this log.

## D002: Consolidate into one maintained package and client

- **Date/status:** Accepted on 2026-11-07; implemented and adopted locally on 2026-11-09. Remote publication remains separate.
- **Choice:** Both `python -m study2` and the installed `study2` command use one public entry point. Native processing stays in `study2`; presentation-specific behavior has an explicit package boundary and one readable final client source. Machine paths and historical trust bindings come from private configuration.
- **Reason:** The code review found a CLI route that bypassed current coordination and an exporter that replaced its apparent client source with a frozen bundle. Parallel implementations made changes hard to reproduce and maintain.
- **Consequences:** Preserve historical records and compatibility without copying older matching/storage modules into the exporter. Reuse existing controls and focused regression tests; avoid another wrapper or approval system. Consolidation alone does not activate the package. The five separately authorized review findings were resolved in the subsequent source follow-up; see [current verification](PROJECT_STATE.md#robustness-follow-up).
- **Sources:** [entry point](../study2/entrypoint.py), [presentation boundary](presentation-boundary.md), [package-native helpers](portable-update-helpers.md), and the private code review.

## D003: Keep child pairing separate from adult continuity

- **Date/status:** Existing implemented design, recorded on 2026-11-07. Original acceptance date was not reconstructed; the consolidated package was adopted locally on 2026-11-09.
- **Choice:** The selected-child dashboard B/D view pairs the already selected parent T0/T1 responses for the same child, even when responding adults differ. Adult continuity remains explicit evidence for those exact responses. Paired parent PHQ requires confirmed same-adult continuity; per-wave PHQ remains available.
- **Reason:** A shared child and a shared responding adult answer different research questions. One must not be inferred from the other.
- **Consequences:** Native/historical same-adult BD outputs retain their meaning. New native runs can explicitly select the already-supported same-child policy; absent that setting, the legacy behavior and rule vector remain unchanged. A selected-child dashboard projection is labelled and does not rewrite a frozen scientific release. Excluding a selected response removes its pair without selecting a substitute.
- **Sources:** [matching and projection definitions](MATCHING_RULES.md), [selected-parent pairing](../study2/bd_pairing.py), [presentation boundary](presentation-boundary.md), and the verified private update guide.

## D004: Carry decisions only within their supported scope

- **Date/status:** Existing implemented design, recorded on 2026-11-07. Original acceptance date was not reconstructed; the consolidated package was adopted locally on 2026-11-09.
- **Choice:** Preserve decision intent with its subjects, relevant evidence and supported boundaries. Apply it to a later release only when the existing continuity and scope requirements are met. Changed evidence, missing subjects or unsupported comparisons stay held.
- **Reason:** Release-specific group IDs alone do not express what was decided. An earlier answer must neither disappear merely because grouping changed nor silently authorize newly added relationships.
- **Consequences:** Retain earlier decisions, exclusions, closures and review history. New parent edges do not inherit an old closure. Administrative carry-forward does not write a new identity decision, and activation can retain unresolved holds. The 2026-11-08 source follow-up removes a held intent from active workload only when its complete original subject scope is excluded; incomplete scope remains held. Undo migration resolves the original acceptance through immutable, hash-verified restoration links rather than treating the undo event as new acceptance.
- **Sources:** [decision intent implementation](../study2/group_decision_intents.py), [review presentation](../study2/group_intent_review.py), and the verified private update guide.

## D005: Reuse completed work across explicit update stages

- **Date/status:** Existing operational design, recorded on 2026-11-07; accepted and used by the prior local update. Original acceptance date was not reconstructed.
- **Choice:** Keep input preparation, native matching, review preparation, coordinated activation/recovery and dashboard rendering distinct. Use parameterized helpers and the existing native controls rather than a new release-specific script. The normal dashboard CLI defaults to exclusions ON.
- **Reason:** A presentation change or interrupted tool connection does not inherently invalidate a completed scientific run. Clear stage outcomes support recovery without redundant computation or extra layers of checks.
- **Consequences:** Inspect durable outcomes before retrying; reuse unchanged valid evidence. Prepare a fresh artifact only when its inputs or behavior require it. An unresolved research hold is not automatically a reason to rerun matching or invent an answer. Record tests and limits for the actual changed scope.
- **Sources:** [portable workflow](PORTABLE_WORKFLOW.md), [helper contracts](portable-update-helpers.md), [presentation defaults](presentation-boundary.md), and the private data-update guide.

## D006: Keep a small, versioned project record

- **Date/status:** Accepted and documented on 2026-11-07.
- **Choice:** Use [PROJECT_STATE.md](PROJECT_STATE.md) for current development status, this file for consequential choices, and [AGENTS.md](../AGENTS.md) as the read-first pointer. Reuse the private local guide and deployment manifest for operational details.
- **Reason:** Development must remain consistent when conversation context is unavailable. Existing detailed guides need a clear entry point and an explicit current milestone.
- **Consequences:** The developer doing the work maintains the affected record at meaningful checkpoints. Git supplies code history; native stores/evidence supply research history. This adds documentation, not a parallel task tracker, new approval gate or new test framework.
- **Sources:** Project-owner request and approval; [record ownership and current milestone](PROJECT_STATE.md).

## D007: Keep byte-based checkpoints on DELETE-mode SQLite

- **Date/status:** Implemented on 2026-11-08 as part of the authorized robustness fixes; included in local adoption on 2026-11-09.
- **Choice:** Refuse checkpoint creation or reuse when either native database uses a journal mode other than DELETE. Check the mode inside the existing held read transaction before hashing main-file bytes. Do not change live modes or delete SQLite sidecars automatically.
- **Reason:** Checkpoint reuse is keyed to main-file bytes. WAL may contain committed changes without changing those bytes; supporting it correctly would require a different snapshot/reuse contract. An explicit restriction fits the existing local checkpoint design without another storage abstraction.
- **Consequences:** A refused attempt preserves the previous checkpoint and live data. An operator must plan any journal-mode maintenance separately. Synthetic regressions cover main/review databases, forced/non-forced saves, and an existing checkpoint with newer committed WAL data. This is not a claim of WAL support or live activation compatibility.
- **Sources:** [checkpoint implementation](../study2/checkpoints.py), [checkpoint regressions](../tests/test_checkpoints.py), [recovery contract](PORTABLE_WORKFLOW.md#recovery), and the independently reviewed robustness follow-up.

## D008: Separate exact historical reads from current write authority

- **Date/status:** Integrated on 2026-11-09 with OLD-only transition admission; source review found no blocker. Synthetic verification and the separately completed local adoption are recorded in project state. Remote publication remains separate.
- **Choice:** Extend the existing startup-pinned compatibility profile with an optional exact administrative historical-read contract. It pins the unchanged workload and accepted scope, the current reader implementation and rules, and original source/evidence bytes through an independently pinned recovery manifest and explicit relocation mapping. Existing profiles remain valid without this optional contract.
- **Reason:** Relocating and reading an accepted historical workload must not turn its old source certificate into authority for new writes. Reuse the existing canonical-case and native closure checks, preserving original signed paths and identities.
- **Consequences:** Shared validators remain strict by default. Runtime information, control capture, protected dashboard validation and static snapshot export opt into an exact configured read contract. Preparation and coordinated transition may authenticate only their actual OLD tuple through that contract. Any workload, publication, control, evidence, history or reader drift fails; no new holds, closures or workloads are derived. Policy rules and snapshot verification remain mandatory. The optional profile is separate read authority requiring its own exact review; earlier acceptance does not approve it. A genuinely different TARGET requires a separately accepted current-source administrative scope, fresh bundle/proposal and independently reviewed publication tuple. The retained historical scope is not rewritten or promoted into write authority. Recovery chooses OLD or TARGET by actual SQLite publication; only OLD can use historical admission. Default run and scheduled update routes stay strict.
- **Sources:** [administrative validator](../study2/administrative_carry_current.py), [compatibility profile](../study2/compatibility_profiles.py), [historical-read regressions](../tests/test_administrative_historical_read.py), and [read contract](PORTABLE_WORKFLOW.md#exact-administrative-historical-reads).


## D009: Stream tracking and reuse authenticated backup integrity

- **Date/status:** Implemented and adopted locally on 2026-11-09; source publication and remote deployment remain separate.
- **Choice:** Preserve the existing tracking JSON/hash contract while streaming table rows for revision checks, backup output and pre-commit comparisons. Compare against a pinned pre-write SQLite reader and close it before commit. Share successful backup integrity results only within one coordinated operation, authenticating current bytes on every use.
- **Reason:** Repeated full SQLite integrity scans and multiple materialized tracking histories added avoidable publication cost without changing the scientific result.
- **Consequences:** Keep both journal-retirement verification boundaries and all mutable tuple, source, manifest, ownership and archive checks. Final tracking validation is retained because its expected history depends on a fresh publication read, even when tracking rows use a pinned snapshot. No persistent cache, metadata-only identity, changed approval authority or scientific rerun is introduced. Independent operations start fresh. Legacy recovery still parses saved tracking JSON, so the entire publication path is not claimed to use bounded memory. Source changes still require fresh applicable runtime bindings before activation. The local source-only adoption preserved unchanged scoped authority, original scientific provenance and historical recovery evidence; it did not use the different-release migration path or rerun science. The deployed committed archive is an artifact of the maintained Git source, not another implementation.
- **Sources:** [tracking streams](../study2/dyad_operator.py), [backup verification](../study2/store.py), [coordinated update](../study2/coordinated_update.py), and their focused synthetic regressions.


## D010: One current recovery master without erasing decision evidence

- **Date/status:** Implemented and activated locally on 2026-11-10; historical retirement and source publication remain separate.
- **Choice:** Offer opt-in lean `single_master` checkpoint retention. Use the
  existing checkpoint, shared immutable bytes and administrative ledger. Keep the
  predecessor through verified replacement, not as a permanent second master.
  Allow a detached destination through the same builder and restore proof so
  preparation cannot implicitly activate the candidate or repair live state.
- **Reason:** Obsolete full runtime/database copies need not remain active
  dependencies merely because earlier implementations required them.
- **Consequences:** No automatic historical deletion. Current decision evidence,
  stable identifiers and private source inputs remain core state. Existing
  ledger history, permanent-ID anchors and append-only review events must
  validate before promotion; a missing review workspace cannot replace an
  existing review-bearing master. Coordinated journals retain
  their owned backup tuple until native retirement. Unique historical evidence
  still requires separate review before removal. This extends D002/D005 without
  weakening accepted research scope or rewriting original decisions.
- **Sources:** [checkpoint implementation](../study2/checkpoints.py),
  [retention policy](../study2/lean_recovery.py),
  [administrative recovery](../study2/dyad_operator.py) and
  [recovery contract](PORTABLE_WORKFLOW.md#one-current-recovery-master).

## D011 Emit empty descriptive slices without value preparation

**Implemented** in candidate. Reviewed 2026-12-12. [Source](../study2/descriptives.py).

Recorded on 2026-12-01 for an isolated source candidate. An empty wave or
subgroup with unambiguous columns can emit the existing dictionary rows,
zero counts, empty missing reasons and null estimates directly. The
populated path retains its normalization and input order. This uses no
cross-scope or cross-export cache. Export validation and the native
paired-adult PHQ checks retain their existing boundaries.

Static paired detail requests the summary table from native exploration.
Its formal-slot and paired-result validations apply before the summary is
accepted. Dedicated distribution and transition exports still request their
complete tables.

[Implementation](../study2/descriptives.py) and [focused regression](../tests/test_static_export.py).

## D012 Version the recovery verifier and share checks across reviewed publication

**Implemented** in candidate. Reviewed 2026-12-12. [Source](../study2/recovery_verifier.py).

Recorded on 2026-12-01 for the isolated candidate. Backup authentication and
integrity checking have their own implementation so a verifier-only repair can
retain a versioned run's scientific identity. Fresh independent review still
binds the full current runtime and publication tuple. This extends D009 by
sharing successful verification between publication and retirement when both
use the same authenticated backup bytes in a single operation. Legacy runs
keep their original fingerprints and the final checkpoint keeps its restore
proof. See the [portable workflow](PORTABLE_WORKFLOW.md#versioned-recovery-and-combined-reviewed-publication).

## D013 Reuse typed hashes within one dashboard export

**Implemented** in candidate. Reviewed 2026-12-12. [Source](../study2/manual_exclusion_export.py).

The static and local draft exporters reuse native typed hashes only when a
fresh, ordered UTF-8 JSON key matches the last successfully hashed content for
the same aggregate. The export retains at most 256 MiB of keys and releases
them on exit, including after failure. Unsupported values and oversized keys
use the original typed hash. Normalization, validation, source and file checks
keep their existing behavior. See [generation cost](STATIC_RESEARCHER_DASHBOARD.md#generation-cost).

## D014 Stream dashboard typed hashes

**Implemented** in candidate. Reviewed 2026-12-12. [Source](../study2/presentation/streaming_hash.py).

The static and local draft exporters feed their existing typed hash format
into SHA-256 in bounded scalar batches. Both hash paths share the same type,
number, string, and object-order encoding rules. A cache miss and an export
without a cache use the streaming path. The cache still retains exact JSON
keys within its existing limit. Analytical hashes, payload bytes, release
validation, and file integrity keep their existing behavior. See the
[implementation](../study2/analysis_eligibility.py) and
[generation cost](STATIC_RESEARCHER_DASHBOARD.md#generation-cost).

## D015 Stream tracking and opt in to smaller recovery archives

**Implemented** in candidate. Reviewed 2026-12-12. [Source](../study2/checkpoints.py).

For a freshly enrolled v2 single-master release, operators may explicitly
enable `recovery_policy.compact_archives`. Large retained release images and
new tracking bundles then use the existing gzip reader contract. Compression
level 5 trades some additional compressed bytes for lower checkpoint CPU time.
The regular release checksum still authenticates the original SQLite bytes.
A new checkpoint can share an immutable compressed tracking payload when
both its complete logical bytes and tracking revision match the frozen main
database. A detached capture independently encodes the current tracking rows.
An older pointer cannot substitute for history in the previous master.

Every mode streams tracking in the established table, column and row order.
The restore proof and independent controls continue to apply. Shared paths
count as a single copy for failure and capacity planning. Historical files
are outside this optimization. See [archive operation](PORTABLE_WORKFLOW.md#compact-recovery-archives).

## D016 Require compact storage on the selected weekly route

**Implemented** in candidate. Reviewed 2026-12-12. [Source](../study2/entrypoint.py).

The weekly operator opts into `--require-compact-archives` before
`--activation`. Older entry points reject this option before opening a
selector. The selected route requires the D015 policy, a managed selector,
automatic pruning off, and a separate no-publish calculation. The reviewed
switch and final restore proof remain independent gates. Legacy recovery
commands remain available under their original contracts.

A validated, unpublished calculation may already own its recovery image.
A repeated non-forced compact calculation stops when its full native
fingerprint already has a validated run. The operator checks that outcome
and its controls. The stop grants no authority to reuse or publish a target.
A changed review snapshot requires separate evidence. When the canonical
tracking bytes and revision still match, the new bundle can reuse the
verified immutable tracking gzip. Changed tracking must get a fresh archive.
See [weekly operation](PORTABLE_WORKFLOW.md#guarded-weekly-update).

## D017 Reuse grade selections and prepare browser values locally

Repeated category rows use identical subsets. [Grade aggregation](../study2/static_grade.py)
prepares validity and range masks per wave and metric, then selects once per
grade. Each group owns its prepared columns. The selection expires with the
grade. Pair eligibility and the shared statistical engine remain unchanged.

The [static exporter](../study2/static_export.py) prepares fresh delivery
objects using exact built-in types and the existing converter for other
types. Keep validation and integrity computation independent of these
shortcuts. The full and scientific code identities both change under the
existing policy. Retain the old release's original code binding.

## D018 Verify compact tracking against the restored database

**Isolated candidate.** Extends [D015](#d015-stream-tracking-and-opt-in-to-smaller-recovery-archives)
and [D016](#d016-require-compact-storage-on-the-selected-weekly-route).

The proof already reconstructs the complete databases. Loading all tracking
rows into Python again and expanding the same review database a second time
increases peak resource use. For compact checkpoints compare each canonical
chunk to the archived bytes produced from the same snapshot. Require exact
archive and logical hashes, revision, review binding and end of stream.
Retain the existing legacy and prior-history readers because those histories
may legitimately differ. Release previous history rows once validation ends.

The extra sequential read trades time for memory and stronger consistency
checks. A mismatch stops promotion. The actual restore stays mandatory.
See [restore verification](PORTABLE_WORKFLOW.md#compact-checkpoint-restore-verification),
[checkpoint proof](../study2/checkpoints.py), [tracking verification](../study2/dyad_operator.py)
and [fault tests](../tests/test_streamed_checkpoint.py).
