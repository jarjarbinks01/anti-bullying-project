# Portable source and local operation

## Repository boundary

The public `anti-bullying-project` repository contains application code, general
decision rules and algorithms, synthetic tests, a blank review layout, and
non-sensitive project decisions/documentation. It does not contain participant
or case decisions, identifiers, real input registries, filled review evidence,
local trust profiles, source workbooks, databases, generated snapshots, secrets,
or recovery copies. The default-deny Git ignore and repository guard enforce a
reviewed file list; content still needs human/code review.

The private `study2-dashboard-deployment` repository is the separate publication
target for reviewed, generated protected-dashboard files. Private repository
visibility is not a reason to commit passwords or server secrets. Vercel receives
the generated dashboard project, not the research checkout or databases.

Source commit, source push, snapshot generation, private-repository push,
Vercel deployment and local runtime activation are separate operations. A source
commit does not claim that any later operation occurred.

## One installed source tree

Use a source checkout with Python 3.12+ and the pinned requirements. The native updater uses POSIX file locks and atomic local filesystem operations; this consolidation was verified on macOS. Install it
editable as described in README. The root launchers and mapping scripts are part
of the checkout; moving the whole checkout is supported. This is not a claim
that a standalone wheel contains an operational research workspace.

- `study2` and `python -m study2` both enter `study2.entrypoint:main`.
- `local_update_entry.py` is the small `-I` subprocess bridge used by reviewed
  activation/recovery. It loads this checkout, not an external source snapshot.
- `study2.cli` is the internal scientific/review command implementation, not a
  second public launch interface.
- Native matching, data stores, review and scientific calculations remain in
  `study2`. The selected-child dashboard uses small explicit presentation
  adapters; it does not load a second, older matching or storage implementation.
- Final browser source and the protected local launcher are readable files in
  `study2/presentation/assets`. Changes must be tested against assembled output.

See [presentation boundary](presentation-boundary.md) and
[update helpers](portable-update-helpers.md) for their callable interfaces.

## Local configuration

Keep actual configuration outside version control. The normal entry accepts
`--config /path/to/private/config.json`; otherwise it uses this checkout's
ignored `config.local.json`. A fresh checkout's `--help` does not need any data.
Existing research workspaces must not be initialized again.

Two optional local fields replace machine-specific source constants:

```json
{
  "runtime_environment": {
    "STUDY2_FLAG_CONTROL": "/path/to/private/control.json",
    "STUDY2_GROUP_POLICY_POINTER": "/path/to/private/policy/CURRENT.json",
    "STUDY2_CURRENT_REVIEW_WORKLOAD": "/path/to/private/workload.json",
    "STUDY2_REVIEW_STATE_DIR": "/path/to/private/state"
  },
  "compatibility": {
    "profile_path": "/path/to/private/trusted-compatibility.json",
    "profile_sha256": "REPLACE_WITH_REVIEWED_FILE_SHA256"
  }
}
```

Only the five known Study 2 path variables are supported; the fifth is
`STUDY2_MANUAL_EXCLUSION_MANIFEST`. Managed controls resolve the current manifest
from the published release rather than treating a configured older path as
current. Existing environment-based local bindings remain supported. The public
entry restores temporary environment changes when it returns.

Compatibility is optional for generic intent carry. Historical special records
require their separately reviewed, hash-pinned trust file, configured before
native consumers are imported. A proposal or request cannot configure its own
trust. Initialization is once per process; run a new process to change a trusted
configuration. The historical verifier contract permits only the original
implementation identity for its exact accepted profile while retaining proof,
scope and receipt checks. New application still requires the current code.
This is read compatibility, not permission to apply a stale proposal or to
assert that changed science is equivalent.

The scoped administrative certificates retain exact source-pin checks. If a
code change invalidates one, the code refuses reuse; consolidation does not mint
replacement authority or silently approve a new certificate.

