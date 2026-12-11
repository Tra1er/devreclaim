# DevReclaim

![ DevReclaim — See where your development storage goes. ](docs/aurora-banner.svg)

[Digital Works](https://tra1er.github.io/digital-work-portfolio/) · [v0.1.0 preview release](https://github.com/Tra1er/devreclaim/releases/tag/v0.1.0) · [Download wheel](https://github.com/Tra1er/devreclaim/releases/download/v0.1.0/devreclaim-0.1.0-py3-none-any.whl) · [Download source](https://github.com/Tra1er/devreclaim/archive/refs/heads/main.zip) · [Report an issue](https://github.com/Tra1er/devreclaim/issues)

---

A read-only disk usage scanner for development folders. Find large dependencies, build output, tool caches and coding-agent workspaces before deciding what to remove. Runs locally with Python and a browser.

**Status:** 0.1.0 preview. Automated tests run on Ubuntu and Windows with Python 3.10–3.13. macOS testing remains pending. Browser-level interaction and manual device testing are still recommended before relying on scans for important storage decisions.

## Installation and usage

Requires Python 3.10+ and a modern browser. No third-party Python dependencies.

- **Windows:** download the source ZIP from GitHub and extract it, double-click `Start-Windows.bat`.
- **Optional wheel install:** download the `.whl` from the release page, then run `python -m pip install devreclaim-0.1.0-py3-none-any.whl` and `python -m devreclaim ui`.
- **macOS / Linux:** open a terminal in this directory and run `python3 -m devreclaim ui` (or `./start.sh`).
- **CLI:** `python -m devreclaim scan /absolute/path/to/projects` prints JSON; add `--known` to include detected tool folders.

The dashboard opens on `127.0.0.1` with a randomly assigned port and a local session token. Enter absolute project paths, one per line, optionally select detected tool storage, and start a scan. Try **Sample report** to see a fictional report. Keep the terminal open while using the app; Ctrl+C shuts it down.

## What it identifies

| Category | Examples | Classification |
|---|---|---|
| Dependencies | node_modules near package.json, Python virtualenvs | Reinstall candidate |
| Build outputs | Next.js, Nuxt, Rust/Maven target, Python caches, generated build directories | Review required |
| Tool caches | recognized npm, pip, uv, Cargo cache locations | Review required |
| Agent history | Codex sessions, archived sessions, Claude project history | Protected |
| Agent workspaces | known Codex/Cursor locations, `.claude/worktrees` | Protected |
| Linked checkouts | directories containing a `.git` file | Protected |

Heuristics intentionally err toward manual review. `.git` files may also represent submodules. DevReclaim does not execute Git or inspect commit status. A protected workspace includes nested dependencies in its own total, so findings do not overlap. Recognized protected paths and linked-checkout ancestors remain protected when a nested folder is selected. Always check the surrounding project and never treat a label as permission to delete.

## Features

- Select multiple roots and detected tool directories; nested roots are deduplicated.
- Live file/byte counts and cancellable scans (indeterminate progress because a total is not known in advance).
- Category breakdown, size/date sorting, search, filters, explanations and the ten largest immediate entries per finding.
- JSON and CSV reports. Reports contain local paths; review before sharing.
- Metadata-only scans; no file content reads, deletion, or shell commands. Symlinks, Windows reparse points, cross-device mounts on POSIX and `.git` directories are skipped. No admin access needed.
- Logical byte totals, not disk-allocation estimates. Hardlinks counted once when stable IDs are available. Sparse files, compression, shared blocks and active writes can affect estimates. The first encountered hardlink receives its classification. Up to 5,000 largest findings are exported, with totals covering all findings; diagnostic details are capped at 100 errors.

## Safety and limitations

This is an early **v0.1.0** preview, not a cleanup engine. No claims are made about whether files are unused, uncommitted changes exist, or exact space that deletion would free. Use the original tool's supported cleanup mechanism only after checking what is backed up and reproducible. Scanning is not a security sandbox; avoid untrusted or changing directory trees. Metadata scans can still cause OS or filesystem activity; don't point at network shares, removable media or cloud-synced placeholders if you want to avoid that. Paths on inaccessible drives may fail or take time to respond. Cancellation is cooperative and cannot interrupt a stalled filesystem operation.

Detection is based on common paths, not exhaustive tool discovery. Custom paths can be entered manually. Some Windows and macOS configurations use reparse points or linked path components and will be skipped. The release CI suite passes on Ubuntu and Windows with Python 3.10–3.13. macOS testing remains pending for this preview.

## Development

```sh
python -m unittest discover -s tests -v
python -m devreclaim ui
```

Implementation: Python standard library, plain HTML/CSS/JavaScript. No build step. The local API binds only to loopback, checks the Host header and a random token, and rejects cross-origin writes. Do not expose the port to other devices or reverse proxies.

## Sources for detection rules

- [Codex CLI reference](https://learn.chatgpt.com/docs/cli/reference)
- [Claude Code documentation](https://code.claude.com/docs/en/how-claude-code-works)
- [Cursor worktree discussion](https://forum.cursor.com/t/configure-worktree-location/149222)

## Contributing

Bug reports and detection rules are welcome. Include your OS, Python version and a description of the problem. Remove private paths from reports before posting.

[Digital Works](https://tra1er.github.io/digital-work-portfolio/) · MIT license.
