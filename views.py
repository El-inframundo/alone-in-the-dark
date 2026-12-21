import html
import pathlib
import re
import time
import urllib.parse

import db
import guard

ROOT = pathlib.Path(__file__).resolve().parent

LINK_COLS = "l.id, l.slug, l.title, l.url, l.description, l.tags, l.status, l.verified, l.sponsored, l.clicks, l.created_at, l.network, l.verified_at, c.name, c.icon"
BANNER_COLS = "id, slot, label, sub, image_url, target_url, active, impressions, clicks"
CAT_COLS = "id, slug, name, icon, blurb, sort"

NAV = [("cats", "/#cats", "Categories"), ("latest", "/latest", "Latest"), ("alerts", "/alerts", "Alerts"), ("submit", "/submit", "Submit"), ("advertise", "/advertise", "Advertise")]

PER_PAGE = 30
TIERS = [
    ("Hero", "ad_price_hero", ["Top of the homepage", "1200px wide image", "Monthly click report"], " hot"),
    ("Inline", "ad_price_inline", ["Card between sections", "Clear ad badge", "Monthly click report"], ""),
    ("Featured listing", "ad_price_featured", ["Highlighted card in a category", "Featured badge", "Review priority"], ""),
]


def email_line(value):
    return '<p class="muted">Contact: ' + esc(value) + "</p>" if value else ""


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def urlq(value):
    return html.escape(urllib.parse.quote("" if value is None else str(value), safe=""), quote=True)


PLACEHOLDER = re.compile(r"\{\{([a-z_]+)\}\}")


def tpl(name, data=None):
    raw = (ROOT / "tpl" / (name + ".html")).read_text(encoding="utf-8")
    data = data or {}
    # single pass: substituted values are never re-scanned for placeholders
    return PLACEHOLDER.sub(lambda m: str(data.get(m.group(1), m.group(0))), raw)


def nav(active):
    return "".join(tpl("nav_link", {"cls": "nav-link on" if key == active else "nav-link", "href": href, "label": label}) for key, href, label in NAV)


def stats_block():
    s = db.stats()
    return (tpl("stat", {"value": s["live"], "label": "live links"})
        + tpl("stat", {"value": s["cats"], "label": "categories"})
        + tpl("stat", {"value": s["fresh"], "label": "new today"}))


def brand_mark(site):
    words = site.split()
    if len(words) < 3:
        return esc(site)
    return esc(words[0]) + ' <span class="thin">' + esc(" ".join(words[1:-1])) + "</span> " + esc(words[-1])


def layout(title, body, active=""):
    s = db.stats()
    site = db.setting("site_name", "") or "ALONE IN THE DARK"
    tagline = db.setting("tagline", "")
    page_title = esc(title) if title == site else esc(title) + " — " + esc(site)
    # avoid a dangling em dash in the footer when the tagline is blank
    foot = esc(site) + (" — " + esc(tagline) if tagline else "")
    return tpl("layout", {
        "page_title": page_title,
        "meta_desc": esc(tagline or "A curated directory of onion and clearnet services."),
        "body": body,
        "nav": nav(active),
        "ticker": tpl("ticker", {"live": s["live"], "cats": s["cats"], "fresh": s["fresh"]}),
        "brand": brand_mark(site),
        "site": esc(site),
        "foot": foot,
    })


def msg(text, good=False):
    return tpl("msg", {"cls": "good" if good else "bad", "text": esc(text)})


def card(row, flags=""):
    badges = ""
    if row["verified"]:
        badges += tpl("badge", {"cls": "ok", "text": "Verified"})
    if row["sponsored"]:
        badges += tpl("badge", {"cls": "sp", "text": "Featured"})
    if (row["network"] or "") == "onion":
        badges += tpl("badge", {"cls": "net", "text": "Onion"})
    tags = "".join(tpl("tag_link", {"tag": esc(t.strip()), "q": urlq(t.strip())}) for t in (row["tags"] or "").split(",") if t.strip())
    cat = esc((row["icon"] or "") + " " + (row["name"] or "Uncategorised"))
    return tpl("card", {
        "flags": flags,
        "cat": cat,
        "badges": badges,
        "slug": esc(row["slug"]),
        "title": esc(row["title"]),
        "desc": esc(row["description"]),
        "tags": tags,
        "clicks": row["clicks"],
        "id": row["id"],
    })


def banner_image(url):
    if not url:
        return ""
    return '<img class="banner-img" src="' + esc(url) + '" alt="" loading="lazy">'