For an already selected workspace, the public entry honors the configured
`coordinated_update.selection_path`, or a selector adjacent to its canonical
config. A selector pointing at another installation is refused, not redirected
silently. Existing `reviewed-publish`, `reviewed-session` and `reviewed-recover`
retain native plan acceptance, ownership, locking and recovery requirements.
Source identities in new reviewed plans are derived from this installed
checkout's exact bytes; changing those bytes invalidates that plan.

## Routine commands

```sh
python -m study2 --help
python -m study2 --config /path/to/private/config.json --runtime-info
python -m study2 review-prepare --help
python -m study2 static-export --help
python -m study2 dashboard --help
```

`review-prepare` writes a new unaccepted external packet using native APIs. It
never approves, publishes or exports. Ordinary update commands retire only an
already completed, freshly verified journal using the native locks and existing
archive-before-unlink ordering. Pending or ambiguous transitions require native
recovery; there is no automatic publication or retry.

`static-export` uses the formal exporter. Its CLI defaults to exclusions ON and
selected-child B/D; current manifest, release context and controls-request pins
are still required. An explicit OFF selection is distinct from permission to
supply a stale manifest. The paired PHQ restriction still requires confirmed
same-adult continuity.

`dashboard` serves the protected formal HTML/JavaScript output. It verifies
current controls, formal identity, selected-child projection and file hashes
before starting or opening the configured local preview. It does not export or
change a selector. Its ignored `dashboard_preview` config and code-pin contract
are described in the presentation document. Passwords remain in a separate
private secret file read only by the launcher at runtime. No secrets are embedded
in the generated browser assets or source code.

## Review and process contracts

Active intent workload excludes a held decision only when every subject in its
original intent is excluded. Surviving edge endpoints alone do not establish that
scope; missing or changed subjects outside the current group can still require
review. Missing scope information retains the hold. This is a read-only workload
projection and does not erase decision or application history.

After undo restores an accepted policy, migration follows the immutable,
hash-verified restoration links to its original acceptance. An undo receipt does
not become new acceptance. Missing, changed or mismatched generations still fail
verification; the current source/input/authorization checks remain in force.

The owned reviewed-session protocol writes JSON replies to stdout. Child stdout
and stderr both inherit the session's stderr, so the owner has no unread output
pipes. A caller that captures session stderr must drain it or redirect it to an
intentional file, as with any child process. The stdin ownership channel remains
separate; no background logging service is required.

Browser tab clicks and hash/history changes use one navigation path. Back/Forward
updates the rendered tab while retaining filters and explicit exclusions OFF,
including during lazy loading. Re-selecting the same tab does not remount it.

## Recovery

Native checkpoints support DELETE journal mode for both main and review SQLite
databases. Under the existing read transactions, save checks each journal mode
before hashing source files or considering archive reuse. Other modes, including
WAL, are refused without changing the mode, deleting sidecars or replacing the
previous checkpoint. This keeps byte-based reuse consistent with the locked
snapshot. If a workspace uses another mode, resolve it through separately planned
maintenance; never remove WAL files to bypass the refusal.

Checkpoints include nested Python presentation adapters, browser assets and the
root entry bridge, not only top-level Python modules. A configured private trust
profile is captured with its pin and relocated during recovery. Configured
runtime environment paths must resolve to captured assets; uncaptured bindings
fail instead of quietly pointing back to the old workspace.

Restoring files is not automatic activation. Validate the restored workspace,
review its local selector/configuration and explicitly select it through the
existing workflow. Do not replace the running frozen installation merely because
a new source commit exists. Historical code may still be required by a recovery
inventory even when current science does not import it. Keep those assets and
release evidence until the intended recovery path has been demonstrated. A real
transition must coordinate the launcher, interpreter/package binding, working
directory, dispatcher/selector and configuration, not only an entrypoint pointer.

### One current recovery master

The opt-in lean `checkpoint_retention: single_master` policy uses the existing
checkpoint, object store and administrative ledger. It adds no backup database.
It validates the existing ledger against the held main snapshot, restores a new
candidate before promotion and preserves the previous master on failure. After
native journal retirement, the active ledger can point to the master's tracking
and compressed review snapshot. An unchanged save can finish deferred ledger
promotion without another scientific run.

