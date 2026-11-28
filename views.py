0|import html
0|import os
0|import pathlib
0|import sys
0|
0|import db
0|
0|ROOT = pathlib.Path(os.path.dirname(os.path.abspath(sys.argv[0])))
0|
0|LINK_COLS = "l.id, l.slug, l.title, l.url, l.description, l.tags, l.status, l.verified, l.sponsored, l.clicks, l.created_at, c.name, c.icon"
0|BANNER_COLS = "id, slot, label, sub, image_url, target_url, active, impressions, clicks"
0|CAT_COLS = "id, slug, name, icon, blurb, sort"
0|
0|NAV = [("cats", "/#cats", "Categories"), ("latest", "/latest", "Latest"), ("submit", "/submit", "Submit"), ("advertise", "/advertise", "Advertise")]
0|
0|TIERS = [
1|("Hero", "64", ["Top of the homepage", "1200px wide image", "Monthly click report"], " hot"),
1|("Inline", "38", ["Card between sections", "Clear ad badge", "Monthly click report"], ""),
1|("Featured listing", "19", ["Highlighted card in a category", "Featured badge", "Review priority"], ""),
0|]
0|
0|
0|def esc(value):
1|return html.escape("" if value is None else str(value), quote=True)
0|
0|
0|def tpl(name, data=None):
1|raw = (ROOT / "tpl" / (name + ".html")).read_text(encoding="utf-8")
1|for key, value in (data or {}).items():
2|raw = raw.replace("{{" + key + "}}", str(value))
1|return raw
0|
0|
0|def nav(active):
1|return "".join(tpl("nav_link", {"cls": "nav-link on" if key == active else "nav-link", "href": href, "label": label}) for key, href, label in NAV)
0|
0|
0|def stats_block():
1|s = db.stats()
1|return (tpl("stat", {"value": s["live"], "label": "live links"})
2|+ tpl("stat", {"value": s["cats"], "label": "categories"})
2|+ tpl("stat", {"value": s["fresh"], "label": "new today"}))
0|
0|
0|def layout(title, body, active=""):
1|s = db.stats()
1|return tpl("layout", {
2|"title": esc(title),
2|"body": body,
2|"nav": nav(active),
2|"ticker": tpl("ticker", {"live": s["live"], "cats": s["cats"], "fresh": s["fresh"]}),
2|"site": esc(db.setting("site_name", "ALONE IN THE DARK")),
2|"tagline": esc(db.setting("tagline", "")),
1|})
0|
0|
0|def msg(text, good=False):
1|return tpl("msg", {"cls": "good" if good else "bad", "text": esc(text)})
0|
0|
0|def card(row, flags=""):
1|badges = ""
1|if row["verified"]:
2|badges += tpl("badge", {"cls": "ok", "text": "Verified"})
1|if row["sponsored"]:
2|badges += tpl("badge", {"cls": "sp", "text": "Featured"})
1|tags = "".join(tpl("tag_link", {"tag": esc(t.strip())}) for t in (row["tags"] or "").split(",") if t.strip())
1|cat = esc((row["icon"] or "") + " " + (row["name"] or "Uncategorised"))
1|return tpl("card", {
2|"flags": flags,
2|"cat": cat,
2|"badges": badges,
2|"slug": esc(row["slug"]),
2|"title": esc(row["title"]),
2|"desc": esc(row["description"]),
2|"tags": tags,
2|"clicks": row["clicks"],
2|"id": row["id"],
1|})
0|
0|
0|def banner_slot(slot):
1|rows = db.rows("SELECT " + BANNER_COLS + " FROM banners WHERE slot = ? AND active = 1 ORDER BY id", (slot,))
1|if not rows:
2|return ""
1|db.run("UPDATE banners SET impressions = impressions + 1 WHERE slot = ? AND active = 1", (slot,))
1|items = "".join(tpl("banner", {"id": r["id"], "label": esc(r["label"]), "sub": esc(r["sub"])}) for r in rows)
1|return tpl("banner_slot", {"slot": slot, "items": items})
0|
0|
0|def listing(kicker, heading, cards, active, filters="", sub=""):
1|body = tpl("list", {
2|"kicker": esc(kicker),
2|"heading": esc(heading),
2|"sub": sub,
2|"filters": filters,
2|"cards": cards,
2|"empty": "" if cards else tpl("empty"),
1|})
1|return layout(heading, body, active)
0|
0|
0|def home():
1|s = db.stats()
1|cats = db.rows("SELECT " + CAT_COLS + ", (SELECT COUNT() FROM links l WHERE l.category_id = categories.id AND l.status = ?) AS n FROM categories ORDER BY sort", ("live",))
1|tiles = "".join(tpl("cat_tile", {"slug": esc(r["slug"]), "icon": esc(r["icon"]), "name": esc(r["name"]), "count": r["n"]}) for r in cats)
1|latest = db.rows("SELECT " + LINK_COLS + " FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? ORDER BY l.created_at DESC, l.id DESC LIMIT 8", ("live",))
1|body = tpl("home", {
2|"hero_title": esc(db.setting("hero_title", "")),
2|"hero_sub": esc(db.setting("hero_sub", "")),
2|"stats": stats_block(),
2|"cats": tiles,
2|"cats_count": s["cats"],
2|"banners_hero": banner_slot("hero"),
2|"banner_inline": banner_slot("inline"),
2|"cards": "".join(card(r, " sp" if r["sponsored"] else "") for r in latest),
1|})
1|return layout(db.setting("site_name", "ALONE IN THE DARK"), body, "cats")
0|
0|
0|def sort_chips(slug, sort):
1|items = [("new", "Newest"), ("clicks", "Most clicked")]
1|return "".join(tpl("filter_link", {"on": " on" if key == sort else "", "href": "/c/" + esc(slug) + "?sort=" + key, "label": label}) for key, label in items)
0|
0|
0|def category(slug, sort="new"):
1|row = db.one("SELECT " + CAT_COLS + " FROM categories WHERE slug = ?", (slug,))
1|if not row:
2|return None
1|order = "l.clicks DESC" if sort == "clicks" else "l.created_at DESC"
1|rows = db.rows("SELECT " + LINK_COLS + " FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? AND l.category_id = ? ORDER BY " + order, ("live", row["id"]))
1|sub = "<p class=" + chr(34) + "muted" + chr(34) + ">" + esc(row["blurb"] or "") + "</p>"
1|return listing("CATEGORY", row["name"], "".join(card(r, " sp" if r["sponsored"] else "") for r in rows), "cats", sort_chips(slug, sort), sub)
0|
0|
0|def search(q):
1|like = "%" + q + "%"
1|rows = db.rows("SELECT " + LINK_COLS + " FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? AND (l.title LIKE ? OR l.description LIKE ? OR l.tags LIKE ?) ORDER BY l.clicks DESC LIMIT 60", ("live", like, like, like))
1|heading = "Search: " + q if q else "Search"
1|return listing("SEARCH", heading, "".join(card(r) for r in rows), "")
0|
0|
0|def latest():
1|rows = db.rows("SELECT " + LINK_COLS + " FROM links l LEFT JOIN categories c ON c.id = l.category_id WHERE l.status = ? ORDER BY l.created_at DESC, l.id DESC LIMIT 60", ("live",))
1|return listing("LATEST", "Latest additions", "".join(card(r) for r in rows), "latest")
0|
0|
0|def detail(row):
1|tags = "".join(tpl("tag_link", {"tag": esc(t.strip())}) for t in (row["tags"] or "").split(",") if t.strip())
1|body = tpl("link", {
2|"kicker": "LINK",
2|"title": esc(row["title"]),
2|"url": esc(row["url"]),
2|"desc": esc(row["description"]),
2|"id": row["id"],
2|"cat_slug": esc(row["cat_slug"]),
2|"cat_name": esc(row["name"]),
2|"tags": tags,
2|"clicks": row["clicks"],
2|"added": esc((row["created_at"] or "")[:10]),
2|"status": "Verified" if row["verified"] else "Unverified",
1|})
1|return layout(row["title"], body)
0|
0|
0|def submit_form(message="", options=""):
1|body = tpl("submit", {"msg": message, "options": options})
1|return layout("Submit a link", body, "submit")
0|
0|
0|def advertise():
1|tiers = ""
1|for name, price, points, hot in TIERS:
2|tiers += tpl("tier", {"hot": hot, "name": esc(name), "price": price, "points": "".join(tpl("point", {"text": esc(p)}) for p in points)})
1|body = tpl("advertise", {"site": esc(db.setting("site_name", "")), "tiers": tiers})
1|return layout("Advertise", body, "advertise")
0|
0|
0|def contact():
1|body = tpl("contact", {"contact": esc(db.setting("contact", ""))})
1|return layout("Contact", body)
0|
0|
0|def admin_login(message=""):
1|return layout("Admin sign in", tpl("admin_login", {"msg": message}))
0|
0|
0|def admin_dash(pending, links):
1|s = db.stats()
1|pend = ""
1|for r in pending:
2|pend += tpl("pending", {"id": r["id"], "cat": esc((r["icon"] or "") + " " + (r["name"] or "Uncategorised")), "title": esc(r["title"]), "url": esc(r["url"]), "desc": esc(r["description"])})
1|rows = ""
1|for r in links:
2|badges = tpl("badge", {"cls": "ok", "text": "Verified"}) if r["verified"] else ""
2|if r["sponsored"]:
3|badges += tpl("badge", {"cls": "sp", "text": "Featured"})
2|rows += tpl("admin_link", {
3|"id": r["id"],
3|"cat": esc((r["icon"] or "") + " " + (r["name"] or "Uncategorised")),
3|"badges": badges,
3|"slug": esc(r["slug"]),
3|"title": esc(r["title"]),
3|"clicks": r["clicks"],
3|"status": esc(r["status"]),
3|"verify_label": "Unverify" if r["verified"] else "Verify",
3|"sponsor_label": "Unfeature" if r["sponsored"] else "Feature",
2|})
1|body = tpl("admin_dash", {"stats": stats_block(), "pending": pend, "pending_count": len(pending), "links": rows, "links_count": len(links)})
1|return layout("Admin panel", body)
0|
0|
0|def admin_banners(rows, message=""):
1|items = ""
1|for r in rows:
2|items += tpl("admin_banner", {
3|"id": r["id"],
3|"slot": esc(r["slot"]),
3|"state": "Active" if r["active"] else "Paused",
3|"label": esc(r["label"]),
3|"sub": esc(r["sub"]),
3|"impressions": r["impressions"],
3|"clicks": r["clicks"],
3|"toggle_label": "Pause" if r["active"] else "Resume",
2|})
1|body = tpl("admin_banners", {"msg": message, "banners": items})
1|return layout("Banners", body)
0|
0|
0|def admin_settings(message=""):
1|data = {k: esc(db.setting(k, "")) for k in ("site_name", "tagline", "hero_title", "hero_sub", "contact", "password")}
1|data["msg"] = message
1|return layout("Settings", tpl("admin_settings", data))