def banner_slot(slot, viewer=""):
    rows = db.rows("SELECT " + BANNER_COLS + " FROM banners WHERE slot = ? AND active = 1 ORDER BY id", (slot,))
    if not rows:
        return ""
    if not guard.seen_recently("imp:" + viewer, slot, 60):
        db.run("UPDATE banners SET impressions = impressions + 1 WHERE slot = ? AND active = 1", (slot,))
    items = "".join(tpl("banner", {"id": r["id"], "label": esc(r["label"]), "sub": esc(r["sub"]), "image": banner_image(r["image_url"])}) for r in rows)
    return tpl("banner_slot", {"slot": slot, "items": items})


def listing(kicker, heading, cards, active, filters="", sub=""):
    body = tpl("list", {
        "kicker": esc(kicker),
        "heading": esc(heading),
        "sub": sub,
        "filters": filters,
        "cards": cards,
        "empty": "" if cards else tpl("empty"),
    })
    return layout(heading, body, active)


def home(viewer=""):
    s = db.stats()
    cats = db.rows("SELECT " + CAT_COLS + ", (SELECT COUNT() FROM links l WHERE l.category_id = categories.id AND l.status = ?) AS n FROM categories ORDER BY sort", ("live",))
    tiles = "".join(tpl("cat_tile", {"slug": esc(r["slug"]), "icon": esc(r["icon"]), "name": esc(r["name"]), "count": r["n"]}) for r in cats)
    latest = db.rows("SELECT " + LINK_COLS + " FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? ORDER BY l.created_at DESC, l.id DESC LIMIT 8", ("live",))
    body = tpl("home", {
        # blank settings would leave an empty hero, so fall back to the copy
        "hero_title": esc(db.setting("hero_title", "") or "Find onion services worth trusting."),
        "hero_sub": esc(db.setting("hero_sub", "") or "A hand-checked directory of onion links, built for privacy and speed."),
        "stats": stats_block(),
        "cats": tiles,
        "cats_count": s["cats"],
        "banners_hero": banner_slot("hero", viewer),
        "banner_inline": banner_slot("inline", viewer),
        "alerts": home_alerts(),
        "cards": "".join(card(r, " sp" if r["sponsored"] else "") for r in latest),
    })
    return layout(db.setting("site_name", "") or "ALONE IN THE DARK", body, "cats")


def cat_chips(slug, sort, net):
    base = "/c/" + esc(slug) + "?"
    out = ""
    for key, label in [("new", "Newest"), ("clicks", "Most clicked")]:
        on = " on" if key == sort else ""
        out += tpl("filter_link", {"on": on, "href": base + "sort=" + key + ("&amp;net=" + net if net else ""), "label": label})
    out += tpl("filter_link", {"on": "", "href": base + "sort=" + sort, "label": "All"})
    for key, label in [("onion", "Onion only"), ("clearnet", "Clearnet only")]:
        on = " on" if key == net else ""
        out += tpl("filter_link", {"on": on, "href": base + "sort=" + sort + "&amp;net=" + key, "label": label})
    return out


def pager_html(prefix, page, pages):
    if pages <= 1:
        return ""
    prev = '<a class="btn ghost sm" href="' + prefix + str(page - 1) + '">Newer</a>' if page > 1 else ""
    nxt = '<a class="btn ghost sm" href="' + prefix + str(page + 1) + '">Older</a>' if page < pages else ""
    return tpl("pager", {"prev": prev, "next": nxt, "info": "Page %d of %d" % (page, pages)})


