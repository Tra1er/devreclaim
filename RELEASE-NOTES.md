# DevReclaim 0.1.0 — initial preview

- Local dashboard and JSON command-line interface.
- Metadata-only scan; no deletion or cleanup operations.
- Multi-root scanning, known tool location discovery, cancellation, category totals, sortable/filterable findings and JSON/CSV export.
- Largest immediate entries per finding; protected categories for agent state and linked checkouts.
- No runtime dependencies outside Python 3.10+ and a browser.

## Verification

The automated suite contains 14 scanner and HTTP integration tests. GitHub Actions runs the suite on Ubuntu and Windows with Python 3.10–3.13, and checks the browser script syntax and CLI entry point. The release workflow publishes only after this matrix succeeds. macOS testing, browser-level interaction tests and hands-on testing on additional real devices are not included in this preview's CI gate. This is a preview, not a fully validated public release.

The app reports logical storage footprints and heuristics, not guaranteed reclaimable bytes. No Git status check is performed.
