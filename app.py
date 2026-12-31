import hmac
import os
import re
import secrets
import socket
import sqlite3
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import db
import guard
import views
import checker

PORT = int(os.environ.get("PORT") or 8000)
# optional deployment switches: ONION_URL adds an Onion-Location header on
# every HTML response (Tor Browser then offers the onion mirror), and
# AITD_SECURE_COOKIE=1 marks the session cookie Secure for HTTPS clearnet
ONION_URL = os.environ.get("ONION_URL", "").strip()
SECURE_COOKIE = os.environ.get("AITD_SECURE_COOKIE", "") == "1"
MAX_BODY = 64 * 1024
PER_PAGE = 50
READ_TIMEOUT = 10
SESSIONS = {}
SESSION_TTL = 12 * 3600
SLUG_RE = re.compile("[^a-z0-9]+")
# inline styles are not used, banner images may point at advertiser hosts
CSP = "default-src 'self'; img-src 'self' http: https: data:; style-src 'self'; font-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"

FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
    'stroke="#8df0c8" stroke-width="1.6" stroke-linecap="round">'
    '<rect width="24" height="24" fill="#07080a"/>'
    '<path d="M2.6 12S6 6.6 12 6.6 21.4 12 21.4 12 18 17.4 12 17.4 2.6 12 2.6 12Z"/>'
    '<circle cx="12" cy="12" r="2.8"/></svg>'
).encode("utf-8")


