#!/usr/bin/env python3
"""End-to-end site auditor for ALONE IN THE DARK -- zero dependencies.

Two modes:

  python3 tools/audit_site.py                     # read-only audit of the live server
  python3 tools/audit_site.py --base http://127.0.0.1:8000
  python3 tools/audit_site.py --full              # disposable copy + admin/write flows

The read-only mode never mutates anything: it crawls every public route,
the 16 categories with their sort/filter combinations, every discovered
detail page, the static files, and verifies the protective headers, the
verbatim donation addresses, the error paths (404/405/HEAD) and that the
admin surface stays locked without a session.

The --full mode copies the repository to a temp directory, boots a fresh
instance on a spare port and additionally exercises the admin lifecycle
(setup token -> login -> CSRF -> alerts add/toggle/delete -> submissions)
against that disposable copy.
"""

import argparse
import http.client
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CATEGORIES = [
    "markets", "forums", "mail", "search", "hosting", "vpn", "crypto",
    "finance", "news", "blogs", "libraries", "software", "security",
    "social", "video", "dev",
]
FONTS = ["cinzel-600.woff2", "cinzel-700.woff2", "tajawal-400.woff2", "tajawal-700.woff2"]
BANNERS = ["1200x160-billboard.webp", "728x70-leaderboard.webp"]
BTC = "bc1qphr4argkfgfe96yx2czremle5uknugtatr3u7f"
XMR = "42fxnPXe662Vv8GENMg18W1YXK5BtFvzjd2LDYhpsEywDaX4mGBndXbSMNgmaSh6hyMZhbLGLjQrN6JJ4CGRKU4V8VT9BHQ"
SECURITY_HEADERS = ["x-content-type-options", "x-frame-options", "referrer-policy", "content-security-policy"]


class Client:
    """Tiny http.client wrapper: no redirects, full header visibility."""

    def __init__(self, host, port):
        self.host, self.port = host, port

    def req(self, method, path, body=None, headers=None, cookie=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=15)
        hdrs = dict(headers or {})
        if cookie:
            hdrs["Cookie"] = cookie
        try:
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read()
            out_headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, out_headers, data
        finally:
            conn.close()

    def form(self, path, fields, cookie=None):
        raw = "&".join("%s=%s" % (k, quote(v)) for k, v in fields.items())
        return self.req("POST", path, body=raw,
                        headers={"Content-Type": "application/x-www-form-urlencoded"}, cookie=cookie)


def quote(s):
    import urllib.parse
    return urllib.parse.quote(s, safe="")


class Audit:
    def __init__(self):
        self.passed = self.failed = self.warned = 0
        self.failures = []

    def ok(self, name):
        self.passed += 1

    def fail(self, name, detail=""):
        self.failed += 1
        self.failures.append((name, detail))
        print("  FAIL %s %s" % (name, detail))

    def warn(self, name, detail=""):
        self.warned += 1
        print("  WARN %s %s" % (name, detail))

    def check(self, name, cond, detail=""):
        self.ok(name) if cond else self.fail(name, detail)
        return cond

    def report(self, label):
        print("\n=== %s: %d passed, %d failed, %d warnings ===" % (label, self.passed, self.failed, self.warned))
        for name, detail in self.failures:
            print("  FAILED: %s %s" % (name, detail))
        return self.failed == 0


def has_html_headers(a, name, headers):
    for h in SECURITY_HEADERS:
        a.check("%s: %s" % (name, h), h in headers)


# ---------------------------------------------------------------- read-only audit

