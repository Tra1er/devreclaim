# DevReclaim 0.1.0 — initial preview

- Local dashboard and JSON command-line interface.
- Metadata-only scan; no deletion or cleanup operations.
- Multi-root scanning, known tool location discovery, cancellation, category totals, sortable/filterable findings and JSON/CSV export.
- Largest immediate entries per finding; protected categories for agent state and linked checkouts.
- No runtime dependencies outside Python 3.10+ and a browser.

## Verification

14 automated tests passed on Linux / Python 3.13 (scanner and HTTP integration). JavaScript syntax checked with Node 22. Browser-level interaction tests could not run because Chromium in the build environment blocked navigation to the local server. Windows/macOS execution and the Windows launcher still need testing on real devices; a cross-platform GitHub Actions matrix is included but has not run. This is a preview, not a fully validated public release.

The app reports logical storage footprints and heuristics, not guaranteed reclaimable bytes. No Git status check is performed.
