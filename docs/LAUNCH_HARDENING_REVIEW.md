# Board review: launch hardening (branch `harden/global-launch`, 2026-12-12)

## Verdict
Ship to staging first. These changes make production fail loudly instead of degrading silently, so **Railway must have `SESSION_SECRET` (and ideally `TOKEN_ENCRYPTION_KEY`) set before deploy**, or the app will refuse to start. That is intended.

## What changed
| Area | Before | After |
|---|---|---|
| OAuth token encryption | Fell back to a key hard-coded in source; malformed key silently ignored | Malformed key is an error; production requires a real secret |
| Session secret | Per-container file in production (logs everyone out on redeploy, breaks multi-replica) | Required in production |
| ERP credentials | `mock_*` client secrets used when env vars missing | Placeholders allowed only outside production |
| Database at boot | Postgres failure silently switched production to ephemeral SQLite (data loss) | Production fails startup; dev keeps the fallback, now logged |
| Error handling | Rollback/session/rate-limiter failures swallowed | Logged |
| CI | No coverage measurement; Python 3.10/3.11/3.12 mixed | 78% coverage gate; Python 3.12 everywhere |
| Frontend | One 4,486-line page mixing marketing and app at `/` | New scroll-animated landing at `/`; app at `/app`; old `/?verify_email=…` links forward via 307 |
| Tests | 154 passed, 1 skipped (SAML test never ran: `cryptography` missing locally) | 171 passed, 0 skipped |

## Verified
- Full suite: 171 passed.
- Browser: landing renders on desktop and mobile (no horizontal overflow, no console errors); counters, doodle strokes, sticky steps and ticker animate; reduced-motion supported; legacy email link redirects to `/app`.

## Test isolation (fixed)
`tests/conftest.py` points the portal DB (`MARKETLENS_DATA_DIR`), scraper output (`VALUCORE_INBOX_DIR`, `VALUCORE_INPUTS_DIR`) and benchmark reports (`VALUCORE_BENCHMARK_DIR`) at a per-run temp dir. Three tests that bypassed this were fixed (benchmark paths, an `os.environ` wipe, and `discover_and_run` without a workspace). Verified: full suite leaves `benchmarks/`, `client_inbox/` and `inputs/` byte-for-byte unchanged.

## Known gaps (not done)
- Git-ignored build output (`outputs/`, `artifacts/`, `client_outbox/`, `data/lake/snapshots/`) is still written by some tests; harmless to git but not yet isolated.
- ~25 swallowed exceptions remain outside the portal (ingestion, telemetry, datalake).
- Dependencies unpinned; client spreadsheets still committed; `print()` in library code.
- Coverage still thin for SAML (21%), mailer (24%), ingestion API (35%).

## Security audit (2026-12-12)
The tools were chosen by GitHub adoption and fit for a Python service:
- **Semgrep** (18k stars), with the OWASP Top 10, secrets and Python rule packs.
- **Bandit** (8k stars), PyCQA's Python static analyser.
- **pip-audit** (PyPA), which checks dependencies against known CVEs.

Gitleaks and Trivy are standalone binaries and were not downloaded in this pass.

**Fixed**
- **CRITICAL: SAML login bypass.**
  - Outside production, SAML accepted any response that contained 64 or more bytes of fake "signature". Anyone could sign in as any user of an SSO organisation.
  - On a new host where `APP_ENV` was forgotten, that applied to the live site too.
  - The fallback is removed. Verification now always uses `signxml` (added to `requirements.txt`) and fails closed.
  - Identity is read only from the signed XML, which blocks XML signature wrapping.
  - The tests now sign real responses, and check that replayed, tampered, forged and wrong-domain responses are refused.
- **HIGH: production detection.** It was copied into 10 places and only recognised Railway. It is now one helper, `src/runtime_config.is_production`, which also recognises Render, Koyeb, Fly and Hugging Face. Secure cookies, masked errors and hidden docs can no longer silently switch off after a host move.
- **MEDIUM: trusted origins the project does not own.** CORS trusted `marketlensanalytics.in` and `valucore.ai`, and nobody here owns those domains. Whoever registers them would become a trusted origin. They are replaced by `valucore.onrender.com`.

**Reviewed, no action:**
- Bandit B104 (binding to `0.0.0.0` is required in a container).
- B310 (fixed HTTPS LLM endpoints).
- B314 (stdlib XML after a DTD rejection).
- Semgrep hits on the internal SQLite `PRAGMA` (built from ORM metadata) and a log line that contains no secret.
- pip-audit found no known CVEs.
