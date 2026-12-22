# Project state

Updated 2026-12-22 HKT. This page describes development status, not live research data. Check the working branch and linked sources before acting.

## Purpose and boundaries

Study 2 links responses about the same child, selects T0/T1 observations, preserves human review decisions and presents research summaries. The normal update starts with four merged A/B/C/D workbooks. An optional preparation step builds them from pinned raw inputs. The pipeline covers T0 and T1 only.

- **Public source:** [anti-bullying-project](https://github.com/jarjarbinks01/anti-bullying-project), containing reusable pipeline/dashboard code, generic decisions and methods, and synthetic tests.
- **Private deployment:** `jarjarbinks01/study2-dashboard-deployment`, containing the approved generated aggregate application and its snapshot manifest. Vercel deploys this repository.
- **Private local research:** source workbooks, databases, participant-level decisions, release evidence, machine configuration and credentials. These do not belong in either repository's published documentation or deployment bundle.

The [decision log](DECISIONS.md) explains consequential choices. Current method definitions remain in [matching rules](MATCHING_RULES.md), [data model](DATA_MODEL.md) and [descriptive analysis](DESCRIPTIVE_ANALYSIS.md). Do not duplicate those specifications here.

## Opt-in raw preparation safeguards (2026-12-01)

Use [prepare-raw-intake](STAGES.md#選用原始資料準備) as a standalone command.
It rejects runtime options before opening a selector. Reserve the compact
archive flag for the managed weekly update after checking the four workbooks.

Preparation requires the complete questionnaire schema and keeps blank
answers missing. Normal paper forms route Y to T1 and N or blank to T0.
Unknown markers stop preparation. The revised forms retain their consent
and grade rules. Historical code 5 requires independent approval for the
seven exact response versions. New relatives answers use code 6.
Verify permanent IDs, approved dates, corrections and exclusions separately
before the 2.1.2 update.

## Exporter and compact recovery integration (2026-12-22)

This branch brings together the reviewed exporter and streaming recovery R2
with standalone raw preparation. Scoring, matching and exclusion policies
are unchanged. Release identities stay bound to the code
that produced them. Full-size performance of the combined changes remains
unmeasured. Repository publication, operator approval, activation, export and
dashboard delivery are separate decisions.

- [Dashboard preparation](STATIC_RESEARCHER_DASHBOARD.md#generation-cost)
  reuses grade selections within a group, wave and metric and prepares detached
  JSON values for delivery. Both exclusion modes retain the same typed hashes,
  ordering, missing values and input checks. Parent PHQ pairing still requires
  confirmed adult continuity. See [D017](DECISIONS.md#d017-reuse-grade-selections-and-prepare-browser-values-locally).
- [Compact restore verification](PORTABLE_WORKFLOW.md#compact-checkpoint-restore-verification)
  streams canonical tracking rows from the restored database, checks the
  complete archive and authenticates the review image. The source, archived
  and restored database inventories must agree. Keep prior history checks and
  both full restore proofs. See [D018](DECISIONS.md#d018-verify-compact-tracking-against-the-restored-database).

The [decision log](DECISIONS.md) records the prerequisites in D011 through
D016, including typed hashing, versioned recovery and compact archives.
Follow the [guarded weekly workflow](PORTABLE_WORKFLOW.md#guarded-weekly-update)
for opt-in use. Never replay a successful calculation after an interruption.
Check its result and recover any pending operation before proceeding.

## Current recovery master (2026-11-10)

Pre-PR review on 2026-11-12 reproduced a replacement gap when the ledger pointer
was missing or older than the current master. The source fix applies the existing
tracking-history validator to the prior master as well as the ledger, while
reusing equal authenticated revisions. Synthetic regressions cover lost or
conflicting events, changed registration anchors, legitimate new events and
unchanged reuse. This follow-up is source-only; it does not activate code, change
private research state or retire recovery evidence. All 72 cases in the single-master
and lean-recovery test files passed, including nine new cases. Independent review
found the history gap closed with no further blocker. Existing pandas deprecation
warnings remain; the full repository suite was not rerun.

A local source-only branch prepares an opt-in `single_master` lean retention
policy. The existing checkpoint becomes the administrative recovery owner after
journal retirement; its review bytes are shared in compressed form. Existing
ledger integrity and history are checked before promotion, including failed
operations and unchanged reuse. Default retention remains unchanged. Detached
preparation now uses the existing builder and one native isolated restore proof
without changing live bindings, pointers or retention. One current real-data
candidate passed that proof; private operational evidence records its identity,
asset inventory and capacity. That preparation included no code activation, historical deletion, scientific
rerun, export, repository publication or deployment. Focused synthetic
checks passed 52 distinct cases, including bounded rechecks after detached admission
fixes: master and administrative
restore, compressed-review tampering, replacement failures, stale/corrupt history
refusal, missing/stale review workspaces, alias and registration continuity,
legitimate new review/registration progress, journal ownership, opt-out and
inherited dependency guards. Independent source review caught and resolved the
missing pre-promotion ledger check, review/registration admission gaps and missing
published-baseline/checksum refusal. Final source review found no blocker. An
initial broader selection was interrupted during that correction and is not
counted as final verification. A bounded read-only current-control admission
passed with the narrowed private inventory before the detached follow-up; it was
not repeated. The full repository suite was not run. Detached archive verification alone
does not establish runnable launch bindings.


The approved source-only activation subsequently qualified and switched the
editable package, default configuration, selector, eight launcher helpers and
scheduler. Installed runtime and protected startup passed current-control and
unchanged-site checks. One ordinary checkpoint captured the final bindings,
passed its native isolated restore and became both the current master and the
administrative-ledger owner. Main/review database bytes and the scientific release
remained unchanged. The scheduler was restored last at its existing 15-minute
cadence. Legacy cleanup remains disabled; previous checkpoints, source and
historical evidence were preserved. No additional broad suite, scientific run,
dashboard export, source publication or remote deployment was performed. Private
activation, restore and rollback receipts retain the exact identities and limits.

## Dashboard computation follow-up (2026-11-10)

Implemented locally on `perf/dashboard-computation-20261110` and rebased onto fetched public `main` at `1322948` (PR #22), which includes dependency-maintenance commit `287fba0` and PR #21 merge `d2bd7c3`. The rebase was conflict-free and preserved the complete source tree. Monthly static trends now request only their seven exported metrics from the unchanged native calculation. Grade cells prepare normalized values only when a populated group needs them, retaining explicit empty cells and the existing pair checks. No persistent cache, cohort reselection or scientific definition change is introduced.

- A synthetic profile of 80 student rows across 12 source/school views identified repeated value/status preparation as the largest cumulative cost. The bounded changes reduced those calls from 27,528 to 18,974. Profiled runtime was 78.95 seconds before and 59.18 seconds after; all resulting view JSON bytes were identical. This single small synthetic measurement is not an end-to-end research-export speedup claim.
- The focused descriptives, static export, grade, paired inference and pairing-projection selection passed 133 cases. Seven final checks passed after strengthening the missing-status fixture and adding three early pair-refusal regressions, for 136 distinct passing cases. Existing pandas deprecation warnings remain. Independent source review found no blocker. The full repository suite and hosted browser behavior were not rerun.
- After the conflict-free rebase onto PR #22, 13 focused checks passed for selected-statistic parity, monthly-trend parity, empty grade cells, early pair refusal and generated dependency/lockfile alignment. Source and test bytes remained identical to the pre-rebase commit; only this base/verification note was updated. No benchmark or broad suite was repeated.
- The source remains separate from the installed runtime and generated research dashboard. No real-data render, live activation, push, merge or Vercel deployment was performed. Remaining performance work is to examine repeated preparation across populated statistics, grade and paired-detail consumers without weakening the exact cohort and adult-continuity boundaries.

## Exporter dependency maintenance (2026-11-10)

Prepared for review from public `main` at `d2bd7c3` (PR #21). The generated `package.json` and `package-lock.json` templates now both pin `@vercel/functions` to `3.11.0`; the regenerated lock also updates its required OIDC, CLI-config and Zod dependencies. A synthetic export regression checks the generated dependency pair and linked lock entries.

Verification: 50 focused exporter/access tests passed. Under Node 24.14.0, a synthetic export passed `npm ci --ignore-scripts`, `npm run build` (58 allowlisted public assets), and the `@vercel/functions` entrypoint import check. Independent source/registry review found no blocker. After making the new regression independent of Node availability, its optional single-test rerun stalled during Python import and was interrupted; that rerun is not counted as passed. This is source maintenance only: no real-data export, runtime activation or deployment was performed; the full test suite and hosted behavior were not rechecked. Earlier milestone notes below retain their original operational scope.

## Current milestone

**Portable source consolidation, robustness fixes, the different-release writer transition and the publication-performance update are implemented and adopted locally. Remote publication remains separate.**

- Current branch: `perf/publication-verification-20261109`, following the portable consolidation and writer-transition commits. Public `main` remains at `9bd6357f49bc0cb37f0e9d7d3f8eb6c7fa65f66f`. Newer main features were retained rather than replaced by the older local source tree.
- Native update/review helpers and the presentation boundary share one maintained source. Module, installed console and isolated recovery bridge enter the same public route. Readable final client assets are authoritative; eligibility calculations have one implementation.
- Private paths and hash-pinned historical trust bindings are configured outside Git. Historical same-adult results retain their meaning; explicitly configured native same-child BD and labelled dashboard projection remain distinct. Paired parent PHQ still requires confirmed adult continuity.
- The normal export CLI defaults to exclusions ON. Review application also preserves its approved/waiting response when the newer owned lock reports actual contention.
- The follow-up fixes remove fully excluded original intent scopes from active workload, resolve original acceptance through authenticated undo restoration links, route child diagnostics to stderr, reject unsupported checkpoint journal modes before reuse, and restore browser Back/Forward rendering. Decision history and scientific definitions are unchanged.
- A genuine new-data release was published locally, its completed journal retired, and the full formal dashboard rendered. The installed package, launchers and default binding were switched to the frozen consolidated source. Protected startup passed current-context validation and all 67 asset hashes; the later performance-source adoption is recorded below.
- The existing 15-minute queued-batch scheduler was restored; its first actual invocation exited successfully with no ready batches. Focused authenticated browser visual QA of the current formal local release is complete; its scope and limitations are recorded below. No source push, private-repository publication or Vercel deployment is included in this local adoption.

## Publication-performance update

Implemented as `82da27e` on `perf/publication-verification-20261109` and adopted through the ordinary source-only runtime route. Tracking revisions, backup output and publication comparisons stream the existing canonical rows instead of retaining multiple complete histories. Successful backup integrity results are reused only within one operation after authenticating current content. Both retirement verification boundaries and all mutable-state checks remain.

- Frozen-source selection: 174 focused synthetic cases passed, with the explicitly opt-in memory benchmark skipped in that selection and passed separately. Coverage includes canonical digest parity, malformed/changed history refusal, cache invalidation, real interrupted publication/retirement, changed-input recovery and historical-to-current writer transition. After retaining the final dynamic tracking recheck, 80 focused recovery/retirement cases passed and a new concurrent-WAL-publication refusal regression passed separately. The compressed-backup restore recheck also passed; the other three compressed cases passed in earlier focused checks.
- Native synthetic instrumentation reduced full release-backup integrity scans from nine to two per publication and eight to two per retirement. This measures scan count, not an end-to-end live speedup.
- A separate 500,000-event digest/comparison benchmark used 17,489 bytes peak traced Python allocation and 96.75 seconds with tracing enabled. It excludes existing saved-JSON parsing, recovery dictionaries, SQLite-native buffers and whole-process RSS. The earlier equivalent streaming benchmark also passed.
- Independent review caught and resolved malformed non-list backup tables hashing as empty arrays. Their original authentication semantics are now preserved and tested. Review found no remaining blocker. Initial source-change refusals, source-tree read stalls and interrupted checks are not counted as passing; final checks used a frozen temporary source copy.
- Local adoption used an exact committed source archive as the deployed artifact, with the Git worktree remaining the maintained source. Normal offline editable installation preserved dependency versions. Package, launchers, default configuration and selector now agree, while previous source/bindings and all previously required recovery assets remain available. The candidate recovery inventory covers its actual runtime dependencies.
- The current scoped write authority, review rules and policy implementation remained unchanged. Fresh operational source/preview bindings did not alter accepted scientific evidence or historical compatibility pins. One actual protected startup passed current controls, existing manifest and all asset hashes. The established scheduler was restored after startup. No scientific rerun, new release, render, source push or remote deployment was needed.
- A pre-existing failed-checkpoint warning was preserved unchanged; this operation did not retry or complete that checkpoint. A preliminary activation-help probe exceeded its read-only timeout and was not counted as passed or retried. The actual protected startup supplied the necessary qualification instead. Exact outcomes and the rollback packet remain in the private operational record.

## Remaining work

1. Track source review/publication, private repository publication and Vercel verification separately from the completed local adoption and focused authenticated browser QA. Reuse valid artifacts; do not rematch for a presentation-only change.
2. Before future changes or activation, review actual private bindings and current native evidence. Source changes invalidate prepared proposals and source-pinned certificates where those identities apply; source verification does not authorize their reuse or manufacture replacement authority.
3. Keep historical recovery assets and release evidence until a separately authorized transition proves the required recovery path. A portable source tree does not free assets named by existing recovery inventories. Launcher, interpreter/package binding, working directory, selector and configuration must agree at transition.

## Verification and limits

### Focused authenticated local browser QA

- Authenticated Chrome checks covered the current formal local release, exclusion toggling, stable review-control summaries, parent PHQ responding-adult labelling and score axis, and semester and sex filters. The original analysis selections and data-quality view were restored, with all sources and versions selected, no date bounds and exclusions ON.
- Same-child pairing retained the same-adult continuity requirement for paired parent PHQ; paired PHQ was not offered without that evidence. School-review evidence remained visibly unavailable or unreconciled, not zero or passed.
- The initial paired-view load encountered two browser timeouts before recovering. This was focused UI QA, not a broader browser suite or download verification, and does not establish remote publication or deployment. Exact release evidence remains in the private operational record.

### Historical transition preparation, before local adoption

These preparation-stage findings describe the earlier blocker, not the current local installation. The completed adoption above used fresh target authority and a genuine new release.

- Private isolated current-state checkpoint and relocated restore passed; historical recovery assets and the existing scientific result/snapshot were retained. This is recovery verification, not live activation.
- At that stage, administrative carry refused the consolidated source because its accepted scope pinned an earlier implementation. A bounded read-only comparison found unchanged correction evidence and original closure projection, but it does not grant new source authority.
- The proposed next step was narrowly reviewed historical-read compatibility within existing administrative validation, with authenticated relocation and strict current-source checks retained for new writes. No global rule alias, changed accepted evidence or new closure events were introduced. The resulting source contract is documented below; later local adoption is recorded above.
- At that stage, a fresh snapshot was planned after native control admission, retaining the old snapshot until replacement checks passed. No export, live switch, repository publication or deployment occurred in this preparation.
- The private data-update guide owns exact identities, evidence, outcomes and the scoped resolution assessment; these are not copied into this public record.

### Robustness follow-up

- Focused synthetic suites passed: 109 decision/undo tests, 55 owned-consumer/recovery tests, and 39 assembled browser/history tests. Independent read-only review found no remaining blocker in the five fixes; it caught and resolved an intermediate exclusion bug involving a third original subject outside the current edge.
- Workload filtering uses the complete original intent scope, not just surviving edge endpoints. Unknown scope remains held. Undo tests cover repeated restoration and missing/tampered acceptance; output tests exercise noisy children through the JSON session protocol; checkpoint tests retain uncheckpointed WAL changes while refusing save/reuse; browser tests cover filters and in-flight lazy loading through Back/Forward.
- Checkpoints support DELETE journal mode only. The refusal happens under existing read transactions before main-file hashing or archive reuse, without changing journal mode or deleting sidecars. This resolves the inconsistent contract; it does not add WAL support.
- Browser tests required approved Chromium execution outside the macOS process sandbox. An earlier broad checkpoint run was interrupted after a concurrent-source-change refusal; its exact failing case passed with frozen source. Neither that incomplete run nor the initial browser-startup failure is counted as passing coverage.
- A relocated archive passed an editable-install check, console/module/isolated-bridge help parity, and 27 focused entrypoint, historical-trust, BD-policy and undo tests. The public-source audit passed for all 278 file versions; whitespace checks passed. Public main was rechecked at the unchanged base above.
- This follow-up used targeted checks, not another full-suite run or a real research update. See the prior consolidation baseline below and the [runtime contracts](PORTABLE_WORKFLOW.md#review-and-process-contracts).

### Prior consolidation baseline

- A stable Git-archive sweep exercised 2,307 cases plus 27 subtests. Its initial result was 2,142 passed, 138 failed, four setup errors and 23 skipped. All 142 nonpassing cases and all 23 skipped cases subsequently passed in targeted rechecks with corrected test contracts or their declared synthetic/browser setup.
- The failures were browser/fixture setup, stale localization/source-extraction harnesses, and the review-lock compatibility issue. Existing identity, privacy, suppression, precision and no-write assertions were retained. This was a full sweep followed by targeted rechecks, not a second full-suite run on the final revision.
- A final relocated editable checkout passed 32 focused entrypoint, wording, compatibility, checkpoint-asset and policy tests. Installed console, module and isolated bridge help matched. Independent source reviews covered the public/private boundary, current-main reconciliation, historical trust, recovery, source pins and shared projection logic.
- The consolidation repository audit passed for all 277 reviewed file versions; whitespace checks passed. Optional frozen-synthetic-fixture tests explicitly skip when not configured; skips are not passing coverage. Setup is documented in [README](../README.md#develop-and-prepare-a-pull-request) and [portable workflow](PORTABLE_WORKFLOW.md#focused-verification).
- Verification used macOS and synthetic records. No real scientific rerun, research export, live activation, deployment or cross-platform certification is claimed. Earlier interrupted runs and source-change refusals are not counted as successful verification.
- Implementation entry points: [portable workflow](PORTABLE_WORKFLOW.md), [presentation boundary](presentation-boundary.md), [update helpers](portable-update-helpers.md), and [code reading guide](CODE_READING_GUIDE.md).

## Historical OLD and current TARGET transition

The isolated historical-read candidate is now integrated with a narrow different-release writer transition. Independently pinned historical evidence authenticates only the exact OLD workload. TARGET requires a separately accepted current-source scope, fresh bundle/proposal and independently reviewed publication plan. Original decisions, exclusions, closures and holds retain their existing meaning; no certificate is rewritten, rule alias widened or same-release recovery assumption removed.

- Public manifest, review preparation and `run --no-publish` can authenticate historical OLD. Default run and scheduled mutation remain strict. OLD publication/recovery checks may use the exact historical contract; TARGET always uses strict current-source validation.
- Retaining the historical profile after transition does not block current readers: the exact current workload selects the historical lane, otherwise readers validate strictly.
- Recovery repairs a stale derived path even when its release ID is already correct, using the existing relocation-aware native lookup. Invalid effective paths fail before writing.
- Independent source review found no remaining blocker. Focused synthetic verification and exact limits are recorded below. Source completion does not establish operational admission, scientific-run completion, local activation, snapshot export, publication or deployment; the private guide owns those outcomes.
- Same-scientific-release writer migration remains unsupported. A genuinely new release supplies the distinct TARGET required by the existing coordinated plan and recovery contract. A source-only operational update that preserves the actual scoped authority is a separate route; see [source-only runtime updates](PORTABLE_WORKFLOW.md#source-only-runtime-updates).

### Transition verification

The final migration/historical-read/compatibility/entrypoint selection passed 72 synthetic cases. Coverage includes current-target staging/publication without re-closing decisions, OLD/TARGET interrupted recovery, strict stale-authority refusal, immutable evidence and relocation, public preparation admission, post-TARGET reads with the historical profile retained, and pointer repair/no-op/refusal. The existing current-carry/coordinated selection passed all 55 cases on frozen source, including process-death recovery. Together these selections passed 127 cases; this is focused coverage, not a full-suite or operational certification.

An initial pass exposed a stale test assumption that historical and current scope pins must be identical; the updated test now tampers the historical scope itself. A child-process test initially timed out importing synchronized cached bytecode; an isolated temporary bytecode cache resolved imports, and all three process-death cases passed on recheck. Initial interrupted import probes and failed intermediate checks are not counted as passing verification. No research data, launcher, selector, live runtime or deployment was changed by these source checks.

## Where progress is recorded

The existing private `STUDY2_DATA_UPDATE_GUIDE.md` owns current local release/preview status and links to operational evidence. The private deployment repository's `README.md` and `snapshot-manifest.json` own its pinned delivery. Participant adjudications remain in native stores. These records must not be replaced by copies in this public repository.

The developer completing a material change updates this page at the checkpoint, including what finished, the exact verification limits and the next unfinished step. Update [DECISIONS.md](DECISIONS.md) when a consequential choice changes; use Git history for routine edits. Keep one current summary rather than adding a new dated status file for every session.

This record was bootstrapped from the existing method documents, inspected source, the private data-update guide, the code review and the project owner's confirmed repository workflow. Historical rationale or dates not supported by those sources remain unverified. If records disagree, inspect the relevant code/artifact and mark the discrepancy before changing the summary.
