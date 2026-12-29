# ProRec | Public Records Investigation & Reconciliation (Experimental)

[![Launch guided ProRec](https://img.shields.io/badge/Launch-guided%20ProRec-205d62)](https://prorec.onrender.com/guided) · [Interactive fictional investigation](https://sophiesqr.github.io/ProRec/) · [Advanced workbench](https://prorec.onrender.com/)

ProRec is a Python-based legal-AI and document intelligence prototype for public records investigations. Developed from LexAudit, it reconciles request scope with the supplied production, helps surface discrepancies and related records, and presents traceable investigative findings for independent human review.

## Explore the workflow

```mermaid
flowchart LR
    A["1. Upload<br/>requests · records · correspondence<br/>optional matter and delivery notes"] --> B["2. Review files<br/>extraction · OCR · coverage"]
    B --> C{"Usable source<br/>evidence?"}
    C -- "Review exclusions" --> B
    C -- "Ready" --> D["Authorized AI analysis<br/>batch reading + synthesis"]
    D --> E["Request reconciliation<br/>source-linked discrepancies"]
    D --> F["Evidence discovery<br/>people · dates · references"]
    E --> G["3. Read seven-section report<br/>source-linked assessment + gap checklist"]
    F --> G
    G --> H["Export Word / PDF<br/>tables · visual timelines · relationship map"]
    G --> I["Evidence workbook + ledger<br/>full summaries · citations · retained drafts"]
    I --> J["Save matter index<br/>historical versions · file fingerprints"]
    J -. "Continue in a new session" .-> A
    G -. "Same-session supplement" .-> A
    classDef upload fill:#e2eef2,stroke:#205d62,color:#20334c
    classDef analyze fill:#fff0cf,stroke:#a56b19,color:#20334c
    classDef output fill:#ddefe8,stroke:#205d62,color:#20334c
    class A,B,C upload
    class D,E,F analyze
    class G,H,I,J output
```

### Guided workflow in practice

1. Add requests, productions and correspondence once. Optionally enter matter details and group supplied records by reported delivery event, custodian, request, date and basis. Delivery metadata remains local and unverified.
2. Review extracted files, extraction gaps and estimated workflow calls. Open a free local evidence preview and download its detailed workbook before deciding whether any live AI is useful. Choose full analysis when final synthesis is configured, all-batch reading with a local comparison when it is not, or an explicitly limited one-call focused review. Live external AI requires authorized access and explicit consent.
3. Read the seven-section investigative draft, compare original requests with review leads and source citations, and download Word, PDF, a searchable Excel evidence workbook, or an offline clickable verification report. The original-request matrix distinguishes verified coverage (not independently determined), separately reviewable custodian assertions, draft labels and review flags.
4. Add supplemental records to a new same-session revision while preserving prior records, categories and reports. Unchanged extraction is reused where possible; new live AI still requires separate consent and allowance. Compare exact original request anchors and historical draft observations, not automatic closure.
5. **Save matter index for later** before leaving or restarting. In a fresh session, select the JSON index, confirm its exact matter key, and reupload the original files plus any additions. Matching filenames and SHA-256 digests distinguish identical indexed bytes from missing, renamed or changed files. Saved notes and prior draft observations remain historical/unverified. Keep each prior report/index and original files separately. A new filename, duplicate or clearer scan is not proof of a new custodian delivery.

**AI-call allowance:** The optional authenticated **Check available AI calls** button shows the selected plan's call count and remaining process allowance without reserving calls or contacting Dify. A known allowance rejection preserves indexed files and makes no new AI call. If a smaller one-call focused review fits, it is explicitly limited; local evidence review needs no AI. The process allowance is configured by the service operator via `PROREC_AI_RUN_ALLOWANCE` (0–30), is not a provider credit balance, and resets on restart. Save reports and originals before a restart/redeployment; temporary files may be lost. Unknown remote outcomes are never retried automatically.

Open the **[free fictional example](https://sophiesqr.github.io/ProRec/)** to explore 26 fictional records, 14 request items and 242 checked citation locators. Follow a signed amendment that reduces a suspected $1,800 invoice variance to $300, a recorded duplicate payment and its reversal, earlier approval counterevidence, and outstanding renewal and attachment searches. The demo is curated, not a live model response; checked locators do not verify factual or legal accuracy.

### Optional independent model-quality test

- [Download 24 fictional mixed-format source records](demo/ProRec_Fictional_24_Records.zip). Unzip first; upload the two request files, 18 production files and four correspondence files in their matching guided folders.
- [Download the separate reviewer spreadsheet](demo/ProRec_Fictional_24_Reviewer.xlsx). **Do not upload the reviewer spreadsheet to the AI.** It is a 14-finding manual evaluation with six critical-error checks for use only after a separately authorized live run. No live model accuracy has been measured with this pack.

## Report and investigative features

- **Substantive factual assessment:** seven-section presentation: executive summary; production status by request/custodian; inventory and substantive timeline; discrepancies and competing explanations; procedural timeline and applicable law; human review and identity index; targeted follow-up. Original draft blocks, detailed workbook rows and review limitations are preserved. This is presentation, not a guarantee of semantic synthesis or verified legal conclusions.
- **Request-by-request reconciliation:** editable tables, independent numbered request candidates (including supported Word automatic decimal list labels as separately identified metadata) with source-locator retrieval leads, an interactive original-request checklist, exact model-row mapping checks, and a prioritized gap checklist. Missing or ambiguous request citations remain review needs; the checklist does not invent citations or certify fulfillment. All-batch reading produces an investigator-readable local review of selected source-linked substantive batch statements, inventory summaries, request-item candidates, discrepancies and follow-up leads. The exact-wording batch comparison and all original drafts remain in the workbook/ledger; local organization is not final AI synthesis or a consolidated legal or factual determination. The Original request reconciliation worksheet groups only exact original-item anchors, distinguishes linked batch statuses and separate possible-source leads, and never converts batch non-identification into an overall missing-record finding. Distinguish no requested record identified, reference only, incomplete documents, partial answers and issues requiring verification.
- **Evidence discovery:** people and roles, dates, missing fields and attachments, references, contract term leads, repeated file/text content and other potentially relevant discrepancies. Repeated content is flagged, never silently deduplicated from an investigation. AI guidance calls for open-ended investigation beyond predefined rules.
- **Financial review leads:** exact invoice-linked signed register arithmetic, explicit reversal offsets, and repeated-entry flags; separate registers are never summed as if they represented distinct payments. These are source-backed arithmetic candidates, not settlement or legal findings.
- **Procurement chronology leads:** explicit order and recorded approval date comparisons, exact identifier links and earlier-approval counterevidence; not an authorization or legal finding.
- **Two chronologies:** underlying events and public records request/production history, with source locators and uncertain dates retained. User-reported receipt groups distinguish new delivery from a previous, duplicate, clearer or independent copy. No receipt or timeliness inference from upload dates or file fingerprints.
- **Visual analysis:** color-coded gap chart, dated visual timelines and shared-identifier relationship map. Links are candidate connections, not findings of causation.
- **Clickable source inspection:** open cited PDF pages or extracted source units in the same authorized browser session. Highlight exact matching PDF text geometry; scanned pages can use on-demand OCR candidates when confidence and wording match. No highlight is inferred for a paraphrase. Original files are not modified. A downloadable offline HTML verification report captures a bounded set of cited source units and pre-matched PDF overlays, without embedding session credentials or connecting to an AI service.
- **Evidence coverage and citations:** report missing or excluded files/pages and selected-evidence omissions; test explicit source-locator existence. A filterable evidence workbook separates qualified review statuses from original model assertions retained for audit only, and includes detailed source summaries, request reconciliation, dates, people and relationships; the JSON ledger retains complete supporting diagnostics.
- **Optional statutory issue spotting:** Louisiana public records law screening and conditional timing calculations, requiring independent legal review. No automated legal determination.

Recover a previously saved all-batch analysis without additional model calls using `python recover_batch_report.py <saved-ledger.json> <new-output-folder>`. This rechecks exact locator syntax against the retained batch manifests, preserves the raw drafts, and creates a separate rechecked ledger and Word/PDF/Excel review pack. Keep sensitive ledgers private; this does not re-examine original text or page images.

For report design principles and implementation limits, see [REPORT_DESIGN.md](REPORT_DESIGN.md) and [investigative requirements checklist](INVESTIGATION_REQUIREMENTS.md).

## Architecture and validation

| Layer | Technology |
| --- | --- |
| Application | Python; guided browser UI and advanced workbench |
| Extraction | PyMuPDF, Tesseract, pytesseract, Pillow, python-docx, openpyxl |
| Evidence storage | SQLite and structured JSON ledger |
| Analysis | Bounded Dify workflows; rule-based screening; cross-batch reconciliation |
| Report exports | Focused Word and PDF, Markdown, filterable Excel evidence workbook |
| Deployment | Docker, Render |
| Verification | Offline synthetic fixtures, integration tests, browser tests and Docker smoke checks |

View [release test checklist](RELEASE_TEST.md), [hybrid validation history](HYBRID_VALIDATION.md) and [benchmark results](BENCHMARKS.md). The [offline report preview](demo/report_preview.py) exercises report formatting with fictional records and a curated response; it does not invoke external AI.

## Limitations and responsible use

The hosted default extracts any usable searchable text layer directly, without a word-count threshold, and OCRs only pages without usable text. Image-bearing pages with searchable text are flagged: embedded image-only content, stamps or signatures may require visual review or an explicitly comprehensive local OCR pass.

Use only public, non-sensitive records in the hosted alpha. Do not upload confidential, privileged, sealed or sensitive personal information. Conservative local layout screening marks native PDF signature-line/form-field and dark-region/redaction-annotation candidates. Detected obscuration zones are excluded from text-layer extraction; image-only marks, handwriting and unfamiliar layouts still require original-page review. Classification, relevance and model analysis are experimental. For large productions, the main report is a marked focused presentation ranked by references in the model narrative and reconciliation; unshown details stay in the evidence workbook and ledger. Larger productions may exceed a single synthesis context or the current full-review batch limit. For 11–29 production batches, the full-read path reads each batch once and uses one final limited synthesis, avoiding a second paid group-analysis pass. The guided workflow explains the limit and offers an explicitly scoped one-call focused initial review while retaining full local extraction and coverage records. This is not exhaustive and may miss material evidence. The 500-document native-text ingestion benchmark succeeded, but realistic large-production model accuracy and hosted performance remain unverified.

No match is not proof of nonproduction; a reference is not a produced primary record. An invoice is not evidence of settlement. ProRec does not certify fulfillment, statutory compliance or wrongdoing. Independent source and legal verification is required.

No open-source license has been selected.

The live service exposes a read-only [/version](https://prorec.onrender.com/version) endpoint when deployed with build metadata, useful for confirming which commit is running.
