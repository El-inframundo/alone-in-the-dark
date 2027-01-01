# Deploying ALONE IN THE DARK

Everything here is free: the app is pure Python 3 (stdlib only), the
database is SQLite, the onion service needs only `tor`, and the clearnet
mirror can ride on a free reverse proxy with a Let's Encrypt certificate.

## 0. Before you start

- Run the site locally once: `python3 app.py`, set the admin password via
  the one-time token printed to the console.
- Decide which machine hosts the service. Whoever holds the onion keys
  owns the address; keys are generated ON the hosting machine, never
  copied from a third party.

## 1. Onion service (primary)

```sh
# one-time tools (both free)
sudo apt install tor mkp224o

cd /path/to/alone-in-the-dark
./deploy/make_vanity.sh          # mines an address starting with "alone"
```

`make_vanity.sh` prints the exact `HiddenServiceDir` / `HiddenServicePort`
lines to paste into `/etc/tor/torrc` (a filled example lives in
`deploy/torrc.example`).

**Important (Debian):** the tor service runs as the `debian-tor` user, which
cannot traverse your home directory. Do NOT point `HiddenServiceDir` at
`/home/...` -- tor will fail with `Permission denied` and refuse to start.
Move the mined directory somewhere tor owns and reference that path:

```sh
sudo mv keys/alone*.onion /var/lib/tor/alone
sudo chown -R debian-tor:debian-tor /var/lib/tor/alone
```

Then make sure `/etc/tor/torrc` reads:

```
HiddenServiceDir /var/lib/tor/alone/
HiddenServicePort 80 127.0.0.1:8000
```

and restart (on Debian the real instance is `tor@default`):

```sh
sudo systemctl restart tor
systemctl is-active tor@default    # expect: active
sudo journalctl -u tor@default -n 6 --no-pager | grep Bootstrapped
                                   # expect: ... 100% (done)
cat /var/lib/tor/alone/hostname    # your public .onion address
PORT=8000 python3 app.py           # start the site (keep the terminal open)
```

First visit in Tor Browser can take 30-60 seconds to connect: tor needs
time to publish the introduction points. If the browser says "Onion site
not found", wait a minute and retry before debugging anything else.

Notes:

- A 5-character prefix takes minutes on a modern CPU; 6 characters take
  hours. Stop at `alone`.
- Back the `keys/` directory up offline. It is gitignored and must stay
  that way.
- Tor forwards plain HTTP; the application already sets CSP,
  X-Frame-Options, nosniff and Referrer-Policy on every response.

## 2. Clearnet mirror (optional, also free)

Two zero-cost paths:

**A. Home connection + tunnel.** Run the app on your machine and expose it
through a free tunnel (e.g. Cloudflare Tunnel's free tier) so your home IP
stays private. No port forwarding, no static IP needed.

**B. Free PaaS.** The app has zero dependencies, so any Python host works.
Mind the free-tier caveats: ephemeral disk (SQLite would reset on redeploy)
and sleeping instances. If the platform cannot keep `data/alive.db`
persistent, keep the primary copy at home and treat the PaaS as a read-only
mirror.

In both cases terminate TLS with the platform/proxy (Let's Encrypt is
free) and start the app behind it:

```sh
ONION_URL=http://<your-address>.onion AITD_SECURE_COOKIE=1 PORT=8000 python3 app.py
```

- `ONION_URL` adds an `Onion-Location` header to every page: Tor Browser
  and Onion-Browser users are offered the onion mirror automatically.
- `AITD_SECURE_COOKIE=1` marks the admin session cookie `Secure`; use it
  only where the site is really served over HTTPS (an onion service is
  not, so leave it unset there).

## 3. Keeping links healthy

```sh
python3 checker.py               # polite full sweep
AITD_TOR_SOCKS=127.0.0.1:9050 python3 checker.py  # also check .onion links
```

Results appear at `/admin/checks`. Badge decisions stay manual.

A weekly cron entry is enough for a directory of this size:

```
0 4 * * 1  cd /path/to/alone-in-the-dark && AITD_TOR_SOCKS=127.0.0.1:9050 python3 checker.py >> data/checker.log 2>&1
```

## 4. Hardening checklist

- [ ] `keys/` exists only on the host, `chmod 700`, backed up offline
- [ ] admin password set via the one-time token; token deleted from settings
- [ ] the app listens on `127.0.0.1` only (default), never `0.0.0.0`
      without a firewall
- [ ] `AITD_SECURE_COOKIE=1` on any HTTPS deployment
- [ ] `data/alone.db` backed up regularly (`sqlite3 data/alone.db ".backup ..."` while running is safe)
- [ ] checker cron active, `/admin/checks` reviewed weekly

## One-command start/stop

After the first manual setup, day-to-day operation is a single command:

```bash
./deploy/start.sh          # start (kills any stale instance first, then binds 8000)
./deploy/start.sh stop     # stop the running instance
```

The launcher reads the onion address from the `ONION_URL` environment
variable, or from a `.onion_url` file in the repository root (never
committed -- already gitignored):

```bash
echo "http://<your>.onion" > .onion_url
```

`PORT=8xxx ./deploy/start.sh` also works for test instances.