def category(slug, sort="new", page=1, net=""):
    row = db.one("SELECT " + CAT_COLS + " FROM categories WHERE slug = ?", (slug,))
    if not row:
        return None
    net_sql = ""
    args = ["live", row["id"]]
    if net in ("onion", "clearnet"):
        net_sql = " AND l.network = ?"
        args.append(net)
    total = db.one("SELECT COUNT() AS n FROM links l WHERE l.status = ? AND l.category_id = ?" + net_sql, args)["n"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(max(page, 1), pages)
    order = "l.clicks DESC" if sort == "clicks" else "l.created_at DESC"
    rows = db.rows("SELECT " + LINK_COLS + " FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? AND l.category_id = ?" + net_sql + " ORDER BY " + order + " LIMIT ? OFFSET ?", args + [PER_PAGE, (page - 1) * PER_PAGE])
    sub = "<p class=" + chr(34) + "muted" + chr(34) + ">" + esc(row["blurb"] or "") + "</p>"
    cards = "".join(card(r, " sp" if r["sponsored"] else "") for r in rows) + pager_html("/c/" + esc(slug) + "?sort=" + sort + ("&amp;net=" + net if net else "") + "&amp;page=", page, pages)
    return listing("CATEGORY", row["name"], cards, "cats", cat_chips(slug, sort, net), sub)


def search(q, page=1):
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    where = " WHERE l.status = ? AND (l.title LIKE ? ESCAPE '\\' OR l.description LIKE ? ESCAPE '\\' OR l.tags LIKE ? ESCAPE '\\')"
    total = db.one("SELECT COUNT() AS n FROM links l" + where, ("live", like, like, like))["n"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(max(page, 1), pages)
    rows = db.rows("SELECT " + LINK_COLS + " FROM links l LEFT JOIN categories c ON c.id = l.category_id" + where + " ORDER BY l.clicks DESC LIMIT ? OFFSET ?", ("live", like, like, like, PER_PAGE, (page - 1) * PER_PAGE))
    heading = "Search: " + q if q else "Search"
    cards = "".join(card(r) for r in rows) + pager_html("/search?q=" + urlq(q) + "&amp;page=", page, pages)
    return listing("SEARCH", heading, cards, "")


def latest():
    rows = db.rows("SELECT " + LINK_COLS + " FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? ORDER BY l.created_at DESC, l.id DESC LIMIT 60", ("live",))
    return listing("LATEST", "Latest additions", "".join(card(r) for r in rows), "latest")


def detail(row):
    tags = "".join(tpl("tag_link", {"tag": esc(t.strip()), "q": urlq(t.strip())}) for t in (row["tags"] or "").split(",") if t.strip())
    cat_slug = row["cat_slug"] or ""
    cat_name = row["name"] or "Uncategorised"
    body = tpl("link", {
        "kicker": "LINK",
        "title": esc(row["title"]),
        "url": esc(row["url"]),
        "desc": esc(row["description"]),
        "id": row["id"],
        "cat_slug": esc(cat_slug),
        "cat_name": esc(cat_name),
        "cat_link": "" if not cat_slug else tpl("cat_back", {"slug": esc(cat_slug), "name": esc(cat_name)}),
        "tags": tags,
        "clicks": row["clicks"],
        "added": esc((row["created_at"] or "")[:10]),
        "net": "Onion service" if (row["network"] or "") == "onion" else "Clearnet",
        "status": ("Verified on " + (row["verified_at"] or "")[:10]) if row["verified"] and row["verified_at"] else ("Verified" if row["verified"] else "Not verified"),
    })
    return layout(row["title"], body)


def submit_form(message="", options="", data=None):
    # echo what was typed so a validation error does not wipe the whole form
    data = data or {}
    body = tpl("submit", {
        "ts": str(int(time.time())),
        "msg": message,
        "options": options,
        "title": esc(data.get("title", "")),
        "url": esc(data.get("url", "")),
        "desc": esc(data.get("description", "")),
        "tags": esc(data.get("tags", "")),
        "email": esc(data.get("email", "")),
    })
    return layout("Submit a link", body, "submit")


def advertise():
    tiers = ""
    for name, key, points, hot in TIERS:
        tiers += tpl("tier", {"hot": hot, "name": esc(name), "price": esc(db.setting(key, "contact us")), "points": "".join(tpl("point", {"text": esc(p)}) for p in points)})
    body = tpl("advertise", {"site": esc(db.setting("site_name", "") or "ALONE IN THE DARK"), "tiers": tiers})
    return layout("Advertise", body, "advertise")


def book_form(message="", tier="", data=None):
    data = data or {}
    body = tpl("book", {
        "msg": message,
        "tier": esc(tier),
        "tier_sel_hero": " selected" if tier == "hero" else "",
        "tier_sel_inline": " selected" if tier == "inline" else "",
        "tier_sel_featured": " selected" if tier == "featured" else "",
        "ts": str(int(time.time())),
        "label": esc(data.get("label", "")),
        "url": esc(data.get("url", "")),
        "contact": esc(data.get("contact", "")),
        "message": esc(data.get("message", "")),
    })
    return layout("Book an ad slot", body, "advertise")


CHECK_LABEL = {"up": "UP", "down": "DOWN", "skip": "SKIP"}
ALERT_LEVELS = ("info", "warning", "critical")
ALERT_LABEL = {"info": "INFO", "warning": "WARNING", "critical": "CRITICAL"}


def alert_item(row):
    link = ""
    if row["url"]:
        link = '<a class="alert-link" href="' + esc(row["url"]) + '">More info &rarr;</a>'
    return tpl("alert", {
        "level": esc(row["level"] or "info"),
        "level_label": esc(ALERT_LABEL.get(row["level"], "INFO")),
        "created": esc((row["created_at"] or "")[:10]),
        "title": esc(row["title"]),
        "body": esc(row["body"]),
        "link": link,
    })


def home_alerts():
    # hidden entirely when there is nothing active: the homepage never shows
    # an empty warnings box
    rows = db.rows("SELECT * FROM alerts WHERE active = 1 ORDER BY created_at DESC, id DESC LIMIT 3")
    if not rows:
        return ""
    return tpl("home_alerts", {"items": "".join(alert_item(r) for r in rows)})


def alerts_page():
    rows = db.rows("SELECT * FROM alerts WHERE active = 1 ORDER BY created_at DESC, id DESC")
    body = tpl("alerts", {
        "count": len(rows),
        "items": "".join(alert_item(r) for r in rows),
        "empty": "" if rows else tpl("empty"),
    })
    return layout("Security alerts", body, "alerts")


def admin_alerts(rows, message="", csrf=""):
    items = ""
    for r in rows:
        items += tpl("admin_alert", {
            "id": r["id"],
            "csrf": esc(csrf),
            "level": esc(r["level"] or "info"),
            "level_label": esc(ALERT_LABEL.get(r["level"], "INFO")),
            "cls": "ok" if r["active"] else "wait",
            "state": "Active" if r["active"] else "Archived",
            "title": esc(r["title"]),
            "body": esc(r["body"]),
            "created": esc((r["created_at"] or "")[:10]),
            "url_line": (" &middot; " + esc(r["url"])) if r["url"] else "",
            "toggle_label": "Archive" if r["active"] else "Restore",
        })
    body = tpl("admin_alerts", {
        "csrf": esc(csrf),
        "msg": message,
        "items": items,
        "count": len(rows),
        "empty": "" if rows else tpl("empty"),
    })
    return layout("Security alerts", body)


def admin_checks(rows, message="", csrf=""):
    # worst first: failing links, then never-checked, then healthy ones;
    # the checker only reports -- badge decisions stay with the admin
    def order(r):
        st = r["check_status"] or ""
        return {"down": 0, "": 1, "skip": 2, "up": 3}.get(st, 2)
    items = ""
    for r in sorted(rows, key=order):
        st = r["check_status"] or "never"
        cls = {"up": "ok", "down": "bad", "skip": "wait"}.get(r["check_status"], "wait")
        detail = ""
        if r["check_status"]:
            bits = []
            if r["check_code"]:
                bits.append("HTTP %d" % r["check_code"])
            if r["check_ms"] is not None:
                bits.append("%d ms" % r["check_ms"])
            if r["fail_count"]:
                bits.append("%d failed checks" % r["fail_count"])
            bits.append((r["check_at"] or "")[:16])
            detail = " &middot; ".join(bits)
        else:
            detail = "not checked yet"
        items += tpl("admin_check", {
            "id": r["id"],
            "csrf": esc(csrf),
            "title": esc(r["title"]),
            "url": esc(r["url"]),
            "net": esc((r["network"] or "clearnet").title()),
            "cls": cls,
            "state": esc(CHECK_LABEL.get(r["check_status"], "NEVER")),
            "detail": detail,
        })
    body = tpl("admin_checks", {"csrf": esc(csrf), "msg": message, "items": items})
    return layout("Availability checks", body)


def admin_ads(rows, message="", csrf=""):
    items = ""
    for r in rows:
        items += tpl("admin_ad", {
            "id": r["id"],
            "csrf": esc(csrf),
            "tier": esc((r["tier"] or "?").title()),
            "state": esc((r["status"] or "pending").title()),
            "label": esc(r["label"]),
            "contact": esc(r["contact"]),
            "url": esc(r["url"]),
            "message": esc(r["message"]),
            "created": esc((r["created_at"] or "")[:10]),
        })
    body = tpl("admin_ads", {"csrf": esc(csrf), "msg": message, "requests": items})
    return layout("Ad requests", body)


def contact():
    # a blank setting would leave an empty paragraph where the address belongs
    addr = db.setting("contact", "")
    body = tpl("contact", {"contact": esc(addr) if addr else "Address coming soon."})
    return layout("Contact", body)


def admin_login(message=""):
    return layout("Admin sign in", tpl("admin_login", {"msg": message}))


def admin_setup(message="", token=""):
    return layout("First-run setup", tpl("admin_setup", {"msg": message, "token": esc(token)}))


def admin_dash(pending, links, page=1, pages=1, total=0, csrf=""):
    s = db.stats()
    pend = ""
    for r in pending:
        pend += tpl("pending", {"id": r["id"], "csrf": esc(csrf), "cat": esc((r["icon"] or "") + " " + (r["name"] or "Uncategorised")), "title": esc(r["title"]), "url": esc(r["url"]), "desc": esc(r["description"]), "email": email_line(r["email"])})
    rows = ""
    for r in links:
        badges = tpl("badge", {"cls": "ok", "text": "Verified"}) if r["verified"] else ""
        if r["sponsored"]:
            badges += tpl("badge", {"cls": "sp", "text": "Featured"})
        rows += tpl("admin_link", {
            "id": r["id"],
            "csrf": esc(csrf),
            "cat": esc((r["icon"] or "") + " " + (r["name"] or "Uncategorised")),
            "badges": badges,
            "slug": esc(r["slug"]),
            "title": esc(r["title"]),
            "clicks": r["clicks"],
            "status": esc(r["status"]),
            "verify_label": "Unverify" if r["verified"] else "Verify",
            "sponsor_label": "Unfeature" if r["sponsored"] else "Feature",
        })
    pager = ""
    if pages > 1:
        prev = '<a class="btn ghost sm" href="/admin?page=%d">Newer</a>' % (page - 1) if page > 1 else ""
        nxt = '<a class="btn ghost sm" href="/admin?page=%d">Older</a>' % (page + 1) if page < pages else ""
        pager = tpl("pager", {"prev": prev, "next": nxt, "info": "Page %d of %d" % (page, pages)})
    body = tpl("admin_dash", {"csrf": esc(csrf), "stats": stats_block(), "pending": pend, "pending_count": len(pending), "links": rows, "links_count": total, "pager": pager})
    return layout("Admin panel", body)


def admin_banners(rows, message="", csrf=""):
    items = ""
    for r in rows:
        items += tpl("admin_banner", {
            "id": r["id"],
            "csrf": esc(csrf),
            "slot": esc(r["slot"]),
            "state": "Active" if r["active"] else "Paused",
            "label": esc(r["label"]),
            "sub": esc(r["sub"]),
            "impressions": r["impressions"],
            "clicks": r["clicks"],
            "ctr": ("%.1f%%" % (100.0 * r["clicks"] / r["impressions"])) if r["impressions"] else "-",
            "toggle_label": "Pause" if r["active"] else "Resume",
        })
    body = tpl("admin_banners", {"csrf": esc(csrf), "msg": message, "banners": items})
    return layout("Banners", body)


def admin_settings(message="", csrf=""):
    data = {k: esc(db.setting(k, "")) for k in ("site_name", "tagline", "hero_title", "hero_sub", "contact", "ad_price_hero", "ad_price_inline", "ad_price_featured")}
    data["msg"] = message
    data["csrf"] = esc(csrf)
    return layout("Settings", tpl("admin_settings", data))


def page_msg(title, text):
    return layout(title, tpl("page_msg", {"title": esc(title), "text": esc(text)}))


def legal():
    body = tpl("legal", {})
    return layout("Privacy and disclaimer", body)


def norm_url(url):
    parts = urllib.parse.urlsplit(url.strip().lower())
    return parts.netloc + parts.path.rstrip("/")


def find_same_url(url):
    want = norm_url(url)
    for row in db.rows("SELECT slug, status, url FROM links"):
        if norm_url(row["url"]) == want:
            return row
    return None


# donation addresses are kept VERBATIM as provided by the operator;
# never edit, reformat or shorten them
BTC_ADDRESS = 'bc1qphr4argkfgfe96yx2czremle5uknugtatr3u7f'
XMR_ADDRESS = '42fxnPXe662Vv8GENMg18W1YXK5BtFvzjd2LDYhpsEywDaX4mGBndXbSMNgmaSh6hyMZhbLGLjQrN6JJ4CGRKU4V8VT9BHQ'


def donate():
    import qr
    body = tpl("donate", {
        "btc": esc(BTC_ADDRESS),
        "xmr": esc(XMR_ADDRESS),
        "qr_btc": qr.qr_svg(BTC_ADDRESS),
        "qr_xmr": qr.qr_svg(XMR_ADDRESS),
    })
    return layout("Support the project", body)


def not_found():
    return layout("Page not found", tpl("not_found"))
