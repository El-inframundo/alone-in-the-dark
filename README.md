# ALONE IN THE DARK

A hand-checked directory of useful, trustworthy sites and services on the
clearnet and on Tor. No accounts, no trackers, no JavaScript, no dependencies.

## Run

Python 3.9+ is the only requirement.

```
python3 app.py
```

The site serves on `http://127.0.0.1:8000` (override with the `PORT`
environment variable). The loopback bind is intentional: put a reverse proxy
in front for clearnet, or point a Tor hidden service at the port for an onion
mirror.

## First-run admin setup

On the first start the server prints a one-time setup token to the console.
Open `/admin/setup`, paste the token, and choose an admin password (8+
characters). The token stops working once the password is saved. The password
is stored only as a scrypt hash and can be changed later in Settings.

If the server is restarted before the password is set, a fresh token is
printed.

## Data

Everything lives in `data/alone.db` (SQLite, created and seeded on first
start). The database is **not** tracked in git — back it up yourself:

```
cp data/alone.db data/alone.db.bak
```

## Structure

```
app.py     HTTP server, routing, forms, sessions
db.py      schema, connection helpers, seed data
views.py   escaping, templates, page rendering
guard.py   rate limits and click/impression de-duplication
checker.py automated link availability checks
qr.py       hand-written QR encoder (donation codes, zero deps)
tpl/       HTML fragments
public/    stylesheet + self-hosted fonts (SIL OFL)
```

## Availability checks

Results are recorded and displayed at `/admin/checks`. They are informational
only: granting or removing the verified badge is always a manual decision.

- Single link: use the "Check now" button on `/admin/checks`.
- Full sweep from the server (polite, 1.5 s between requests):

  ```
  python3 checker.py        # all live links
  python3 checker.py 10     # at most 10 links this run
  ```

- `.onion` links are never marked down for being unreachable from a plain
  connection. Set `AITD_TOR_SOCKS=127.0.0.1:9050` (any local Tor SOCKS port)
  to check them through Tor; without it they are reported as skipped.
- Tunables: `AITD_CHECK_TIMEOUT` (default 10 s), `AITD_CHECK_DELAY`
  (default 1.5 s).

## Notes for operators

- Every submitted link lands in the review queue and stays invisible until
  approved from `/admin`.
- Click and impression counts are de-duplicated per viewer within a short
  window; treat them as indicative, not exact.
- Paid banners are always rendered with a visible ad label. Never present ads
  as verified listings.
- Fonts are self-hosted on purpose: the site makes zero third-party requests.
