# ProRec | Public Records Investigation & Reconciliation

**Legal AI engineering portfolio · Experimental public alpha**

[![Live application](https://img.shields.io/badge/Launch-ProRec-2563eb)](https://prorec.onrender.com)

**[Launch the interactive application](https://prorec.onrender.com)** · [Original synthetic demonstration](https://sophiesqr.github.io/ProRec/)

ProRec is a Python-based document intelligence and evidence reconciliation prototype for public records investigations. Developed from LexAudit, it focuses on traceable findings, document extraction and human-verifiable review rather than unsupported conclusions.

## Architecture & workflow

```mermaid
flowchart TD
 A["Upload requests, productions and correspondence"] --> B["Validate files, extract text and OCR scanned PDFs"]
 B --> C["Classify records, label contents and index source evidence"]
 C --> D["Analyze request items, scope and date ranges"]
 C --> E["Inventory produced records and agency correspondence"]
 D --> F["Cross-reference requests against production evidence"]
 E --> F
 F --> G["Screen apparent partial coverage, no matches and unresolved dispositions"]
 F --> L["Analyze whether the custodian complied with Louisiana public records statutes"]
 L --> I
 F --> H["Flag inconsistencies, missing components and references to additional records"]
 G --> I["Prioritize investigative leads and draft supplemental requests"]
 H --> I
 I --> J["Draft source-cited investigative report and flag human review"]
 J --> K["Compare supplemental productions in cumulative case snapshots"]
 K -.-> A
```

## Investigative capabilities

- **Upload requests, productions & correspondence:** Original and supplemental requests, produced records, agency responses and related correspondence.
- **Validate, extract & OCR:** Validate files; extract native text and structured data; OCR scanned PDFs; flag extraction failures.
- **Classify records & label contents:** Identify document type, headings, key contents, parties, dates and reference identifiers; index source evidence.
- **Analyze request scope & production coverage:** Identify request items, requested date ranges and record categories; inventory potentially responsive records and agency statements.
- **Cross-reference requests against productions:** Screen each request for related records, apparent partial coverage, no responsive record identified, and unresolved dispositions.
- **Identify gaps, inconsistencies & potential missing records:** Flag missing pages or execution details, earlier versions, conflicting dates or amounts, and references suggesting additional records may exist.
- **Recommend supplemental requests:** Group investigative leads, prioritize follow-ups and draft proposed request language with supporting citations.
- **Verify evidence & draft investigative report:** Compile executive summary, inventory, request-by-request assessment, discrepancies, follow-ups, source citations and limitations for human review.
- **Reassess supplemental productions:** Compare cumulative snapshots where available; identify new evidence and unresolved requests without automatically closing them.

These are rule-based screening capabilities, not definitive legal determinations. Request matching depends on recognizable request structure, identifiers and headings. No match is not proof of nonproduction; apparent gaps are not proof of withholding. Cumulative comparison requires categorized case snapshots. Original-source visual highlighting is not available.

### Louisiana Public Records Law screening

Analyze whether the custodian complied with Louisiana public records statutes. Results are preliminary and require independent legal verification.

## Technology stack

| Layer | Technology |
| --- | --- |
| Application | Python, browser-based interface |
| Extraction | PyMuPDF, Tesseract, pytesseract, Pillow, python-docx, openpyxl |
| Evidence storage | SQLite |
| Deployment | Docker, Render |

## Try the application

Open the live application, acknowledge the experimental-use notice, upload a small set of public, non-sensitive records, and run an investigation. Review findings against original sources and download available reports before leaving.

## Evaluation and limitations

Development uses synthetic records and controlled benchmarks. The hosted alpha accepts public, non-sensitive records; never upload confidential, privileged, sealed or sensitive personal information. OCR and unfamiliar layouts can cause missed findings. The hybrid development branch can continue with usable extracted evidence and a separate coverage appendix even if extraction is incomplete; the deployed application may not yet include these changes. The 500-document native-text synthetic benchmark succeeded, but realistic large-production AI accuracy and hosted performance remain unverified. The hosted service uses temporary workspaces and allows one active analysis at a time.

ProRec does not certify request fulfillment, legal compliance, bank settlement or wrongdoing. It is not legal advice. Independent human verification is required.

For a controlled deployment and synthetic test, see [Release test checklist](RELEASE_TEST.md) and [hybrid validation history](HYBRID_VALIDATION.md).

No open-source license has been selected.
