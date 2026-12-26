# Phase 4 | local acceptance and rollback

Decision for maintainer: retain both existing defaults. Permit isolated synthetic review only. Base 72e43f9. Python consent timestamps can include fractional milliseconds. The original candidate rejected such sessions. The reader now rounds down before the existing expiry checks. This never extends the deadline.

## Reproduce
Use the existing project Python environment, Node 24, installed Edge and locked local modules. The sparse worktree needs Dashboard/dashboard_ui.py, web assets, tracked Python/JS/CJS/CSS sources, knowledge index and manifest, and first_agent/vendor/eva/policy_config.json. No runtime or account files required. Run from AI_Banking_Agent_1120.ver1 with the project virtual environment active.

    cd phase1
    npm.cmd run build
    node model.mjs
    node test.mjs
    python -B -X utf8 dashboard_check.py
    python -B -X utf8 accept.py

For a quick isolated browser rehearsal run the build and accept.py browser, then dashboard_check.py. Both open private headless contexts and stop their own temporary loopback servers. The banking harness uses IntegratedService and make_server directly, skipping model bootstrap. The news response is synthetic and outbound endpoints are blocked. Do not point these tests at a running service. No permanent demo server is needed.

## Evidence boundaries
Strict builds, synthetic Edge read parity, 192 publication states, 1331 three-request sequences and 160 Dashboard visibility states. The finite checks cover only predicates and the request factory. GET counts vary with browser timing. Dashboard tests navigate all original pages and the wrapper with all four summaries disabled, then exercise matching, selection, stress, activity, isolated sessions, pause, recovery Markdown and 10 vs 9.99 percent quota. A first immediate shutdown probe raced process teardown. The check now waits for port release. Existing classic fixture incompatibility remains.

The 14 integrated cases include Edge on both entries, expired read and approval, same-session changed account key replay, another session attempting execution, changed intent, denial, audit and output failures, concurrent and sequential retries, restart and discarded response body after HTTP headers. Account-key substitution is a synthetic DB fixture, not an end-to-end account login. For a 30000 minor-unit debit the balance drop equals external outflow with no additional fee. No nonzero fee schedule, pre-commit disconnect, full ledger proof, concurrent account switch guarantee or production data verified. The integrated Edge comparison checks total, available, each monthly name and amount, panels and rollback. It does not establish live quote or projection accuracy.

## Release checklist
Keep Python, Guardian, launcher, index and Streamlit entry unchanged. Review source diff and lock integrity. Rebuild readonly.js and dashboard.js locally from source. Keep bundles, node_modules, logs and DBs outside commits. Before any default change require independent approval, full legacy write and advanced projection parity, account epoch binding, fee reconciliation, recovery replay, classic compatibility and operational sign-off. No cutover executed.

To back out, return to / and use Dashboard/dashboard_ui.py. Preserve active recovery context before leaving a Streamlit session. For partial rollback use repeated off parameters on /readonly.html for profile, budget, plan, market, chart, news, review or on the Dashboard wrapper for overview, matching, stress, activity. A disabled panel still has a link to the original workspace. Never copy test databases or replay uncertain financial requests during rollback.
