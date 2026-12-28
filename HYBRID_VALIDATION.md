# Hybrid validation record

## Live synthetic workflow checks

User-provided Render terminal results, manually reviewed; not independently rerun.

| Test | Workflow seconds | Total tokens | Result |
|---|---:|---:|---|
| Original reconciliation, SYN-REQ-001 | 17.163676349213347 | 10915 | Structural pass; missing invoice correctly identified |
| Global synthesis, SYN-R-002 | 16.092274126131088 | 3883 | Structural pass; both records correctly identified |

Synthesis run ID: `9131a8c2-6935-451c-a4d7-08e1ef208c97`.

Two earlier synthesis attempts failed structural validation. Inspection of the second report showed appropriate substantive reconciliation but incorrect headings and missing termination marker. Appending exact formatting requirements to the USER prompt preceded the successful run. Root cause of the earlier missing instructions is not established.

The successful synthesis used simulated batch findings and two original synthetic record excerpts, not actual upstream batch executions. Manual review confirmed record presence, cross-batch reconciliation, matching amounts, no unsupported payment or legal conclusions, source identifiers, and required report structure. The Fully Produced label is qualified by supplied-excerpt scope; original document completeness remains unverified. No independent automated citation check was run on this report.

These are small smoke tests, not scalability benchmarks or general accuracy estimates. Full pipeline execution, large-input synthesis, data retention review, spending controls, browser integration, and export reliability remain unverified.

## Partial batch recovery and citation scope (2026-12-28)

- A completed Dify batch with an invalid report is not retried; later independently authorized batches may proceed. Transport failures or uncertain remote outcomes still stop execution without retry.
- The report coverage appendix identifies each failed or unattempted batch's source locators and reasons. Batch-local findings and citation reviews remain scoped to the actual request and production evidence sent to that batch; a reference to another batch's source is not marked verified.
- Local test suite: 17 unit and loopback HTTP tests passed using synthetic inputs and mocked Dify. The UI JavaScript passed syntax checking. Chromium regression added; local browser executable unavailable, but GitHub Actions run #92 (https://github.com/sophiesqr/ProRec/actions/runs/52353898268) passed the browser and offline checks.
- No live Dify calls or Render deployment. Next: add genuine mixed/failed-scan upload and parsed-export regression through the HTTP server, then verify browser CI, refine oversized-unit handling and synthesis completeness.


## Partial-extraction HTTP regression (2026-12-28)

The actual loopback web server was exercised using a native PDF with an unreadable blank second page, a corrupt PDF, a staged upload simulated as unavailable at ingestion, and readable request and contract text. The initial extraction attempt was correctly labeled incomplete; AI analysis proceeded with usable evidence. All three exported formats were parsed and checked for the substantive mock finding, each omitted file, and the exact page locator. The AI response was mocked; no external requests or charges. Next release gate: verified targeted synthesis coverage on realistic synthetic cases and resource/retention review.

## Cross-document candidate retrieval (2026-12-28)

Targeted synthesis now follows up to three exact-identifier hops from evidence selected for the request, retaining the original source and locator for every predecessor and linked candidate. A fictional contract → amendment → invoice → payment test verifies recovery across distinct batches, a deliberately omitted fourth hop, budget-limited coverage, and rejection of a citation to an original locator not supplied to final synthesis. Relationship leads appear in the report UI, exports and JSON ledger; they are not claims of proven relationships or global completeness. The synthesis response in this regression is mocked.

Offline results: 19 unit and loopback HTTP tests passed; JavaScript syntax check passed. A local one-trial 500-document/1,500-page native PDF benchmark recovered all 1,500 page identifiers, planned 5 batches, and took 4.415s for extraction plus 0.186s for offline index/retrieval/statutory screening on this 9-CPU environment. The selected packet contained only 321 of 1,497 production units; large-scale complete synthesis remains unverified. No live Dify calls or deployment changes. Next: improve coverage by prioritizing relationship groups and request-specific candidate gaps; verify browser CI.

## Explicit requested identifier coverage (2026-12-28)

GitHub Actions #95 passed the previous multi-hop and browser suite after correcting the synthetic HTML test fixture's UTF-8 declaration. Run #94's browser assertion failed solely because of the fixture decoding the relationship arrow; all backend tests passed.

Targeted retrieval now gives exact requested identifiers individual coverage, rare candidate matches first, even if all IDs appear together on a single request page. The targeted draft, evidence ledger and exports distinguish IDs with original evidence supplied, IDs with candidates omitted by the packet budget, and IDs with no exact match. None is a legal conclusion; mentions do not prove responsiveness or absence. In a fictional tight-budget test, eight frequent candidates cannot crowd out two rarer identifiers, and the omitted identifier and no-match identifier are reported separately. Local 20-test suite and UI syntax passed. Browser CI pending. No external AI charges or production deployment. Next: evaluate alternative bounded synthesis strategy for oversized group findings and test targeted retrieval for contradictory payment or amended contract records.

