# ProRec | Public Records Investigation & Reconciliation

**Legal AI engineering portfolio · Experimental public alpha**

[![Live application](https://img.shields.io/badge/Launch-ProRec-2563eb)](https://prorec.onrender.com)

**[Launch the interactive application](https://prorec.onrender.com)** · [Original synthetic demonstration](https://sophiesqr.github.io/ProRec/)

ProRec is a Python-based document intelligence and evidence reconciliation prototype for public records investigations. Developed from LexAudit, it focuses on traceable findings, document extraction and human-verifiable review rather than unsupported conclusions.

## Architecture & workflow

```mermaid
flowchart TD
 A["Public records upload"] --> B["File validation and identification"]
 B --> C{"Extraction route"}
 C --> D["Native text and structured data"]
 C --> E["PDF image OCR · Tesseract"]
 D --> F["SQLite evidence index"]
 E --> F
 F --> G["Document intelligence"]
 G --> H["Cross-record reconciliation"]
 H --> I["Source-linked findings and reports"]
 I --> J["Human verification"]
```

## Engineering capabilities

- Mixed-format ingestion: PDF, DOCX, XLSX, CSV, EML and TXT.
- Native text extraction and OCR for scanned PDF pages.
- Evidence indexing, source quotations and document-level traceability.
- Entity and date extraction, request screening and discrepancy review.
- Investigation reports and review workflows.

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

Development uses synthetic records and controlled benchmarks. The hosted alpha accepts public, non-sensitive records; never upload confidential, privileged, sealed or sensitive personal information. OCR and unfamiliar layouts can cause missed findings. Extraction failures may stop an investigation. Large-production capacity and performance are not yet validated. The hosted service uses temporary workspaces and allows one active analysis at a time.

ProRec does not certify request fulfillment, legal compliance, bank settlement or wrongdoing. It is not legal advice. Independent human verification is required.

No open-source license has been selected.