class App(BaseHTTPRequestHandler):
    server_version = "AloneInTheDark/1.0"
    protocol_version = "HTTP/1.1"
    body = None
    body_too_large = False

    def handle_one_request(self):
        # socketserver prints a full traceback when a client resets the socket
        # between requests; that is normal traffic, not an error
        try:
            super().handle_one_request()
        except (ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    def write(self, raw):
        # a client that hangs up mid-response would otherwise dump a traceback
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def cookie(self, token, max_age):
        # HttpOnly + SameSite always; Secure only when the operator says the
        # deployment is served over HTTPS (an onion service is not)
        parts = [f"sid={token}", "HttpOnly", "Path=/", "SameSite=Lax", f"Max-Age={max_age}"]
        if SECURE_COOKIE:
            parts.append("Secure")
        return "; ".join(parts)

    def send_html(self, body, code=200):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)
        if ONION_URL:
            self.send_header("Onion-Location", ONION_URL + self.path)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.write(raw)

    def redirect(self, where, cookie=None):
        self.send_response(302)
        self.send_header("Location", where)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def file(self, name):
        path = views.ROOT / "public" / name
        if not path.is_file():
            return self.not_found()
        raw = path.read_bytes()
        self.send_response(200)
        if name.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif name.endswith(".woff2"):
            ctype = "font/woff2"
        elif name.endswith(".js"):
            ctype = "text/javascript; charset=utf-8"
        elif name.endswith(".webp"):
            ctype = "image/webp"
        elif name.endswith(".png"):
            ctype = "image/png"
        elif name.endswith((".jpg", ".jpeg")):
            ctype = "image/jpeg"
        elif name.endswith(".gif"):
            ctype = "image/gif"
        else:
            ctype = "application/octet-stream"
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        # static files get the same protective headers as pages: defense in
        # depth costs nothing and spiders/proxies see a consistent origin
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        if self.command != "HEAD":
            self.write(raw)

    def not_found(self):
        return self.send_html(views.not_found(), 404)

    def favicon(self):
        self.send_response(200)
        self.send_header("Content-Type", "image/svg+xml")
        self.send_header("Content-Length", str(len(FAVICON)))
        self.send_header("Cache-Control", "public, max-age=86400")
        # the favicon is served as svg: same protective headers as everything else
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        if self.command != "HEAD":
            self.write(FAVICON)

    def do_HEAD(self):
        return self.do_GET()

    def not_allowed(self):
        # drain the body first, otherwise the leftover bytes poison the next
        # keep-alive request on this connection
        self.body = self.read_body()
        raw = views.not_found().encode("utf-8")
        self.send_response(405)
        self.send_header("Allow", "GET, HEAD, POST")
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.write(raw)

    do_PUT = not_allowed
    do_DELETE = not_allowed
    do_PATCH = not_allowed
    do_OPTIONS = not_allowed

    def setup(self):
        super().setup()
        # without a socket timeout a client that lies about Content-Length, or
        # opens a connection and walks away, pins a worker thread forever
        self.connection.settimeout(READ_TIMEOUT)

    def read_body(self):
        self.body_too_large = False
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            return self.read_chunked()
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        length = max(0, length)
        if length > MAX_BODY:
            # oversized: read the cap, then drop the connection so the rest of the
            # body cannot be mistaken for the next request on this keep-alive socket
            self.close_connection = True
            self.body_too_large = True
            return self.read_capped()
        if not length:
            return b""
        # a client that announces more than it sends would otherwise block the
        # worker forever, so cap the wait and drop the connection when it runs out
        try:
            raw = self.rfile.read(length)
        except socket.timeout:
            self.close_connection = True
            return b""
        if len(raw) < length:
            self.close_connection = True
        return raw

    def read_capped(self):
        # the announced length is untrustworthy, so take what actually arrives
        # within a short budget instead of waiting for bytes that never come
        self.connection.settimeout(2)
        chunks, total = [], 0
        try:
            while total < MAX_BODY:
                piece = self.rfile.read(min(8192, MAX_BODY - total))
                if not piece:
                    break
                chunks.append(piece)
                total += len(piece)
        except (socket.timeout, OSError):
            pass
        finally:
            self.connection.settimeout(READ_TIMEOUT)
        return b"".join(chunks)

    def read_chunked(self):
        # BaseHTTPRequestHandler has no chunked support: without this the body is
        # left in the socket and the next keep-alive request is parsed as garbage
        chunks, total = [], 0
        while True:
            try:
                line = self.rfile.readline(64)
            except socket.timeout:
                self.close_connection = True
                break
            if not line:
                self.close_connection = True
                break
            try:
                size = int(line.split(b";")[0].strip() or b"0", 16)
            except ValueError:
                self.close_connection = True
                break
            if size == 0:
                while True:
                    trailer = self.rfile.readline(1024)
                    if not trailer or trailer in (b"\r\n", b"\n"):
                        break
                break
            if total + size > MAX_BODY:
                self.close_connection = True
                self.body_too_large = True
                break
            try:
                chunks.append(self.rfile.read(size))
            except socket.timeout:
                self.close_connection = True
                break
            self.rfile.read(2)
            total += size
        return b"".join(chunks)

    def form(self):
        raw = getattr(self, "body", None)
        if raw is None:
            raw = self.read_body()
        # keep_blank_values: otherwise an emptied settings box is dropped from the
        # dict and can never be cleared through the form
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True).items()}

    def sid(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            key, _, value = part.strip().partition("=")
            if key == "sid":
                return value
        return None

    def authed(self):
        token = self.sid()
        if not token:
            return False
        sess = SESSIONS.get(token)
        if sess is None:
            return False
        if time.time() - sess["t"] > SESSION_TTL:
            SESSIONS.pop(token, None)
            return False
        sess["t"] = time.time()
        return True

    def csrf(self):
        sess = SESSIONS.get(self.sid() or "")
        return sess["csrf"] if sess else ""

    def csrf_ok(self):
        sess = SESSIONS.get(self.sid() or "")
        return bool(sess) and self.form().get("csrf") == sess["csrf"]

    def ip(self):
        return self.client_address[0]

    def options(self, selected=""):
        rows = db.rows("SELECT * FROM categories ORDER BY sort")
        return "".join(views.tpl("option", {"slug": views.esc(r["slug"]), "name": views.esc(r["name"]), "sel": " selected" if r["slug"] == selected else ""}) for r in rows)

    def unique_slug(self, text):
        base = SLUG_RE.sub("-", text.lower()).strip("-")[:60] or "link-" + secrets.token_hex(3)
        slug, n = base, 2
        while db.one("SELECT id FROM links WHERE slug = ?", (slug,)):
            slug = base + "-" + str(n)
            n += 1
        return slug

    def go(self, raw_id):
        if not raw_id.isdigit():
            return self.not_found()
        row = db.one("SELECT id, url FROM links WHERE id = ?", (raw_id,))
        if not row:
            return self.not_found()
        if not guard.seen_recently("click:" + self.ip(), row["id"], 60):
            db.run("UPDATE links SET clicks = clicks + 1 WHERE id = ?", (row["id"],))
        return self.redirect(row["url"])

    def banner_go(self, raw_id):
        if not raw_id.isdigit():
            return self.not_found()
        row = db.one("SELECT id, target_url FROM banners WHERE id = ?", (raw_id,))
        if not row:
            return self.not_found()
        if not guard.seen_recently("bclick:" + self.ip(), row["id"], 60):
            db.run("UPDATE banners SET clicks = clicks + 1 WHERE id = ?", (row["id"],))
        return self.redirect(row["target_url"] or "/")

    def dash(self, query=""):
        pending = db.rows("SELECT l.*, c.name, c.icon FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE COALESCE(l.status, 'pending') = ? ORDER BY l.id DESC", ("pending",))
        total = db.one("SELECT COUNT() AS n FROM links WHERE COALESCE(status, 'pending') != ?", ("pending",))["n"]
        # the list used to stop at 200 with no way to reach the rest
        pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
        try:
            page = int(urllib.parse.parse_qs(query).get("page", ["1"])[0])
        except ValueError:
            page = 1
        page = min(max(page, 1), pages)
        links = db.rows("SELECT l.*, c.name, c.icon FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE COALESCE(l.status, 'pending') != ? ORDER BY l.id DESC LIMIT ? OFFSET ?", ("pending", PER_PAGE, (page - 1) * PER_PAGE))
        return self.send_html(views.admin_dash(pending, links, page, pages, total, csrf=self.csrf()))

    def do_GET(self):
        path, _, query = self.path.partition("?")
        path = urllib.parse.unquote(path)
        if len(path) > 1 and path.endswith("/"):
            path = path.rstrip("/") or "/"
        p = urllib.parse.parse_qs(query)
        if path == "/":
            return self.send_html(views.home(self.ip()))
        if path == "/style.css":
            return self.file("style.css")
        if path.startswith("/fonts/") and re.fullmatch(r"[a-z0-9._-]+", path[7:]):
            return self.file("fonts/" + path[7:])
        # banner creatives hosted locally (affiliate images), same strict naming
        if path.startswith("/banners/") and re.fullmatch(r"[a-z0-9._-]+", path[9:]):
            return self.file("banners/" + path[9:])
        if path == "/donate.js":
            return self.file("donate.js")
        if path in ("/favicon.ico", "/favicon.svg"):
            return self.favicon()
        if path == "/robots.txt":
            # keep crawlers out of the admin panel and click trackers
            body = ("User-agent: *\n"
                    "Disallow: /admin\n"
                    "Disallow: /go/\n"
                    "Disallow: /banner/\n")
            raw = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            if self.command != "HEAD":
                self.write(raw)
            return
        if path == "/latest":
            return self.send_html(views.latest())
        if path == "/alerts":
            return self.send_html(views.alerts_page())
        if path == "/search":
            try:
                page = int((p.get("page") or ["1"])[0])
            except ValueError:
                page = 1
            return self.send_html(views.search((p.get("q") or [""])[0].strip()[:80], page))
        if path == "/submit":
            return self.send_html(views.submit_form(options=self.options()))
        if path == "/advertise":
            return self.send_html(views.advertise())
        if path == "/advertise/book":
            return self.send_html(views.book_form())
        if path == "/contact":
            return self.send_html(views.contact())
        if path == "/legal":
            return self.send_html(views.legal())
        if path == "/donate":
            return self.send_html(views.donate())
        if path.startswith("/c/"):
            sort = "clicks" if (p.get("sort") or ["new"])[0] == "clicks" else "new"
            net = (p.get("net") or [""])[0]
            try:
                page = int((p.get("page") or ["1"])[0])
            except ValueError:
                page = 1
            out = views.category(path[3:], sort, page, net)
            return self.send_html(out) if out else self.not_found()
        if path.startswith("/link/"):
            row = db.one("SELECT l.*, c.name, c.icon, c.slug AS cat_slug FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.slug = ? AND COALESCE(l.status, 'pending') = ?", (path[6:], "live"))
            return self.send_html(views.detail(row)) if row else self.not_found()
        if path.startswith("/go/"):
            return self.go(path[4:])
        if path.startswith("/banner/"):
            return self.banner_go(path[8:])
        if path == "/admin":
            if self.authed():
                return self.dash(query)
            if not db.setting("password_hash"):
                return self.send_html(views.admin_setup())
            return self.send_html(views.admin_login())
        if path == "/admin/setup":
            if db.setting("password_hash"):
                return self.redirect("/admin")
            return self.send_html(views.admin_setup())
        if path == "/admin/login":
            return self.redirect("/admin") if self.authed() else self.send_html(views.admin_login())
        if path == "/admin/banners":
            return self.send_html(views.admin_banners(db.rows("SELECT * FROM banners ORDER BY id DESC"), csrf=self.csrf())) if self.authed() else self.redirect("/admin")
        if path == "/admin/ads":
            return self.send_html(views.admin_ads(db.rows("SELECT * FROM ad_requests ORDER BY id DESC"), csrf=self.csrf())) if self.authed() else self.redirect("/admin")
        if path == "/admin/checks":
            return self.send_html(views.admin_checks(db.rows("SELECT * FROM links WHERE status = 'live' ORDER BY id"), csrf=self.csrf())) if self.authed() else self.redirect("/admin")
        if path == "/admin/alerts":
            return self.send_html(views.admin_alerts(db.rows("SELECT * FROM alerts ORDER BY id DESC"), csrf=self.csrf())) if self.authed() else self.redirect("/admin")
        if path == "/admin/settings":
            return self.send_html(views.admin_settings(csrf=self.csrf())) if self.authed() else self.redirect("/admin")
        return self.not_found()

    def do_POST(self):
        path = self.path.partition("?")[0]
        path = urllib.parse.unquote(path)
        if len(path) > 1 and path.endswith("/"):
            path = path.rstrip("/") or "/"
        # always consume the body, even on routes that ignore it, or the leftover
        # bytes get parsed as the next request on a keep-alive connection
        self.body = self.read_body()
        parts = path.strip("/").split("/")
        if path == "/submit":
            return self.submit()
        if path == "/advertise/book":
            return self.book()
        if path == "/admin/login":
            if guard.limited("login:" + self.ip(), *guard.LIMITS["login"]):
                return self.send_html(views.page_msg("Too many attempts", "Too many failed sign-ins. Wait a few minutes and try again."), 429)
            stored = db.setting("password_hash")
            if stored and db.check_password(self.form().get("password") or "", stored):
                now = time.time()
                for stale in [t for t, sess in SESSIONS.items() if now - sess["t"] > SESSION_TTL]:
                    SESSIONS.pop(stale, None)
                token = secrets.token_urlsafe(24)
                SESSIONS[token] = {"t": now, "csrf": secrets.token_urlsafe(16)}
                return self.redirect("/admin", self.cookie(token, SESSION_TTL))
            if not stored:
                return self.send_html(views.admin_setup(views.msg("Set the admin password first, using the token printed in the server console.")), 400)
            return self.send_html(views.admin_login(views.msg("Incorrect password")), 401)
        if path == "/admin/setup":
            return self.setup_password()
        if path == "/admin/logout":
            SESSIONS.pop(self.sid(), None)
            return self.redirect("/admin", self.cookie("", 0))
        if not self.authed():
            return self.redirect("/admin")
        if not self.csrf_ok():
            return self.send_html(views.page_msg("Blocked", "Invalid security token. Go back, reload the page and try again."), 403)
        if parts[:2] == ["admin", "link"] and len(parts) == 4:
            return self.link_action(parts[2], parts[3])
        if parts[:2] == ["admin", "banner"] and len(parts) == 4:
            return self.banner_action(parts[2], parts[3])
        if parts[:2] == ["admin", "ads"] and len(parts) == 4:
            return self.ad_action(parts[2])
        if parts[:2] == ["admin", "check"] and len(parts) == 4 and parts[3] == "check":
            return self.check_action(parts[2])
        if parts[:2] == ["admin", "alerts"] and len(parts) == 4:
            return self.alert_action(parts[2], parts[3])
        if path == "/admin/banner/add":
            return self.banner_add()
        if path == "/admin/alerts/add":
            return self.alert_add()
        if path == "/admin/settings":
            return self.save_settings()
        return self.not_found()

    def submit(self):
        if guard.limited("submit:" + self.ip(), *guard.LIMITS["submit"]):
            return self.send_html(views.page_msg("Slow down", "Too many submissions from your address. Try again later."), 429)
        f = self.form()
        title = (f.get("title") or "").strip()[:80]
        url = (f.get("url") or "").strip()[:500]
        cat_slug = f.get("category") or ""
        # bots that fill the honeypot field, or fire the form faster than a
        # human could read it, get the success screen without a database row
        if f.get("website") or not f.get("ts") or not f.get("ts").isdigit() or time.time() - int(f["ts"]) < 3 or time.time() - int(f["ts"]) > 86400:
            return self.send_html(views.submit_form(views.msg("Received. It will be reviewed within 48 hours.", True), self.options()))
        if self.body_too_large:
            return self.send_html(views.submit_form(views.msg("Form is too large. Keep the fields short and try again."), self.options(cat_slug), f), 400)
        if not title or not url.startswith(("http://", "https://")):
            return self.send_html(views.submit_form(views.msg("Name is required and the URL must start with http:// or https://"), self.options(cat_slug), f), 400)
        existing = views.find_same_url(url)
        if existing:
            note = "This link is already listed." if existing["status"] == "live" else "This link is already awaiting review."
            return self.send_html(views.submit_form(views.msg(note), self.options(cat_slug), f), 400)
        cat = db.one("SELECT id FROM categories WHERE slug = ?", (cat_slug,))
        network = "onion" if urllib.parse.urlsplit(url).netloc.lower().endswith(".onion") else "clearnet"
        args = (title, url, (f.get("description") or "").strip()[:240], cat["id"] if cat else None, (f.get("tags") or "").strip()[:120], "pending", (f.get("email") or "").strip()[:120], network)
        sql = "INSERT INTO links (slug, title, url, description, category_id, tags, verified, sponsored, clicks, created_at, status, email, network) VALUES (?, ?, ?, ?, ?, ?, 0, 0, 0, datetime(\"now\"), ?, ?, ?)"
        # two concurrent submits can pick the same free slug between the check and the
        # insert, so retry on the unique constraint instead of dropping the request
        for attempt in range(6):
            try:
                db.run(sql, (self.unique_slug(title),) + args)
                break
            except sqlite3.IntegrityError:
                if attempt == 5:
                    raise
        return self.send_html(views.submit_form(views.msg("Received. It will be reviewed within 48 hours.", True), self.options()))

    def link_action(self, raw_id, action):
        if not raw_id.isdigit() or not db.one("SELECT id FROM links WHERE id = ?", (raw_id,)):
            return self.not_found()
        if action == "approve":
            db.run("UPDATE links SET status = ? WHERE id = ?", ("live", raw_id))
        elif action == "reject":
            db.run("UPDATE links SET status = ? WHERE id = ?", ("rejected", raw_id))
        elif action == "delete":
            db.run("DELETE FROM links WHERE id = ?", (raw_id,))
        elif action == "verify":
            if db.one("SELECT verified FROM links WHERE id = ?", (raw_id,))["verified"]:
                db.run("UPDATE links SET verified = 0, verified_at = NULL WHERE id = ?", (raw_id,))
            else:
                db.run("UPDATE links SET verified = 1, verified_at = datetime('now') WHERE id = ?", (raw_id,))
        elif action == "sponsor":
            db.run("UPDATE links SET sponsored = 1 - sponsored WHERE id = ?", (raw_id,))
        return self.redirect("/admin")

    def banner_action(self, raw_id, action):
        if not raw_id.isdigit() or not db.one("SELECT id FROM banners WHERE id = ?", (raw_id,)):
            return self.not_found()
        if action == "toggle":
            db.run("UPDATE banners SET active = 1 - active WHERE id = ?", (raw_id,))
        elif action == "delete":
            db.run("DELETE FROM banners WHERE id = ?", (raw_id,))
        return self.redirect("/admin/banners")

    def banner_add(self):
        f = self.form()
        label = (f.get("label") or "").strip()
        target = (f.get("target_url") or "").strip()
        image = (f.get("image_url") or "").strip()
        if not label:
            return self.send_html(views.admin_banners(db.rows("SELECT * FROM banners ORDER BY id DESC"), views.msg("Primary text is required"), self.csrf()), 400)
        if not target.startswith(("http://", "https://")):
            return self.send_html(views.admin_banners(db.rows("SELECT * FROM banners ORDER BY id DESC"), views.msg("Target URL must start with http:// or https://"), self.csrf()), 400)
        # locally hosted creative work too, but only inside public/banners/ so
        # the field can never be abused to read other files from the server
        if image and not (image.startswith(("http://", "https://")) or re.fullmatch(r"/banners/[a-z0-9._-]+", image)):
            return self.send_html(views.admin_banners(db.rows("SELECT * FROM banners ORDER BY id DESC"), views.msg("Image URL must start with http://, https:// or be a /banners/ file"), self.csrf()), 400)
        db.run("INSERT INTO banners (slot, label, sub, image_url, target_url, active, impressions, clicks) VALUES (?, ?, ?, ?, ?, 1, 0, 0)",
                ("inline" if f.get("slot") == "inline" else "hero", label[:40], (f.get("sub") or "").strip()[:70], image[:500] or None, target[:500]))
        return self.redirect("/admin/banners")

    def book(self):
        f = self.form()
        tier = f.get("tier") if f.get("tier") in ("hero", "inline", "featured") else ""
        label = (f.get("label") or "").strip()[:60]
        contact = (f.get("contact") or "").strip()[:120]
        url = (f.get("url") or "").strip()[:500]
        # validation errors are free; the rate limit only bounds real inserts,
        # so a human who mistypes twice is never locked out by bots' noise
        if f.get("website") or not f.get("ts") or not f.get("ts").isdigit() or time.time() - int(f["ts"]) < 3 or time.time() - int(f["ts"]) > 86400:
            return self.send_html(views.book_form(views.msg("Received. We will reply within 48 hours.", True)))
        if not tier or not label or not contact or not url.startswith(("http://", "https://")):
            return self.send_html(views.book_form(views.msg("Tier, name, contact and a valid target URL are required."), tier, f), 400)
        if guard.limited("adreq:" + self.ip(), *guard.LIMITS["adreq"]):
            return self.send_html(views.page_msg("Slow down", "Too many booking requests from your address. Try again later."), 429)
        db.run("INSERT INTO ad_requests (tier, label, contact, url, message, status, created_at) VALUES (?, ?, ?, ?, ?, 'pending', datetime('now'))",
                (tier, label, contact, url, (f.get("message") or "").strip()[:500]))
        return self.send_html(views.book_form(views.msg("Received. We will reply within 48 hours with placement details.", True)))

    def alert_add(self):
        f = self.form()
        title = (f.get("title") or "").strip()[:90]
        level = f.get("level") if f.get("level") in ("info", "warning", "critical") else "info"
        url = (f.get("url") or "").strip()
        if not title:
            return self.send_html(views.admin_alerts(db.rows("SELECT * FROM alerts ORDER BY id DESC"), views.msg("Title is required"), self.csrf()), 400)
        if url and not url.startswith(("http://", "https://")):
            return self.send_html(views.admin_alerts(db.rows("SELECT * FROM alerts ORDER BY id DESC"), views.msg("URL must start with http:// or https://"), self.csrf()), 400)
        db.run("INSERT INTO alerts (title, body, level, url, active, created_at) VALUES (?, ?, ?, ?, 1, datetime('now'))",
                (title, (f.get("body") or "").strip()[:400], level, url[:500] or None))
        return self.redirect("/admin/alerts")

    def alert_action(self, raw_id, action):
        if not raw_id.isdigit() or not db.one("SELECT id FROM alerts WHERE id = ?", (raw_id,)):
            return self.not_found()
        if action == "toggle":
            db.run("UPDATE alerts SET active = 1 - active WHERE id = ?", (raw_id,))
        elif action == "delete":
            db.run("DELETE FROM alerts WHERE id = ?", (raw_id,))
        return self.redirect("/admin/alerts")

    def check_action(self, raw_id):
        # one link per request keeps the handler under the per-request timeout;
        # batch sweeps belong to `python3 checker.py` on the server
        if not raw_id.isdigit() or not db.one("SELECT id FROM links WHERE id = ? AND status = 'live'", (raw_id,)):
            return self.not_found()
        checker.check_one(int(raw_id))
        return self.redirect("/admin/checks")

    def ad_action(self, raw_id):
        if not raw_id.isdigit() or not db.one("SELECT id FROM ad_requests WHERE id = ?", (raw_id,)):
            return self.not_found()
        action = self.path.rsplit("/", 1)[-1]
        if action == "accept":
            db.run("UPDATE ad_requests SET status = 'accepted' WHERE id = ?", (raw_id,))
        elif action == "reject":
            db.run("UPDATE ad_requests SET status = 'rejected' WHERE id = ?", (raw_id,))
        elif action == "delete":
            db.run("DELETE FROM ad_requests WHERE id = ?", (raw_id,))
        return self.redirect("/admin/ads")

    def setup_password(self):
        f = self.form()
        expected = db.setting("setup_token")
        # the token is only shown on the server console, so a fresh install
        # cannot be claimed by whoever reaches the page first
        if not expected or not hmac.compare_digest(f.get("token") or "", expected):
            return self.send_html(views.admin_setup(views.msg("Invalid or missing setup token. Read it from the server console.")), 403)
        password = f.get("password") or ""
        if len(password) < 8:
            return self.send_html(views.admin_setup(views.msg("Password must be at least 8 characters."), f.get("token", "")), 400)
        if password != f.get("confirm"):
            return self.send_html(views.admin_setup(views.msg("Passwords do not match."), f.get("token", "")), 400)
        db.put_setting("password_hash", db.hash_password(password))
        db.run("DELETE FROM settings WHERE key = 'setup_token'")
        token = secrets.token_urlsafe(24)
        SESSIONS[token] = {"t": time.time(), "csrf": secrets.token_urlsafe(16)}
        return self.redirect("/admin", self.cookie(token, SESSION_TTL))

    def save_settings(self):
        f = self.form()
        for key in ("site_name", "tagline", "hero_title", "hero_sub", "contact", "ad_price_hero", "ad_price_inline", "ad_price_featured"):
            if key not in f:
                continue
            value = f[key].strip()
            db.put_setting(key, value)
        new_password = f.get("new_password") or ""
        if new_password:
            if len(new_password) < 8:
                return self.send_html(views.admin_settings(views.msg("Password must be at least 8 characters."), self.csrf()), 400)
            db.put_setting("password_hash", db.hash_password(new_password))
        return self.send_html(views.admin_settings(views.msg("Saved", True), self.csrf()))


if __name__ == "__main__":
    # seed() also runs init(); on an existing database it is a no-op
    db.seed()
    if not db.setting("password_hash"):
        token = secrets.token_urlsafe(16)
        db.put_setting("setup_token", token)
        print("FIRST-RUN SETUP: no admin password set yet.", flush=True)
        print("Open /admin/setup and use this one-time token: %s" % token, flush=True)
        print("The token is required only until the password is saved.", flush=True)
    print("http://localhost:%d" % PORT)
    ThreadingHTTPServer(("127.0.0.1", PORT), App).serve_forever()