## Oversized group draft handling (2026-12-28)

GitHub Actions #96 (https://github.com/sophiesqr/ProRec/actions/runs/52358056061) passed the requested-identifier backend and browser regression suite.

Previously, targeted synthesis stopped entirely if combined group draft context exceeded the 100,000-character findings limit. It now preserves each full group draft in the JSON ledger and, only when necessary, transmits a balanced selection of whole numbered lines, favoring lines citing original evidence available in the synthesis packet. The UI and exports disclose exact per-group included/omitted line counts; the ledger indexes the included original line numbers. Original selected evidence is unchanged. This does not make group drafts reliable evidence or prove complete cross-group analysis. A synthetic two-group test with more than 240,000 characters demonstrates that synthesis remains operational within the existing input limit and one already-authorized call; no live AI calls were made. 21 local backend/HTTP tests and JavaScript syntax checks passed; browser CI pending. Next: test resource retention and improve complete cross-group reconciliation.

## Explicit session cleanup and isolation (2026-12-28)

The existing 15-minute idle expiry remains. The cloud UI now also allows the user to explicitly delete all local temporary files for their authenticated browser session. Deletion is refused without confirmation, with any active analysis/upload/request, or with the wrong session token. The scope excludes external AI-provider data, and the UI warns that downloads should be saved first. Successful cleanup clears the cookie, removes the workspace, and makes old result URLs inaccessible. Synthetic loopback HTTP tests verify the authorization and file removal on both clean and incomplete extraction cases; no actual user files were deleted. Browser test verifies confirm/dismiss behavior. The local 21-test backend/HTTP suite and JavaScript syntax check passed; browser CI pending. Next: audit the external processing retention disclosure and production deployment gate without running paid workflows.

## Release candidate verification (2026-12-28)

GitHub Actions #98 (https://github.com/sophiesqr/ProRec/actions/runs/52360030039) passed the session cleanup and browser regression suite. Added a Docker release smoke workflow and documented controlled release/rollback steps with four fictional test inputs. The external server smoke script passed locally against the actual running Python web server without AI credentials: health, upload, extraction, zero-cost preflight, unauthorized AI rejection and session cleanup. Docker is unavailable in the local execution environment, so GitHub's Docker build/smoke CI is the release gate. No live Dify calls or Render deployment.

## Post-deployment busy-slot recovery (2026-12-28)

During the controlled Render test, the user closed an earlier investigation while it was still processing. A subsequent attempt hit the shared heavy-analysis slot; repeated failed starts exhausted five per-session job slots because discarded staging records were retained. The user restored access after clearing/restarting the session. This follow-up candidate retains categorized, uploaded files when the start call returns the explicit busy response and offers retry of the same job without re-uploading. Abandoned unfinished staging directories are reclaimed only after confirmed local deletion, without evicting completed or active investigations. If a start response is ambiguous, the browser checks the existing job state before offering a retry. A local HTTP regression covers six busy starts on one staged job, seven abandoned uploads, retry, and preserved completed work; the 21 backend/HTTP tests pass. Browser regression pending. No paid AI or new Render deployment.

## Report quality regression from the first Render test (2026-12-28)

The user's first exported Word file was the original rule-based report, not the Dify-assisted AI draft. It extracted the four fictional source files but miscounted three separately stored text-line request items as zero and missed the explicit $150 contract/invoice variance. The follow-up candidate now recognizes consecutive numbered text or paragraph units with exact source spans, adds conservative plain-text opening heading candidates, surfaces invoice amounts above a linked explicitly labeled contract authorization without inferring payment or wrongdoing, and labels the original report as rule-based/no AI analysis. The actual generated visual and parsed Word report from the four-file smoke fixture now show three request items, the $150 difference, and the lack of a production reference for PV-400. Local 22 hybrid/HTTP tests passed, as did 73 original reconciliation tests, 106 report tests, and 13 classifier tests. Those original self-tests now run in CI, alongside the improved Docker smoke assertion. Browser and Docker CI pending. The earlier deployed candidate is unchanged while the user tests the separate AI workflow.

## AI credential input and role handoff (2026-12-28)

During the live test, the base upload form disabled every input element on the page, including the later AI operator credential and consent controls. Refreshing in the same session allowed the completed extraction to be selected again. The cloud follow-up now scopes upload locking to upload inputs, preserves access to the AI controls after processing, and suggests AI document roles from the user's already-confirmed upload categories (correspondence maps to production evidence). Roles remain editable and preflight still requires explicit selection and operator authorization. Local 22-test backend and HTTP suite and JavaScript syntax checks passed; a browser regression exercises the actual combined upload/AI interface. No external calls or deployment.

