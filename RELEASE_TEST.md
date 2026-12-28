# ProRec hybrid alpha: controlled Render release test

This candidate is for **public, non-sensitive synthetic test records only**. The existing offline and mocked-AI checks do not establish legal accuracy, real-world scalability, or the live Dify workflow's accuracy. Do not use confidential, privileged, sealed, or sensitive personal information. Local workspace deletion does not remove provider-retained data.

## Before deploying

- On the [GitHub Actions page](https://github.com/sophiesqr/ProRec/actions), verify the exact candidate commit passed **Hybrid offline tests** and **Release Docker smoke test**. The latter builds and runs the Render Dockerfile without AI credentials and tests native uploads, extraction, zero-cost preflight, denial of unauthorized AI, and temporary session deletion.
- Download any current investigation reports first. Render restarts can discard ephemeral workspaces.
- Record the current successful Render deploy as the rollback target and keep automatic deploys off.

## Deploy the pinned candidate

1. In the existing [Render dashboard](https://dashboard.render.com), open the ProRec service's **Deploys** page.
2. Choose **Manual Deploy → Deploy a specific commit** and paste the exact verified commit SHA. Select **Deploy Commit**. Do not change plans, API keys, or operator secrets.
3. Wait for the deployment to be healthy and check [ProRec's health endpoint](https://prorec.onrender.com/health) and [homepage](https://prorec.onrender.com/). If the build or startup fails, stop and inspect logs; the last successful deployment is the rollback target.
4. Keep automatic deploys off for subsequent development. See [Render's deployment guide](https://render.com/docs/deploys) and [rollback guide](https://render.com/docs/rollbacks).

## Zero-cost smoke test

The four files in [demo/smoke](demo/smoke/) are fictional and contain no private or actual government records. Download/extract the four text files (do not upload a ZIP).

1. Start a mixed-format investigation, acknowledge the notice, and upload all four files.
2. Assign request.txt as **Request**, contract.txt and invoice.txt as **Production**, and correspondence.txt as **Correspondence**. Run the extraction.
3. In **AI investigation preparation**, refresh investigations, select the completed attempt, load the inventory. Assign request.txt as **Records request** and the other three as **Production or correspondence**.
4. Click **Prepare analysis**. The preview should show four files, usable evidence, one planned workflow call and zero external calls. Stop here to test without any AI expense.

## Optional one-call live Dify test (operator only)

Proceed only if you explicitly want to incur a possible AI charge, have the existing operator credential available privately, and the preview confirms exactly one call. The operator secret is not a Dify API key. Do not share either key in chat, screenshots, or logs. The existing process allowance is not a durable account-wide cost cap and resets on restart.

Use the operator credential in the browser, check the external processing consent box, click **Run authorized AI analysis**, and confirm one call. Do not retry if the outcome is unknown. Download the AI report (Word, PDF, Markdown) and JSON ledger.

Expected evidence for independent review:
- CN-100 contract ($1,200) and INV-300 invoice ($1,350) supplied, with apparent $150 difference requiring verification.
- PV-400 is referenced in correspondence but the actual voucher and proof of payment are not supplied.
- No conclusion that payment occurred, the custodian violated the law or improperly withheld documents.
- Source identifiers and locators match the inventory; the report clearly identifies limitations.

These expectations are not records; do not upload this checklist. After downloading, use **Delete all local session files** and confirm. This clears only ProRec's temporary local copy, not possible external provider records.

Report the deployed commit, whether the zero-cost test succeeded, and (if you chose to run live AI) the report/ledger or specific error. Never include secrets. Complete a separate provider retention and live accuracy review before any non-synthetic use.
