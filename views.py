import html
import pathlib

import db

ROOT = pathlib.Path(__file__).resolve().parent

NAV = [("cats", "/#cats", "التصنيفات"), ("latest", "/latest", "الأحدث"), ("submit", "/submit", "أضف رابطاً"), ("advertise", "/advertise", "أعلن معنا")]

TIERS = [
    ("Hero", "64", ["ظهور أعلى الصفحة الرئيسية", "صورة بعرض 1200 بكسل", "تقرير نقرات شهري"], " hot"),
    ("Inline", "38", ["بطاقة بين الأقسام", "شارة إعلان واضحة", "تقرير نقرات شهري"], ""),
    ("إدراج مميز", "19", ["بطاقة مميّزة داخل التصنيف", "شارة مميز", "أولوية في المراجعة"], ""),
]


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def tpl(name, data=None):
    raw = (ROOT / "tpl" / (name + ".html")).read_text(encoding="utf-8")
    for key, value in (data or {}).items():
        raw = raw.replace("{{" + key + "}}", str(value))
    return raw


def nav(active):
    return "".join(tpl("nav_link", {"cls": "nav-link on" if key == active else "nav-link", "href": href, "label": label}) for key, href, label in NAV)


def stats_block():
    s = db.stats()
    return (tpl("stat", {"value": s["live"], "label": "رابط حي"})
            + tpl("stat", {"value": s["cats"], "label": "تصنيف"})
            + tpl("stat", {"value": s["fresh"], "label": "جديد اليوم"}))


def layout(title, body, active=""):
    s = db.stats()
    return tpl("layout", {
        "title": esc(title),
        "body": body,
        "nav": nav(active),
        "ticker": tpl("ticker", {"live": s["live"], "cats": s["cats"], "fresh": s["fresh"]}),
        "site": esc(db.setting("site_name", "ALONE IN THE DARK")),
        "tagline": esc(db.setting("tagline", "")),
    })


def msg(text, good=False):
    return tpl("msg", {"cls": "good" if good else "bad", "text": esc(text)})


def card(row, flags=""):
    badges = ""
    if row["verified"]:
        badges += tpl("badge", {"cls": "ok", "text": "موثّق"})
    if row["sponsored"]:
        badges += tpl("badge", {"cls": "sp", "text": "مميز"})
    tags = "".join(tpl("tag_link", {"tag": esc(t.strip())}) for t in (row["tags"] or "").split(",") if t.strip())
    cat = esc((row["icon"] or "") + " " + (row["name"] or "غير مصنف"))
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


def banner_slot(slot):
    rows = db.rows("SELECT * FROM banners WHERE slot = ? AND active = 1 ORDER BY id", (slot,))
    if not rows:
        return ""
    db.run("UPDATE banners SET impressions = impressions + 1 WHERE slot = ? AND active = 1", (slot,))
    items = "".join(tpl("banner", {"id": r["id"], "label": esc(r["label"]), "sub": esc(r["sub"])}) for r in rows)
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


def home():
    s = db.stats()
    cats = db.rows("SELECT c.*, (SELECT COUNT(*) FROM links l WHERE l.category_id = c.id AND l.status = ?) AS n FROM categories c ORDER BY c.sort", ("live",))
    tiles = "".join(tpl("cat_tile", {"slug": esc(r["slug"]), "icon": esc(r["icon"]), "name": esc(r["name"]), "count": r["n"]}) for r in cats)
    latest = db.rows("SELECT l.*, c.name, c.icon FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? ORDER BY l.created_at DESC, l.id DESC LIMIT 8", ("live",))
    body = tpl("home", {
        "hero_title": esc(db.setting("hero_title", "")),
        "hero_sub": esc(db.setting("hero_sub", "")),
        "stats": stats_block(),
        "cats": tiles,
        "cats_count": s["cats"],
        "banners_hero": banner_slot("hero"),
        "banner_inline": banner_slot("inline"),
        "cards": "".join(card(r, " sp" if r["sponsored"] else "") for r in latest),
    })
    return layout(db.setting("site_name", "ALONE IN THE DARK"), body, "cats")


def sort_chips(slug, sort):
    items = [("new", "الأحدث"), ("clicks", "الأكثر نقراً")]
    return "".join(tpl("filter_link", {"on": " on" if key == sort else "", "href": "/c/" + esc(slug) + "?sort=" + key, "label": label}) for key, label in items)


