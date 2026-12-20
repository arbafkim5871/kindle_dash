# Security rules for kindle_dash

This is a public, read-only static dashboard: no login, no user input, no
personal data. The rules below are the parts of the OWASP Top 10 that
actually apply to this project. Follow them in every change.

## Secrets (OWASP: cryptographic failures / sensitive data exposure)

- API keys (KMA, Korea Exim Bank) live only as Cloudflare Worker secrets
  (`KMA_SERVICE_KEY`, `EXIM_AUTH_KEY` on the `kindle-dash` Worker; the
  GitHub Actions copies are legacy backup only). Never commit a key
  value to this public repository, never put one in `data.json`, and never call a keyed
  API from the browser page.
- If a key is ever committed by mistake, treat it as leaked: revoke and
  reissue it, do not just delete the line.

## Data shown on the page (OWASP: injection / XSS)

- Values fetched from external APIs are untrusted input. Escape them
  before inserting into the page (`esc()` in `index.html`); never inject
  raw API strings as HTML.
- Only fetch from the known official endpoints already in `worker.js`
  (and the legacy `update.py`): apis.data.go.kr, oapi.koreaexim.go.kr,
  api.open-meteo.com. Adding a
  new external source needs a deliberate decision, not a drive-by change.

## Access control (OWASP: broken access control)

- The page and repository are public by design; keep it that way only
  while everything shown is public information (weather, world clocks,
  exchange rates). Do not add personal data, usage counts tied to a
  person, schedules, or locations beyond the city level.
- The GitHub Actions token stays scoped to this repository
  (`contents: write` only). Do not broaden workflow permissions.

## Dependencies and updates (OWASP: vulnerable components)

- `update.py` uses only the Python standard library. Keep it that way;
  no third-party packages to audit or go stale.
- The page loads no external scripts, fonts, or trackers. Its only
  cross-origin request is the data JSON from our own Cloudflare Worker
  (`kindle-dash.kim353.workers.dev`); nothing third-party runs on the Kindle.

## Account hygiene

- The GitHub and Cloudflare accounts behind this dashboard should have
  two-factor authentication enabled; either one's compromise could
  change what the dashboard shows.
