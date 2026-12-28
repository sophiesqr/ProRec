# ProRec performance acceptance protocol

Status: proposed targets, no measured results yet.

## Workloads
Use entirely synthetic labeled records with unique IDs and separate ground truth. Test 10, 50, 100, 250, 500 and 1000 documents. Include native PDFs, scanned PDFs, mixed PDFs, DOCX, XLSX, CSV, EML and TXT. Record page count, OCR page count, input bytes, unique hashes, format distribution and request count. Test distinct documents rather than relying on duplicate copies. Include deliberately malformed files in separate resilience trials.

## Measurements
Record commit, hardware, runtime, OCR version, cold/warm cache, upload time, ingestion time, reconciliation time, report generation time, total wall time, peak memory (including OCR subprocesses), CPU usage, pages/sec, extraction failures, citation accuracy, request matching precision/recall and missing-record lead precision/recall. Run each workload three times and report median and worst observed values. Never treat skipped or failed extraction as success.

## Proposed wall-clock targets
For a controlled workload averaging 3 pages per document, with mixed workload containing 20% scanned pages, on the current 1 CPU / 2 GB Render service:
| Documents | Native | Mixed |
|---:|---:|---:|
|10|15 s|60 s|
|50|60 s|300 s|
|100|120 s|600 s|
|250|300 s|1500 s|
|500|600 s|3000 s|
|1000|1200 s|6000 s|

Targets are provisional and must be revised using measured baseline data. Upload time is reported separately. Fully scanned and unusually large workloads are separate stress tests, not subject to these provisional targets.

## Release gates
- No process OOM or unexplained termination on the supported 500-document workload.
- Every input accounted for as extracted, partial, failed or explicitly unsupported.
- No silent omissions or unsupported legal conclusions.
- Verify all emitted source citations against extracted evidence; independently sample OCR against originals.
- Compare request matching and gap detection against separate ground truth; report regressions relative to baseline.
- Test interruption, browser disconnect, duplicate uploads and incremental supplemental production.
- Do not claim resumability or persistent storage until demonstrated.
- Publish raw measurements and environment details; mark unrun cases as NOT RUN.

## Results
NOT RUN. This protocol does not establish application performance.

### Verification correction
Previously listed 10-page microbenchmark timings have no reproducible run log available for independent verification. Withdraw those numbers from performance claims until rerun.

### Native PDF benchmark
Run `python benchmark_hybrid.py --sizes 10 100 500 --repeats 3` or use the Native PDF scale benchmark GitHub Actions workflow. Each workload contains three native-text pages per unique synthetic PDF, including one request document. It verifies identifiers against their actual source page and measures ingestion, batch planning, retrieval and statutory issue spotting. Raw JSON measurements are printed in the workflow log. No live AI calls, browser upload, scanned-page OCR, report export, or Render hardware performance is measured. Linux peak RSS figures are separate self/child high-water marks, not combined process-tree memory and not isolated per repeat. Results recorded below.

### Measured baseline — 2026-12-28