Replacement refuses missing review workspaces, lost or conflicting append-only
review events, missing aliases, changed registration anchors or first publication,
and reactivated retired IDs. Legitimate new review events and nonretired lifecycle
changes remain allowed. Both the prior master and ledger protect administrative
and review history,
including when the ledger pointer is missing, older, or deferred by journal
ownership. The same tracking-history validator checks both owners; equal
authenticated tracking revisions reuse the ledger check.

For preparation, `save_checkpoint(..., destination=new_directory)` uses the same
builder and one native isolated restore proof without changing live checkpoint
or ledger pointers, retention reports, pending markers, object storage or runtime
bindings. It holds the existing writer lock and read-only database snapshots,
refuses unfinished activation/transition journals, and requires the published
release's existing valid checksum/baseline evidence. It never repairs that
evidence in live state. Reused archives cannot change historical permissions.
Preparation does not qualify relocated launchers or authorize later deletion.

The retention report still cannot authorize deletion. Remove obsolete runtime
copies from a separately prepared current dependency inventory only after checking
actual consumers. Preserve current native databases, source identity mappings,
accepted decisions and exact evidence, including small older records still used
to authenticate a current decision. Generic source documentation is not a backup
of private research decisions or inputs. Keep unique historical evidence before
retiring old complete database images; a current checkpoint captures the current
release, not all historical external release directories.

### Source-only runtime updates

A performance-only source update need not create a new scientific release when
its actual scoped write authority, review rules and policy implementation remain
valid. Check those bindings against the installed candidate; unchanged release
IDs alone do not establish compatibility. Keep original scientific provenance
and historical source/profile evidence. Never rewrite an accepted certificate or
use the different-release publication/recovery route for a source-only switch.

Use the existing ordinary installation route with a versioned private
configuration and selector. Coordinate the editable package, launchers, working
directory and default configuration while consumers are quiesced and no
publication/recovery transition is pending; preserve the previous bindings for
rollback. An exact committed source archive may be the deployed artifact when the maintained checkout is unsuitable for reliable local
reads. It is not a second maintained implementation. Preserve historical recovery
assets and verify that the candidate configuration's recovery inventory covers
its actual runtime bindings. Retain security settings, qualify the actual
protected startup against the existing site's context and assets, and restore
the established scheduler last. A source-only update does not require export
when that site remains valid.

## Focused verification

The relevant consolidation checks cover entry-point parity, exact historical
trust boundaries, current managed manifest rejection, generic decision carry,
coordinated publication/recovery, the package's recovery inventory, assembled
browser assets, protected preview and authentication. Run checks against a
stable tree: native tests intentionally reject source files changing mid-run.

Historical deployment-only test copies that depended on absent `transition.py`,
`activation/dispatcher.py` or `base_overlay` directories were not imported as
working portable tests. Their public routing coverage is replaced by portable
entry tests; native coordinated update/recovery suites remain. Two tests that
compared external historical checkout copies now compare synthetic
unprepared/eager and prepared/deferred results, and do not claim old-source
parity. The normal public suite does not require retained private fixture folders. The optional manual-exclusion validation matrix and frozen-fixture manual-exclusion UI/schema/Streamlit and paired-table UI tests skip unless their required synthetic bindings are explicitly supplied (validation: `STUDY2_MANUAL_FIXTURE_ROOT` for r1; manual UI: `MANUAL_UI_HASH_JS` and `MANUAL_UI_EVIDENCE_DIR`, plus `MANUAL_UI_CORE_FIXTURE_DIR` pointing to core_r2 for core-generated UI/schema and Streamlit eligibility checks and `MANUAL_UI_ORIGINAL_CORE_FIXTURE_DIR` pointing to core_r1 for empty/all-excluded schema checks; paired table: `PAIRED_TABLE_BASELINE_ASSET` and `PAIRED_TABLE_EVIDENCE_DIR`, with `PAIRED_TABLE_FROZEN_SD=1` for raw-SD parity); those skips are not passing checks.

