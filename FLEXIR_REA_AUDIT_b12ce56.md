# FLEXIR.AI release audit | 26 December 2026

**Recommendation — hold wallet releases until findings 1 and 2 pass PostgreSQL regression tests.** Correct the Docker context before building from a developer machine. These are source findings. No customer loss or published data exposure was established.

## Scope and evidence

Local main and remote HEAD matched b12ce5690873ac6adf2106decdbd346aba7a777c. The only tracked local edit before inspection was PROGRESS.md. The untracked AGENTS.md and earlier FLEXIR_DEEP_AUDIT_REPORT.md were outside the release archive. REA 6.8.0 inspected a temporary git archive of HEAD. SHA-256 e83d2d7ec95b758911cf74a2dba0c58200f158879990d5e0cf3957f581c93d16. See REA-b12ce56.json.

REA reported one completed manifest step, 364 nodes, 363 edges and zero contradictions. No separate source_complete field was present. Independent ZIP CRC verification passed and the non-directory member set matched all 285 tracked paths. The manifest describes packaging only. Findings below come from reviewing code and configuration.

## Findings in priority order

### 1 · High · A wallet debit can survive an unsuccessful unlock

api/v1/applications.py lines 2302–2338 calls deduct_vacancy_credits before saving the entitlement. services/credit_service.py lines 69–91 commit the debit immediately. The manager branch can commit again. A failure between these commits can leave a partial purchase. Return values are also ignored in this branch.

Make the route own one transaction. Flush ledger entries, check each result, save the entitlement and commit once. Dispatch email afterwards. Test by forcing a save failure after each debit. Reload in a fresh session and assert unchanged balances, no new ledger entries and no unlock.

### 2 · High · A duplicate unlock can be billed twice

api/v1/applications.py checks is_unlocked at 2092 before locking the user at 2135. Refreshing the user does not refresh the earlier application decision. Two overlapping requests can both observe a locked application and proceed to the paid branch when the wallet covers both. The first debit also releases the user lock. This is a concurrency risk inferred from code, unconfirmed on PostgreSQL.

Use consistent lock ordering, refresh the application under lock and recheck entitlement before charging. Give each purchase component a unique ledger operation key. In two independent PostgreSQL sessions request the same bundle concurrently. Assert exactly one debit per component and identical entitlement responses. Repeat for the first free unlock.

### 3 · High for local builds · Unnecessary private files in Docker context

Dockerfile line 28 copies the entire context. The root .dockerignore excludes .env but omits production_keys.env and fexr_local.db. Both filenames exist locally and neither was in the Git archive. A Docker build from this directory can include both in an image layer. File contents were not inspected. A clean Git build has a different context.

Prefer copying only required runtime folders. Exclude *.env, .env.*, *.db, dependency trees and build outputs. Verify with harmless sentinel files in a clean build fixture. Check prior image provenance before deciding if any credentials require rotation.

### 4 · Medium · Database outages can look healthy

main.py lines 47–50 log initialization errors and continue. Lines 157–166 always report a connected database. Dockerfile line 38 and render.yaml line 24 use /health. A deployment can pass this check while database-backed requests fail.

Keep a process liveness endpoint and add a bounded database readiness query. Point deployment readiness to it. Verify 503 during a simulated outage and 200 after recovery. Alembic has one head, e2f3a4b5c6d7. Migration execution was not tested.

### 5 · Medium · Monthly checkout wording needs a provider-specific check

frontend/src/components/PaymentModal.tsx lines 86–95 and 407 describe monthly benefits. services/payment_service.py line 362 uses one-time Stripe payment mode. Lines 941–958 extend access by 30 days and award 20 contacts. No separate tier_unlimited caller was found by literal search outside the modal in frontend/src. Public availability and recurring billing are unverified.

If offered as a pass, state the expiry and manual renewal before checkout. If recurring, verify sandbox purchase, renewal, cancellation, refund and duplicate event handling for each enabled provider. Check that each paid period receives one bonus.

### 6 · Medium · Repository automation does not run the release checks

The only checked-in GitHub Actions workflow is .github/workflows/keep-alive.yml. It schedules a ping. External CI was not assessed. Add pull-request jobs for pytest, frontend type checking, lint and build, plus PostgreSQL transaction tests and migration checks.

## Verification record

- Backend — python -m pytest -q --tb=line passed 251 tests with four warnings in 103.78 seconds. Three warnings reference the deprecated Starlette 422 constant at api/v1/applications.py line 849. SQLite fixtures do not establish PostgreSQL lock behavior.
- Frontend — TypeScript no-emit check passed, Next lint reported no warnings or errors, and production build completed. A literal internal href comparison found no unmatched paths among the checked links. Dynamic navigation and visual behavior remain untested.
- No live charges, deployments, customer database checks, browser journeys or external integration certification. No application changes. Review focused on billing, entitlements, packaging, readiness and release checks. This is not a line-by-line certification of every module.
