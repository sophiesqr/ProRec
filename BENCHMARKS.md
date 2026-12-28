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

### Preliminary extraction microbenchmark — 2026-12-28

Executed in a separate Linux assistant sandbox, not Render, using a small standalone reproduction of the current OCR decision and cloud raster logic. One run per mode, 10 synthetic pages per workload; not the repository benchmark runner or full pipeline.

| Workload | Comprehensive seconds | Screening seconds | OCR calls before/after | Expected IDs recovered |
|---|---:|---:|---|---|
| Digital with decorative images | 8.399 | 0.041 | 10/0 | 10/10 both |
| 80% digital, 20% scanned | 9.124 | 1.833 | 10/2 | 10/10 both |

Mixed workload speedup: 4.98x. This is a preliminary microbenchmark, not evidence of production throughput or full extraction accuracy. Image-only evidence on text-bearing pages was not tested. Formal release protocol remains NOT RUN.