The five robustness fixes above have focused regression coverage and independent
source review. [Project state](PROJECT_STATE.md#robustness-follow-up) records the
counts and limits. Targeted verification is not an exhaustive final full-suite
pass or proof of compatibility with the active private installation.


### Exact administrative historical reads

An optional `administrative_read` object in the independently hash-pinned startup
compatibility profile admits one unchanged administrative workload as historical evidence only.
The original profile and accepted certificates remain retained. This is a separately reviewed
read contract requiring independent authority, not an assertion that an
old acceptance report accepted a new implementation.

The closed contract names `study2_administrative_historical_read_v1`, the accepted
`scope_sha256`, original `workload_pin`, current `reader_rules_hash`, scoped
`reader_code_sha256`, full-package `reader_revision` from
`controls_capture.code_revision()`, `recovery_manifest` pin, `recovery_root`, an
explicit original-path-to-restored-relative `path_map`, and `original_code`
module-to-restored-relative paths. Recovery bytes must match both their original
pins and the native checkpoint manifest's restored-byte hashes. Path mappings
must be reviewed against the original asset inventory; the manifest alone does
not authenticate an earlier pre-capture path. No signed path is rewritten.

The reader authenticates exact workload bytes, original scope and code, current
publication and disposition pointer, main/decision/admin revisions, release
inputs, canonical cases, and original native closure projection. It admits only
the exact no-new-holds projection; drift fails rather than preparing a changed
workload. Current reader identity remains separate from historical authority.

`validate_workload`, `load_summary`, `resolve_current`, `guarded_current` and
ordinary guarded consumers remain strict by default. Explicit read call sites for runtime information, control capture, protected dashboard validation and static export opt into the configured contract. The preparatory `manifest`, `review-prepare` and `run --no-publish` routes may authenticate this exact OLD tuple without granting publication authority. Without one, those entrypoints retain their normal strict
behavior. Policy/workload staging and coordinated publication/recovery may authenticate their actual OLD tuple using the contract. TARGET validation and proposal application remain strict. A historical staged pointer is accepted only when equal to actual CURRENT; full publication, byte and evidence checks still apply. Downstream policy/scientific-rules checks and snapshot
verification are unchanged and can independently refuse export. Read success
therefore does not authorize a write-capable runtime cutover or scheduled update.

### Different-release writer transition

Use a genuine new scientific release, never a fabricated same-release migration.
The startup profile's `administrative_read.scope_sha256` authenticates historical
OLD scope bytes; `administrative_scope_sha256` independently pins the genuinely
accepted current-source TARGET scope. Original closure bindings and events remain
unchanged. Current scope acceptance must have real current evidence and review;
changing old certificate hashes is not acceptance. TARGET staging also requires
current bundle/proposal, rules, source, controls and target inventory.

The existing coordinated plan retains different OLD/TARGET release IDs and
independent acceptance. Before publication, OLD is authenticated as history;
after publication TARGET is strictly validated. Recovery follows actual SQLite
publication, allowing historical admission only on OLD. Retaining the historical
profile after success does not force new readers through OLD: exact workload
identity selects historical admission, otherwise reads remain strict.

Source changes invalidate the read contract's full reader revision and current
write preparation. Freeze source and independently review fresh bindings before
operational preparation. Source tests do not activate databases, selectors,
launchers or scheduled work. Same-release writer migration remains unsupported.


### Publication verification cost

The performance implementation streams the existing canonical tracking format and
compares pre/post-publication rows without retaining two full histories. Its
pre-write reader is closed before SQLite commit, including refusal paths.
Repeated release checks still authenticate current artifact and backup bytes;
only a successful full backup integrity result is reused within the current
coordinated operation. Independent operations start fresh, changed content must authenticate again,
and failed verification is never cached. Compressed bytes are tied to the verified logical
backup digest, not a filename or modification time.

Completed-journal retirement retains both native verification calls and its
final mutable-tuple, ownership and exact-archive checks. The shared operation
scope avoids repeating identical backup integrity scans across those calls.
Existing saved-backup JSON parsing and some recovery comparisons remain
materialized. The focused synthetic memory benchmark describes only streaming
tracking digests/comparisons, not whole-publication memory or live update timing.
Installing or committing this optimization does not activate it, republish data,
change current runtime bindings or deploy the dashboard.

## Versioned recovery and combined reviewed publication

The default retains the original fingerprint scheme. To enroll a future
managed release, set `recovery_policy.provenance` to
`study2_science_recovery_v2` in the reviewed lean runtime configuration. Finish
any existing transition using its original implementation before changing the
runtime or enabling the contract. Preserve the published release and verified
checkpoint. Run a fresh managed calculation with `--no-publish` to create the
first target under this contract. Existing pending or validated legacy runs
keep their original scheme. Use their original reviewed runtime when they need
recovery or publication.

The run manifest and database store the scientific and full package revisions
as of calculation. The scientific revision includes the installed package
except the existing seven top-level presentation files and the exact
`study2/recovery_verifier.py` leaf. Added regular files of supported code types
are included, even in nested directories. Linked entries and unsupported asset
types are refused. The verifier owns release-backup byte
authentication, reconstruction and private SQLite integrity checks. Matching,
scoring, storage, checkpoint proof and shared code remain in the scientific
revision. Launchers and controls retain their native plan pins.

To use a new verifier implementation for a versioned target, start a fresh
selected process under the new reviewed runtime. Stage and independently review
a fresh publication plan using `draft_review(components, cfg=selected_config)`.
Its `runtime_contract` records the current package bytes. Include the old and
target selected configuration files, which must resolve to the same complete
effective configuration, and each registered release's
`checksums.json` and `backup.sha256.json` in `input_pins`. When a backup has
already been retired through the native procedure, also pin
`backup.retention.json`. Keep every existing control, release, launcher and
owner-scope requirement. The full runtime is checked again during native
publication and journal validation. A verifier-only repair can retain the
recorded scientific revision if the complete input fingerprint still matches.

With an independently accepted bounded empty-consumer scope and an existing
private, same-volume `completed-journal-history-v1` directory registered in the
recovery inventory, use the selected launcher once.

```sh
python local_update_entry.py --activation "$SELECTOR" \
  reviewed-publish-and-retire "$PLAN_PIN" "$ACCEPTANCE_PIN" "$OPERATOR"
```

The two pin files are the existing JSON descriptors with `path` and `sha256`
fields for the independently reviewed plan and acceptance.

The command publishes through the native transition, then retires that plan's
completed TARGET journal under native locks. The two retirement tuple checks
still authenticate current bytes. Identical, already-verified backup images
share one operation's SQLite integrity results. The first verification still
requires private reconstruction, and a different encoding may require another
decompression. Independent operations start fresh, including after an error.

If interrupted, inspect the native journal, current publication and exact
archive before acting. A pending journal needs `reviewed-recover` under its
reviewed runtime. A complete journal can be retired through existing native
housekeeping after reviewing its outcome. If TARGET is current and its journal
is already archived, continue with the required final checkpoint and real
restore proof. The combined command refuses an existing journal or an already
switched source release. Its success does not create or replace the final
checkpoint. Separate publish, recovery and rollback procedures remain available.

## Compact recovery archives

The optional setting applies only to newly written archives. All four values
below belong in the reviewed `recovery_policy` alongside the existing required
assets, recovery inventory and protections.

```json
{
  "mode": "lean",
  "checkpoint_retention": "single_master",
  "provenance": "study2_science_recovery_v2",
  "compact_archives": true
}
```

Omitting the boolean keeps the existing encoding. Use the enrollment and
independent plan procedure above. No operator may change a validated legacy
run's recorded contract. Keep the old reviewed runtime, selection, controls,
ledger, fallback release and proven restore point until the full transition
and a fresh restore proof have succeeded.

- Allow space for the fresh plain release image and its temporary archive
  together, and for a private decompressed image during verification. Verify
  free space again before staging, publication, final proof and export.
- The new run builds its publication baseline before compressing its closed
  recovery image. Read via `backup_path` using the original logical checksum.
  Refuse ambiguous tracking encodings. Read the exact file in the bundle's
  manifest, preserving review references and permanent history.
- Count linked immutable payloads once. On filesystems without hard links,
  allow for a verified copy. A hard link shares corruption risk. Keep an
  independent protected recovery destination when required.
- Check for pending journals on interruption. Preserve the previous verified
  checkpoint and investigate the failed operation before any retry. Completion
  requires the native isolated restore proof. The option gives no permission
  to prune a checkpoint, release, ledger or historical review.

### Guarded weekly update

Use this sequence only after a reviewed, selected installation with the
compact policy above. Preserve the old release, journal, controls, ledger,
historical runtime and verified rollback images. Verify the effective
selection, operator permissions and capacity before binding any live input.
Check tool and source hashes separately. The flag enforces storage policy
and never grants authority for an operation.

1. Use the selected entry with `--require-compact-archives --activation SELECTOR --runtime-info`.
   Require successful exit, the expected runtime, `compact_archives: true`
   and `recovery_provenance: study2_science_recovery_v2`. An unknown option
   or failed check means stop before binding. Keep the flag before
   `--activation` for the following weekly commands.
2. Generate the manifest from the approved inputs and compare every hash.
   Run once with `run --manifest FILE --no-publish`. Forced regeneration is
   prohibited on this route. If an identical calculation is already
   validated, check its run, checksums, image, pending status and approved
   inputs before continuing the existing review. A duplicate stop never
   selects a prior result automatically.
3. Verify the saved validated release and restore proof. Keep independent
   policy, workload and publication review. After authorization, use
   `reviewed-publish-and-retire PLAN-PIN ACCEPTANCE-PIN OPERATOR` once.
   A completed publication still requires the normal `checkpoint` step.
   Use the established recovery procedure for an interrupted switch.
   A pending checkpoint requires its original evidence and repair before
   new work. Verify the journal outcome before retrying any action.
4. Compare only new paths against the pre-update inventory. Require the
   logical release checksum and a single retained `backup.sqlite.gz`. For
   new bundles, verify the tracking revision and `tracking.json.gz` checksum,
   companion review checksum and checkpoint pointer. When tracking is
   identical, check that the archive shares disk blocks or record a verified
   copy fallback. A checkpoint reuse must match its previous verified proof.
   Changed state justifies new recovery material. Never prune by age.

The unguarded interface supports historical recovery. It cannot enforce this
policy for a caller that omits the flag. The source, workload and publication
bindings stay mandatory on both paths.

## Compact checkpoint restore verification

The candidate applies to full restores and the private restore proof for
compact single-master checkpoints. It keeps the physical inventory,
decompression hashes, SQLite integrity and foreign-key checks, dependency
relocation and pointer ordering. With a registry present, require the matching
ledger. Read the restored main database in a read-only transaction. Generate
the original ordered tracking bytes, compare the compressed archive's decoded
stream through EOF, and check the logical checksum and table revision.
The encoder batches data at about 256 KiB plus the largest row. SQLite can
still allocate memory or temporary storage for sorting.

The review snapshot can share the completed integrity check only when the
restored database and both compressed references have matching hashes.
Reject unexpected sidecars, aliases, inventory changes and inconsistent
histories. Stop on failure. Keep the previous checkpoint and ledger intact.
Never retry a failed compact comparison through a more permissive reader.

Legacy restores and the comparison of prior administrative events still
use the existing bundle reader. A prior master and a newer ledger can differ.
These checks can still require substantial memory. Preserve complete rollback
coverage and the original capacity gates. This change affects both program
identities. Require independent revision review and fresh runtime admission
before adoption. Historical run evidence stays bound to its original code.
