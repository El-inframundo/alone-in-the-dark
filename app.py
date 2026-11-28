import re
import secrets
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import db
import views

PORT = 8000
SESSIONS = set()
SLUG_RE = re.compile("[^a-z0-9]+")


class App(BaseHTTPRequestHandler):
    def send_html(self, body, code=200):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def redirect(self, where):
        self.send_response(302)
        self.send_header("Location", where)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def file(self, name):
        path = views.ROOT / "public" / name
        if not path.is_file():
            return self.not_found()
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/css; charset=utf-8" if name.endswith(".css") else "application/octet-stream")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def not_found(self):
        self.send_html(views.layout("Not found", "<section class=" + chr(34) + "block" + chr(34) + "><h1 class=" + chr(34) + "h1" + chr(34) + ">404</h1><p class=" + chr(34) + "muted" + chr(34) + ">هذه الصفحة Not foundة. <a href=" + chr(34) + "/" + chr(34) + ">Home</a></p></section>"), 404)

    def form(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace")
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}

    def sid(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            key, _, value = part.strip().partition("=")
            if key == "sid":
                return value
        return None

    def authed(self):
        return self.sid() in SESSIONS

    def options(self):
        rows = db.rows("SELECT * FROM categories ORDER BY sort")
        return "".join(views.tpl("option", {"slug": views.esc(r["slug"]), "name": views.esc(r["name"])}) for r in rows)

    def unique_slug(self, text):
        base = SLUG_RE.sub("-", text.lower()).strip("-")[:60] or "link-" + secrets.token_hex(3)
        slug, n = base, 2
        while db.one("SELECT id FROM links WHERE slug = ?", (slug,)):
            slug = base + "-" + str(n)
            n += 1
        return slug

    def go(self, raw_id):
        row = db.one("SELECT id, url FROM links WHERE id = ?", (raw_id,))
        if not row:
            return self.not_found()
        db.run("UPDATE links SET clicks = clicks + 1 WHERE id = ?", (row["id"],))
        return self.redirect(row["url"])

    def banner_go(self, raw_id):
        row = db.one("SELECT id, target_url FROM banners WHERE id = ?", (raw_id,))
        if not row:
            return self.not_found()
        db.run("UPDATE banners SET clicks = clicks + 1 WHERE id = ?", (row["id"],))
        return self.redirect(row["target_url"] or "/")

    def dash(self):
        pending = db.rows("SELECT l.*, c.name, c.icon FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? ORDER BY l.id DESC", ("pending",))
        links = db.rows("SELECT l.*, c.name, c.icon FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status != ? ORDER BY l.id DESC LIMIT 200", ("pending",))
        return self.send_html(views.admin_dash(pending, links))

    def do_GET(self):
        path, _, query = self.path.partition("?")
        p = urllib.parse.parse_qs(query)
        if path == "/":
            return self.send_html(views.home())
        if path == "/style.css":
            return self.file("style.css")
        if path == "/latest":
            return self.send_html(views.latest())
        if path == "/search":
            return self.send_html(views.search((p.get("q") or [""])[0].strip()[:80]))
        if path == "/submit":
            return self.send_html(views.submit_form(options=self.options()))
        if path == "/advertise":
            return self.send_html(views.advertise())
        if path == "/contact":
            return self.send_html(views.contact())
        if path.startswith("/c/"):
            sort = (p.get("sort") or ["new"])[0]
            page = views.category(path[3:], "clicks" if sort == "clicks" else "new")
            return self.send_html(page) if page else self.not_found()
        if path.startswith("/link/"):
            row = db.one("SELECT l.*, c.name, c.icon, c.slug AS cat_slug FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.slug = ? AND l.status = ?", (path[6:], "live"))
            return self.send_html(views.detail(row)) if row else self.not_found()
        if path.startswith("/go/"):
            return self.go(path[4:])
        if path.startswith("/banner/"):
            return self.banner_go(path[8:])
        if path == "/admin":
            return self.dash() if self.authed() else self.send_html(views.admin_login())
        if path == "/admin/banners":
            return self.send_html(views.admin_banners(db.rows("SELECT * FROM banners ORDER BY id DESC"))) if self.authed() else self.redirect("/admin")
        if path == "/admin/settings":
            return self.send_html(views.admin_settings()) if self.authed() else self.redirect("/admin")
        return self.not_found()

    def do_POST(self):
        path = self.path.partition("?")[0]
        parts = path.strip("/").split("/")
        if path == "/submit":
            return self.submit()
        if path == "/admin/login":
            if self.form().get("password") == db.setting("password", "alone"):
                token = secrets.token_urlsafe(24)
                SESSIONS.add(token)
                return self.redirect("/admin")
            return self.send_html(views.admin_login(views.msg("Incorrect password")), 401)
        if path == "/admin/logout":
            SESSIONS.discard(self.sid())
            return self.redirect("/admin")
        if not self.authed():
            return self.redirect("/admin")
        if parts[:2] == ["admin", "link"] and len(parts) == 4:
            return self.link_action(parts[2], parts[3])
        if parts[:2] == ["admin", "banner"] and len(parts) == 4:
            return self.banner_action(parts[2], parts[3])
        if path == "/admin/banner/add":
            return self.banner_add()
        if path == "/admin/settings":
            return self.save_settings()
        return self.not_found()

    def submit(self):
        f = self.form()
        title = (f.get("title") or "").strip()[:80]
        url = (f.get("url") or "").strip()[:500]
        if not title or not url.startswith("http"):
            return self.send_html(views.submit_form(views.msg("Name is required and the URL must start with http"), self.options()), 400)
        cat = db.one("SELECT id FROM categories WHERE slug = ?", (f.get("category") or "",))
        db.run("INSERT INTO links (slug, title, url, description, category_id, tags, verified, sponsored, clicks, created_at, status) VALUES (?, ?, ?, ?, ?, ?, 0, 0, 0, datetime(\"now\"), ?)",
                (self.unique_slug(title), title, url, (f.get("description") or "").strip()[:240], cat["id"] if cat else None, (f.get("tags") or "").strip()[:120], "pending"))
        return self.send_html(views.submit_form(views.msg("Received. It will be reviewed within 48 hours.", True), self.options()))

    def link_action(self, raw_id, action):
        if action == "approve":
            db.run("UPDATE links SET status = ? WHERE id = ?", ("live", raw_id))
        elif action == "reject":
            db.run("UPDATE links SET status = ? WHERE id = ?", ("rejected", raw_id))
        elif action == "delete":
            db.run("DELETE FROM links WHERE id = ?", (raw_id,))
        elif action == "verify":
            db.run("UPDATE links SET verified = 1 - verified WHERE id = ?", (raw_id,))
        elif action == "sponsor":
            db.run("UPDATE links SET sponsored = 1 - sponsored WHERE id = ?", (raw_id,))
        return self.redirect("/admin")

    def banner_action(self, raw_id, action):
        if action == "toggle":
            db.run("UPDATE banners SET active = 1 - active WHERE id = ?", (raw_id,))
        elif action == "delete":
            db.run("DELETE FROM banners WHERE id = ?", (raw_id,))
        return self.redirect("/admin/banners")

    def banner_add(self):
        f = self.form()
        if (f.get("label") or "").strip() and (f.get("target_url") or "").startswith("http"):
            db.run("INSERT INTO banners (slot, label, sub, image_url, target_url, active, impressions, clicks) VALUES (?, ?, ?, ?, ?, 1, 0, 0)",
                    ("inline" if f.get("slot") == "inline" else "hero", f["label"].strip()[:40], (f.get("sub") or "").strip()[:70], None, f["target_url"].strip()[:500]))
        return self.redirect("/admin/banners")

    def save_settings(self):
        f = self.form()
        for key in ("site_name", "tagline", "hero_title", "hero_sub", "contact", "password"):
            if key in f:
                db.put_setting(key, f[key].strip())
        return self.send_html(views.admin_settings(views.msg("Saved", True)))


if __name__ == "__main__":
    db.init()
    print("http://localhost:%d" % PORT)
    HTTPServer(("127.0.0.1", PORT), App).serve_forever()
