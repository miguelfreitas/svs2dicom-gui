# Changelog

## v0.2.0-alpha — 2026-12-07

- Fix a crash when another slide is selected while a preview is still being
  read. The preview worker was deleted while the window kept its wrapper, so
  the next selection raised `RuntimeError` and aborted the application.
- A row selected during a read is queued instead of dropped, so the label on
  screen always belongs to the selected slide.
- Remember the case form between sessions and restore container, specimen and
  stain for previously entered `.svs` files, keyed by absolute path in
  `session.json` under the user's config directory. The file holds plain-text
  patient identifiers and is never uploaded.
- Write `app_version` 0.2.0 into `manifest.json`.

## v0.1.0-alpha — 2026-12-04

Initial alpha release.