def audit_readonly(c, a, base_onion_expected=True):
    # 1. core public pages
    pages = ["/", "/latest", "/alerts", "/search", "/search?q=tor", "/submit",
             "/advertise", "/advertise/book", "/contact", "/legal", "/donate"]
    bodies = {}
    for p in pages:
        st, hd, body = c.req("GET", p)
        bodies[p] = body.decode("utf-8", "replace") if st == 200 else ""
        a.check("GET %s -> 200" % p, st == 200, "got %s" % st)
        if st == 200:
            has_html_headers(a, p, hd)
            a.check("%s: has <title>" % p, "<title>" in bodies[p])

    home = bodies.get("/", "")
    # 2. navigation links on home (search is a form, not a link)
    for href in ["/donate", "/alerts", "/search", "/submit", "/advertise", "/contact", "/legal", "/latest"]:
        present = ('href="%s"' % href) in home or ('action="%s"' % href) in home
        a.check("home nav: %s" % href, present)

    # 3. categories x sort/filter matrix
    for slug in CATEGORIES:
        for qs in ["", "?sort=clicks", "?net=onion", "?net=clearnet", "?sort=clicks&net=onion"]:
            st, hd, body = c.req("GET", "/c/%s%s" % (slug, qs))
            a.check("GET /c/%s%s -> 200" % (slug, qs), st == 200, "got %s" % st)
    st, hd, body = c.req("GET", "/c/search?sort=clicks&net=onion")
    if st == 200:
        has_html_headers(a, "/c/... (headers)", hd)

    # 4. detail pages discovered from the listings
    slugs = set(re.findall(r'href="/link/([a-z0-9-]+)"', home))
    for slug in CATEGORIES:
        st, _, body = c.req("GET", "/c/%s" % slug)
        if st == 200:
            slugs |= set(re.findall(r'href="/link/([a-z0-9-]+)"', body.decode("utf-8", "replace")))
    for slug in sorted(slugs):
        st, hd, body = c.req("GET", "/link/%s" % slug)
        a.check("GET /link/%s -> 200" % slug, st == 200, "got %s" % st)
    print("  (checked %d detail pages)" % len(slugs))

    # 5. donate page: verbatim addresses + QR blocks
    don = bodies.get("/donate", "")
    a.check("donate: BTC address verbatim", BTC in don)
    a.check("donate: XMR address verbatim", XMR in don)
    a.check("donate: BTC QR present", don.count("<svg") >= 2)
    a.check("donate: copy button BTC", "Copy BTC address" in don)
    a.check("donate: copy button XMR", "Copy XMR address" in don)
    a.check("donate: donate.js loaded", 'src="/donate.js"' in don)

    # 6. static files: status + content type + protective headers
    static = [("/style.css", "text/css"), ("/donate.js", "text/javascript")]
    static += [("/fonts/" + f, "font/woff2") for f in FONTS]
    static += [("/banners/" + b, "image/webp") for b in BANNERS]
    static += [("/favicon.svg", "image/svg+xml")]
    for path, ctype in static:
        st, hd, body = c.req("GET", path)
        a.check("GET %s -> 200" % path, st == 200, "got %s" % st)
        if st == 200:
            a.check("%s: content-type" % path, hd.get("content-type", "").startswith(ctype),
                    hd.get("content-type", ""))
            a.check("%s: nosniff" % path, hd.get("x-content-type-options") == "nosniff")
            a.check("%s: cache-control" % path, "cache-control" in hd)

    # 7. robots.txt
    st, hd, body = c.req("GET", "/robots.txt")
    robots = body.decode("utf-8", "replace")
    a.check("robots.txt -> 200", st == 200, "got %s" % st)
    for dis in ["/admin", "/go/", "/banner/"]:
        a.check("robots.txt disallows %s" % dis, ("Disallow: %s" % dis) in robots)
    a.check("robots.txt: nosniff", hd.get("x-content-type-options") == "nosniff")

    # 8. error paths
    for p in ["/definitely-not-here", "/link/no-such-slug", "/c/no-such-cat",
              "/go/99999999", "/banner/99999999", "/banners/nope.webp",
              "/fonts/%2e%2e/app.py", "/banners/%2e%2e/app.py", "/ADMIN"]:
        st, _, _ = c.req("GET", p)
        a.check("GET %s -> 404" % p, st == 404, "got %s" % st)
    st, _, _ = c.req("GET", "/banners/")
    a.check("GET /banners/ (listing) -> 404", st == 404, "got %s" % st)

    # 9. method not allowed
    for method, p in [("PUT", "/"), ("DELETE", "/submit"), ("PATCH", "/donate")]:
        st, hd, _ = c.req(method, p)
        a.check("%s %s -> 405" % (method, p), st == 405, "got %s" % st)
        if st == 405:
            a.check("%s %s: Allow header" % (method, p), "GET" in hd.get("allow", ""))

    # 10. HEAD mirrors GET
    st1, hd1, _ = c.req("GET", "/")
    st2, hd2, body2 = c.req("HEAD", "/")
    a.check("HEAD / -> 200", st2 == 200, "got %s" % st2)
    a.check("HEAD /: no body", len(body2) == 0, "%d bytes" % len(body2))
    a.check("HEAD /: same content-length", hd1.get("content-length") == hd2.get("content-length"))

    # 11. admin surface locked without a session
    st, hd, body = c.req("GET", "/admin")
    a.check("GET /admin -> 200 (login/setup)", st == 200, "got %s" % st)
    for p in ["/admin/alerts", "/admin/banners", "/admin/ads", "/admin/checks", "/admin/settings"]:
        st, hd, _ = c.req("GET", p)
        a.check("GET %s -> 302 redirect" % p, st == 302, "got %s" % st)
        if st == 302:
            a.check("GET %s: redirects to /admin" % p, "/admin" in hd.get("location", ""))
    st, hd, _ = c.req("POST", "/admin/alerts/add", body="title=x&csrf=y",
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    a.check("POST /admin/alerts/add (no session) -> 302", st == 302, "got %s" % st)
    st, _, _ = c.form("/admin/login", {"password": "definitely-wrong-password"})
    # 401 when a password exists (live instance); 400 on a fresh instance that
    # still needs the one-time setup token -- both prove the gate works
    a.check("POST /admin/login (wrong password) -> 401/400", st in (401, 400), "got %s" % st)

    # 12. alerts shown on /alerts should surface on home too
    alerts = bodies.get("/alerts", "")
    titles = re.findall(r'class="alert[^"]*"[^>]*>.*?', alerts)
    alert_blocks = re.findall(r'<article class="alert\b', alerts)
    if alert_blocks:
        for t in re.findall(r"<h3[^>]*>(.*?)</h3>", alerts):
            t = re.sub(r"<[^>]+>", "", t).strip()
            if t:
                a.check("alert %r visible on home" % t[:40], t in home)
    else:
        a.check("home shows no alert widget when /alerts empty", '<article class="alert' not in home)

    # 13. Onion-Location (warn only -- depends on how the operator started the server)
    st, hd, _ = c.req("GET", "/")
    if "onion-location" not in hd:
        a.warn("onion-location header missing on / -- start the server with ONION_URL=http://<your>.onion")


# ---------------------------------------------------------------- full audit (disposable copy)

def wait_port(port, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def audit_full(repo, a, port):
    """Boot a disposable copy, audit it read-only, then exercise admin flows."""
    tmp = Path(tempfile.mkdtemp(prefix="aitd-audit-"))
    copy = tmp / "site"
    shutil.copytree(repo, copy, ignore=shutil.ignore_patterns(".git", "__pycache__", "data"))
    env = dict(os.environ, PORT=str(port), ONION_URL="")
    proc = subprocess.Popen([sys.executable, "app.py"], cwd=copy, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = []
    import threading
    def reader():
        for line in proc.stdout:
            lines.append(line)
    threading.Thread(target=reader, daemon=True).start()
    try:
        if not wait_port(port):
            a.fail("full: server booted", "no listener on %d" % port)
            return
        c = Client("127.0.0.1", port)
        a.check("full: fresh instance serves /", c.req("GET", "/")[0] == 200)
        print("  -- read-only pass on the fresh instance --")
        audit_readonly(c, a, base_onion_expected=False)

        # --- first-run setup via the console token
        m = re.search(r"one-time token: (\S+)", "".join(lines))
        a.check("full: setup token printed", bool(m))
        if not m:
            return
        token = m.group(1)
        st, _, _ = c.form("/admin/setup", {"token": "wrong-token", "password": "audit-pass-123", "confirm": "audit-pass-123"})
        a.check("full: setup with bad token -> 403", st == 403, "got %s" % st)
        st, _, _ = c.form("/admin/setup", {"token": token, "password": "short", "confirm": "short"})
        a.check("full: setup with short password -> 400", st == 400, "got %s" % st)
        st, _, _ = c.form("/admin/setup", {"token": token, "password": "audit-pass-123", "confirm": "different-999"})
        a.check("full: setup with mismatched confirm -> 400", st == 400, "got %s" % st)
        st, hd, _ = c.form("/admin/setup", {"token": token, "password": "audit-pass-123", "confirm": "audit-pass-123"})
        a.check("full: valid setup -> 302", st == 302, "got %s" % st)
        cookie = (hd.get("set-cookie", "").split(";")[0]) if st == 302 else ""
        a.check("full: setup sets session cookie", cookie.startswith("sid="))

        # --- login flow
        st, _, _ = c.form("/admin/login", {"password": "wrong-pass-123"})
        a.check("full: wrong login -> 401", st == 401, "got %s" % st)
        st, hd, _ = c.form("/admin/login", {"password": "audit-pass-123"})
        a.check("full: correct login -> 302", st == 302, "got %s" % st)
        cookie = (hd.get("set-cookie", "").split(";")[0]) if st == 302 else cookie

        st, _, dash = c.req("GET", "/admin", cookie=cookie)
        dash = dash.decode("utf-8", "replace")
        a.check("full: authed /admin -> 200 dashboard", st == 200, "got %s" % st)
        mcsrf = re.search(r'name="csrf" value="([^"]+)"', dash)
        a.check("full: dashboard exposes csrf token", bool(mcsrf))
        csrf = mcsrf.group(1) if mcsrf else ""

        # --- unauthenticated POST is still bounced even now that a password exists
        st, _, _ = c.form("/admin/alerts/add", {"title": "nope", "csrf": "x"})
        a.check("full: unauthed POST still -> 302", st == 302, "got %s" % st)

        # --- alerts lifecycle
        st, _, _ = c.form("/admin/alerts/add", {"title": "nope", "csrf": "bad"}, cookie=cookie)
        a.check("full: alert add with bad csrf -> 403", st == 403, "got %s" % st)
        st, _, _ = c.form("/admin/alerts/add", {"title": "Audit alert", "body": "from audit", "level": "warning", "url": "", "csrf": csrf}, cookie=cookie)
        a.check("full: alert add -> 302", st == 302, "got %s" % st)
        st, _, home = c.req("GET", "/")
        home = home.decode("utf-8", "replace")
        a.check("full: new alert visible on home", "Audit alert" in home)
        st, _, alerts = c.req("GET", "/alerts")
        a.check("full: new alert on public /alerts", "Audit alert" in alerts.decode("utf-8", "replace"))
        st, _, apage = c.req("GET", "/admin/alerts", cookie=cookie)
        ids = re.findall(r'/admin/alerts/(\d+)/toggle', apage.decode("utf-8", "replace"))
        a.check("full: alert id discovered", bool(ids))
        if ids:
            aid = ids[0]
            st, _, _ = c.form("/admin/alerts/%s/toggle" % aid, {"csrf": csrf}, cookie=cookie)
            a.check("full: alert toggle -> 302", st == 302, "got %s" % st)
            st, _, home = c.req("GET", "/")
            a.check("full: toggled-off alert hidden from home", "Audit alert" not in home.decode("utf-8", "replace"))
            st, _, _ = c.form("/admin/alerts/%s/delete" % aid, {"csrf": csrf}, cookie=cookie)
            a.check("full: alert delete -> 302", st == 302, "got %s" % st)
            st, _, _ = c.form("/admin/alerts/%s/toggle" % aid, {"csrf": csrf}, cookie=cookie)
            a.check("full: deleted alert actions -> 404", st == 404, "got %s" % st)

        # --- public submission flow (honeypot + valid + duplicate)
        old = str(int(time.time()) - 30)
        st, _, _ = c.form("/submit", {"title": "Bot", "url": "https://example.com", "category": "search", "website": "spam", "ts": old})
        a.check("full: honeypot submit -> fake success", st == 200, "got %s" % st)
        st, _, _ = c.form("/submit", {"title": "Audit Submission", "url": "https://audit.example/unique", "description": "test", "category": "search", "tags": "audit", "email": "", "ts": old})
        a.check("full: valid submit -> success", st == 200, "got %s" % st)
        st, _, _ = c.form("/submit", {"title": "Audit Submission", "url": "https://audit.example/unique", "category": "search", "ts": old})
        a.check("full: duplicate submit -> 400", st == 400, "got %s" % st)
        st, _, dash2 = c.req("GET", "/admin", cookie=cookie)
        a.check("full: submission waits in dashboard", "Audit Submission" in dash2.decode("utf-8", "replace"))

        # --- logout
        st, hd, _ = c.form("/admin/logout", {}, cookie=cookie)
        a.check("full: logout -> 302", st == 302, "got %s" % st)
        st, _, _ = c.req("GET", "/admin/alerts", cookie=cookie)
        a.check("full: session dead after logout", st == 302, "got %s" % st)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="ALONE IN THE DARK site auditor")
    ap.add_argument("--base", default="http://127.0.0.1:8000", help="base URL of the running instance")
    ap.add_argument("--full", action="store_true", help="also boot a disposable copy and test admin/write flows")
    args = ap.parse_args()

    a = Audit()
    if args.full:
        print("== Full audit (disposable copy) ==")
        audit_full(ROOT, a, 8779)
    else:
        import urllib.parse
        u = urllib.parse.urlsplit(args.base)
        c = Client(u.hostname or "127.0.0.1", u.port or 8000)
        print("== Read-only audit of %s ==" % args.base)
        audit_readonly(c, a)
    good = a.report("AUDIT")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
