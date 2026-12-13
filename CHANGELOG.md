# Changelog

All notable changes to Raonix are documented here. Version numbers match `APP_VERSION` in `raonix.py`.

## [2.1.3] — 2025-12-13

### Removed
- Built-in **web search / DuckDuckGo lookup** — Raonix is fully offline again during chat (aside from links you choose to open).

## [2.1.2] — 2025-12-13

### Fixed
- **Web lookup** now uses DuckDuckGo Lite result snippets (titles, URLs, excerpts) instead of failing on blocked page scrapes; page fetch only when the excerpt is thin.

## [2.1.1] — 2025-12-12

### Changed
- **Eye** redrawn with distinct anime **Boy's** and **Girl's** styles; larger art; live preview from Settings.

## [2.1.0] — 2025-12-12

### Added
- Draggable **Eye** overlay for Work mode (replaces Work pet).
- **System tray** — close window keeps the model loaded; Quit completely stops the server.
- Built-in **DuckDuckGo** web context for timely questions.
- **Automatic reasoning** level from the prompt (manual dropdown removed).
- **Pill** buttons for primary controls; `raonix_theme`, `raonix_widgets`, `raonix_tray`, `raonix_web`, `raonix_reasoning`.

## [2.0.0] — 2025-12-12

### Added
- Polished v2 UI, guided onboarding tour, refreshed welcome screen and sidebar.

## [1.2.0] and earlier

See git history for trust, familiarity, and core feature work (sessions, agent mode, markdown renderer, model download, packaging).