GitHub Actions [run 52351407305](https://github.com/sophiesqr/ProRec/actions/runs/52351407305), commit `8c83a10f0212e5337032bf656a90730fd51b5581`. Linux Azure runner, four reported CPUs, Python 3.12.16. Three trials per workload. All assertions passed; no external workflow calls.

| Documents | Pages | Ingestion seconds (three trials) | Median planning seconds | Median index/retrieval/screen seconds | Recovered IDs per trial | Batches |
|---:|---:|---|---:|---:|---:|---:|
| 10 | 30 | 0.199 / 0.670 / 0.436 | 0.002 | 0.004 | 30/30 | 1 |
| 100 | 300 | 0.611 / 0.592 / 0.614 | 0.125 | 0.146 | 300/300 | 1 |
| 500 | 1500 | 2.400 / 2.312 / 2.340 | 0.652 | 1.289 | 1500/1500 | 5 |

500-document corpus approximately 1.11 MB. All 1497 production units planned; targeted synthesis selection included 321 and omitted 1176. Selection is not exhaustive, and no global absence or fulfillment claim is supported by retrieval alone. Peak reported self RSS 88080 KiB and child RSS 87228 KiB across the run; these are separate high-water marks, not combined memory. These results are not a benchmark of full investigations, OCR, AI accuracy, Render, browser uploads, or report export. Formal production release protocol remains incomplete.

## Native PDF visual-layout holdout (fictional, offline)

Run `python benchmark_layout_review.py`. The 100-page controlled fixture contains 20 apparently empty signing lines, 20 typed-signature examples, 20 opaque rectangles over dummy text, 20 visible white-on-dark table headers, and 20 ordinary pages. Local results: 20 signing-line leads, 40 dark-region candidates (including ordinary design), all 20 visible headers preserved and all dummy concealed strings excluded from extracted text. The result is not a real-world precision, OCR, or model-quality benchmark; layout candidates require visual verification.

## Mixed-format investigative holdout — 22 fictional files

Run `python benchmark_mixed_investigation.py` (requires Tesseract English and Python dependencies). `--output NEW_FOLDER` saves the fictional upload corpus under `records/` and a separate 12-item reviewer rubric outside that folder. Never include the rubric in a model's source packet. The release Docker smoke workflow runs the offline assertions.

The fixture contains one request, agency correspondence, contracts and amendment, invoices, an XLSX payment ledger, CSV reversal confirmation, an inspection, redaction/attachment leads, a draft renewal, unrelated auto-renewing contract, an image-only PDF, an ambiguous date, and one deliberately unreadable PDF. The gold rubric distinguishes reversed duplicate payment from net expenditure, draft renewal from execution, and unresolved record search from withholding. It scores a separately run AI draft only by independent review of the actual cited originals (maximum 24 points, with critical errors separately reported).

Local offline check: 22 files accounted for; 21 with usable text (16 complete, 5 review), 1 failed; 57 usable production units, 1 OCR unit; 21 underlying date candidates (including 6 explicit spreadsheet/CSV transaction entries), 5 public-records process dates and 1 ambiguous date for review; 6 text discovery signals and 8 shared identifier groups. Assertions verified scan date/identifier, ambiguity disclosure, process dates, several gap leads, renewal candidates and exact excerpts. No model was called, no AI substantive findings scored, and no inference is made about real-world accuracy or throughput.

## Searchable OCR-layer reuse — fictional screening benchmark

Run `python benchmark_searchable_ocr.py`. Eighteen synthetic image-bearing PDF pages: 16 sparse but genuinely searchable OCR text layers, one image-only page and one full-page image with a visible text heading. The previous threshold-only screening ran OCR on all 18 pages; adaptive screening reuses the 16 searchable layers, still OCRs both remaining pages, and records all 18 as review-required. On a local cloud development computer, previous screening took 7.999 s and adaptive screening 0.944 s; all 18 exact identifiers recovered in both. This is a controlled fixture, not a real-record accuracy, Render performance or skipped-image completeness guarantee. Comprehensive mode continues to OCR all image-bearing pages.

### Searchable-first page policy

The default was then simplified at user request: any usable searchable text is kept without a word-count threshold, including short pages. In the same single 18-page fictional PDF, 16 searchable OCR layers and one mixed page with an extractable visible cover label were reused; only the completely image-only page was OCRed. Previous threshold-only screening: 18 OCR calls and 8.805 s; searchable-first: 1 OCR call and 0.449 s. The 17 searchable-or-OCR-covered receipt identifiers were recovered; the mixed page's image-only receipt identifier was intentionally not recovered because the page had a searchable cover label and was flagged. This is the tradeoff of the requested default; inspect flagged pages or use comprehensive OCR if needed. Both timing and recoveries are controlled synthetic results, not estimates for actual files.

### Structured financial review

The 22-file offline holdout now asserts a signed-row calculation for a fictional invoice: two positive entries totaling 15,000, an exact referenced reversal of -7,500, recognized net 7,500 and zero difference from the labeled invoice amount. The separate bank-confirmation file is not added to the register. Pending and unsupported rows are excluded and disclosed; duplicate transaction IDs suppress arithmetic. This is source-linked candidate arithmetic, not proof of payment, absence of overpayment or AI reasoning accuracy.

### Explicit procurement chronology

The 22-file fictional holdout checks that the dated purchase-order record precedes a related recorded approval by eight calendar days, linked only by the shared contract identifier. A separate regression includes a directly linked earlier approval and verifies that the report retains this counterevidence. Ambiguous multiple orders and draft approvals do not establish a timing lead. This does not establish whether procurement was authorized or lawful.

## Downloadable manual holdout — 24 fictional records

[Evidence ZIP](demo/ProRec_Fictional_24_Records.zip) | [Separate reviewer workbook](demo/ProRec_Fictional_24_Reviewer.xlsx). The expanded 22-record holdout adds a Word supplemental request with a numbered definition and four independently numbered requested items (explicit restart), plus a PDF with native, searchable OCR-layer and image-only pages. Unzip the evidence ZIP, select files in the Request/Production/Correspondence folders as labeled, and keep the workbook out of the AI evidence packet. One intentionally unreadable PDF is included to test transparent coverage limitations. No new deployment is required to download the pack.

The workbook has 14 source-based evaluation items (0–2 each; score out of 28 only when complete) and six separately reported critical-error checks. Model quality is **not measured** by fixture generation or offline tests. Live AI use requires explicit consent and call-budget approval. Rebuild with `python benchmark_manual_pack.py --build NEW_FOLDER`; verify the committed pack with `python benchmark_manual_pack.py --verify demo`. Verification checks the 24 exact file names, 2 requests, 18 productions, 4 correspondence files, one failed PDF, exact three mixed-page markers and methods, four numbered request candidates and one definition context candidate, and the separate workbook structure. No external AI calls.