def category(slug, sort="new"):
    row = db.one("SELECT * FROM categories WHERE slug = ?", (slug,))
    if not row:
        return None
    order = "l.clicks DESC" if sort == "clicks" else "l.created_at DESC"
    rows = db.rows("SELECT l.*, c.name, c.icon FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? AND l.category_id = ? ORDER BY " + order, ("live", row["id"]))
    sub = "<p class=" + chr(34) + "muted" + chr(34) + ">" + esc(row["blurb"] or "") + "</p>"
    return listing("CATEGORY", row["name"], "".join(card(r, " sp" if r["sponsored"] else "") for r in rows), "cats", sort_chips(slug, sort), sub)


def search(q):
    like = "%" + q + "%"
    rows = db.rows("SELECT l.*, c.name, c.icon FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? AND (l.title LIKE ? OR l.description LIKE ? OR l.tags LIKE ?) ORDER BY l.clicks DESC LIMIT 60", ("live", like, like, like))
    heading = "بحث: " + q if q else "بحث"
    return listing("SEARCH", heading, "".join(card(r) for r in rows), "")


def latest():
    rows = db.rows("SELECT l.*, c.name, c.icon FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? ORDER BY l.created_at DESC, l.id DESC LIMIT 60", ("live",))
    return listing("LATEST", "أحدث الإضافات", "".join(card(r) for r in rows), "latest")


def detail(row):
    tags = "".join(tpl("tag_link", {"tag": esc(t.strip())}) for t in (row["tags"] or "").split(",") if t.strip())
    body = tpl("link", {
        "kicker": "LINK",
        "title": esc(row["title"]),
        "url": esc(row["url"]),
        "desc": esc(row["description"]),
        "id": row["id"],
        "cat_slug": esc(row["cat_slug"]),
        "cat_name": esc(row["name"]),
        "tags": tags,
        "clicks": row["clicks"],
        "added": esc((row["created_at"] or "")[:10]),
        "status": "موثّق" if row["verified"] else "غير موثّق",
    })
    return layout(row["title"], body)


def submit_form(message="", options=""):
    body = tpl("submit", {"msg": message, "options": options})
    return layout("أضف رابطاً", body, "submit")


def advertise():
    tiers = ""
    for name, price, points, hot in TIERS:
        tiers += tpl("tier", {"hot": hot, "name": esc(name), "price": price, "points": "".join(tpl("point", {"text": esc(p)}) for p in points)})
    body = tpl("advertise", {"site": esc(db.setting("site_name", "")), "tiers": tiers})
    return layout("أعلن معنا", body, "advertise")


def contact():
    body = tpl("contact", {"contact": esc(db.setting("contact", ""))})
    return layout("تواصل", body)


def admin_login(message=""):
    return layout("دخول الإدارة", tpl("admin_login", {"msg": message}))


def admin_dash(pending, links):
    s = db.stats()
    pend = ""
    for r in pending:
        pend += tpl("pending", {"id": r["id"], "cat": esc((r["icon"] or "") + " " + (r["name"] or "غير مصنف")), "title": esc(r["title"]), "url": esc(r["url"]), "desc": esc(r["description"])})
    rows = ""
    for r in links:
        badges = tpl("badge", {"cls": "ok", "text": "موثّق"}) if r["verified"] else ""
        if r["sponsored"]:
            badges += tpl("badge", {"cls": "sp", "text": "مميز"})
        rows += tpl("admin_link", {
            "id": r["id"],
            "cat": esc((r["icon"] or "") + " " + (r["name"] or "غير مصنف")),
            "badges": badges,
            "slug": esc(r["slug"]),
            "title": esc(r["title"]),
            "clicks": r["clicks"],
            "status": esc(r["status"]),
            "verify_label": "إلغاء التوثيق" if r["verified"] else "توثيق",
            "sponsor_label": "إلغاء التمييز" if r["sponsored"] else "تمييز",
        })
    body = tpl("admin_dash", {"stats": stats_block(), "pending": pend, "pending_count": len(pending), "links": rows, "links_count": len(links)})
    return layout("لوحة الإدارة", body)


def admin_banners(rows, message=""):
    items = ""
    for r in rows:
        items += tpl("admin_banner", {
            "id": r["id"],
            "slot": esc(r["slot"]),
            "state": "نشط" if r["active"] else "موقوف",
            "label": esc(r["label"]),
            "sub": esc(r["sub"]),
            "impressions": r["impressions"],
            "clicks": r["clicks"],
            "toggle_label": "إيقاف" if r["active"] else "تشغيل",
        })
    body = tpl("admin_banners", {"msg": message, "banners": items})
    return layout("البانرات", body)


def admin_settings(message=""):
    data = {k: esc(db.setting(k, "")) for k in ("site_name", "tagline", "hero_title", "hero_sub", "contact", "password")}
    data["msg"] = message
    return layout("الإعدادات", tpl("admin_settings", data))