## Live AI report evaluation and presentation overhaul (2026-12-28)

The first live one-call synthetic AI report identified all three requests, the unproduced payment voucher/proof, and the $150 (12.5%) invoice/contract variance, with no unsupported finding of payment or wrongdoing. Its Word export was not acceptable: raw Markdown headings and tables, long hash IDs, repeated limitations, and an unrecognized natural line-citation format. It also overstated "fully produced" despite unverified completeness. The revised renderer converts Markdown to genuine editable Word tables (landscape reconciliation matrix), uses native headings and source filename aliases with a full ID register, and compresses repetitive technical appendix material without removing the full JSON ledger. Production status display qualifies record identification; original AI wording remains in the ledger. A re-render of the actual four-record synthetic report passed table and page layout inspection and was delivered to the user. The new citation checker recognized all 27 explicit natural-format locator references in that report against the exact four synthetic files, with zero unresolved locators; this does not establish factual entailment. Copy-fee keyword screening no longer confuses payment evidence with public-record copy fees.

The preliminary report now summarizes recognizable labeled facts (e.g., contract/invoice amount, parties/identifier/date and express payment limitations) with exact source evidence; unfamiliar content clearly remains pending semantic AI review instead of pretending excerpts are a substantive summary.

## Contract term and renewal follow-up

Added deterministic review of explicitly dated past expiration or mandatory renewal clauses, exact related contract identifiers, automatic-renewal language and potential renewal/extension instruments. When no identifiable related instrument appears in supplied extracted text, both nonrenewal and incomplete production remain hypotheses, along with unrecognized/automatic extension possibilities. Reports retain the dated clause, assessment date, references and proposed follow-up. This does not establish a legal violation, nonrenewal or withholding. A synthetic scenario verifies past versus future dates, matching and nonmatching renewal candidates, and automatic renewal. Twenty-five local hybrid/HTTP tests and the original 106 report self-tests passed; the running server smoke verified the actual formatted preliminary Word report. Browser/Docker CI pending. No additional live calls or deployment.

## General discovery, two timelines, and formatted PDF/browser reports

User requested open-ended investigative reasoning, not a closed discrepancy checklist. The request packet now contains a clearly separated investigative method (not evidence) prompting discovery of responsive records, people/roles, dates, blank signature fields, redactions, missing attachments, related records and other discrepancies; counterevidence and alternative explanations are required. This additional guidance has not yet been live-tested with the configured Dify model. Independent textual review hints preserve exact source spans for explicit name/role labels, blank field and redaction markers, and references to related records. Visual blank signatures/redactions not represented in extracted text remain manual-review issues, not asserted findings.

Two source-cited timelines now distinguish underlying factual/transaction events from request, correspondence and production dates. Uncertain relevance, ambiguous numerical dates, and month-only mentions are retained separately rather than dropped. The small four-record synthetic case correctly identifies contract effective date and invoice date separately from the dated request and response; it does not infer transmission or receipt. Full entries are in the JSON ledger; the human report discloses display limits for unusually large timelines.

The browser and PDF now render the actual Markdown reconciliation/inventory tables as formatted tables, using display filenames rather than internal hashes. PDF wide tables use landscape pages. The human-facing report also qualifies the potentially misleading model label “fully produced” while preserving original wording in the ledger. A local visual inspection of the actual synthetic PDF sample confirmed legible headers and the seven-column reconciliation matrix. Twenty-six local backend/HTTP tests pass; release browser/Docker CI pending.

## Second live synthetic AI report and guided preview

The user supplied the second live Word report after deploying 2d99177. It had real editable inventory/reconciliation tables, sensible substantive summaries, both source-cited timelines, correct $150 discrepancy, missing payment voucher/proof, and an independently generated signature/execution review lead. The underlying chronology included contract effective and invoice document dates; the records-investigation chronology correctly distinguished request and response document dates from transmission. Remaining defects: the AI labeled the absent voucher/proof as partially produced because correspondence referenced them, used backtick-wrapped source citations not recognized by the previous verifier, and some Word timeline rows split across pages.

The follow-up candidate adds filename and inline-code citation verification with ranges and grouped locators, rejects unknown filename references, independently flags contradictory partial-production statuses while preserving the original model wording, strengthens the open-ended investigation guide, improves table column widths and row pagination, and removes inline-code markers in document exports. The new model guidance remains live-unverified.

A separate `/guided` preview now implements a three-step cloud workflow: upload roles once, automatically prepare available evidence, then authorize live analysis and download the report. A public fictional example requires no credentials or AI call. Authorized AI retains the access code, explicit consent and call allowance; no fee or external processing is initiated by the demo. The existing workbench remains accessible. Local 27 tests and actual server smoke including the guided route passed; combined browser/Docker tests are pending. No new paid model calls or production deployment.
