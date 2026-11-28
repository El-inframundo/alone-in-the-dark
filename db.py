0|import os
0|import pathlib
0|import sqlite3
0|import sys
0|
0|ROOT = pathlib.Path(os.path.dirname(os.path.abspath(sys.argv[0])))
0|DB = ROOT / "data" / "alone.db"
0|
0|SCHEMA = """
0|CREATE TABLE IF NOT EXISTS categories (
0| id INTEGER PRIMARY KEY AUTOINCREMENT,
0| slug TEXT NOT NULL UNIQUE,
0| name TEXT NOT NULL,
0| icon TEXT,
0| blurb TEXT,
0| sort INTEGER DEFAULT 0
0|);
0|CREATE TABLE IF NOT EXISTS links (
0| id INTEGER PRIMARY KEY AUTOINCREMENT,
0| slug TEXT NOT NULL UNIQUE,
0| title TEXT NOT NULL,
0| url TEXT NOT NULL,
0| description TEXT,
0| category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
0| tags TEXT,
0| status TEXT DEFAULT NULL,
0| verified INTEGER DEFAULT 0,
0| sponsored INTEGER DEFAULT 0,
0| clicks INTEGER DEFAULT 0,
0| created_at TEXT DEFAULT NULL
0|);
0|CREATE TABLE IF NOT EXISTS banners (
0| id INTEGER PRIMARY KEY AUTOINCREMENT,
0| slot TEXT NOT NULL,
0| label TEXT NOT NULL,
0| sub TEXT,
0| image_url TEXT,
0| target_url TEXT,
0| active INTEGER DEFAULT 1,
0| impressions INTEGER DEFAULT 0,
0| clicks INTEGER DEFAULT 0
0|);
0|CREATE TABLE IF NOT EXISTS settings (
0| key TEXT PRIMARY KEY,
0| value TEXT
0|);
0|CREATE INDEX IF NOT EXISTS idx_links_cat ON links(category_id, status);
0|CREATE INDEX IF NOT EXISTS idx_links_status ON links(status, created_at);
0|CREATE INDEX IF NOT EXISTS idx_banners_slot ON banners(slot, active);
0|"""
0|
0|
0|def connect():
1|conn = sqlite3.connect(DB)
1|conn.row_factory = sqlite3.Row
1|conn.execute("PRAGMA foreign_keys = ON")
1|return conn
0|
0|
0|def rows(sql, args=()):
1|with connect() as conn:
2|return conn.execute(sql, args).fetchall()
0|
0|
0|def one(sql, args=()):
1|with connect() as conn:
2|return conn.execute(sql, args).fetchone()
0|
0|
0|def run(sql, args=()):
1|with connect() as conn:
2|cur = conn.execute(sql, args)
2|conn.commit()
2|return cur.lastrowid
0|
0|
0|def setting(key, default=None):
1|row = one("SELECT value FROM settings WHERE key = ?", (key,))
1|return row["value"] if row and row["value"] is not None else default
0|
0|
0|def put_setting(key, value):
1|run("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
0|
0|
0|CATEGORIES = [
1|("markets", "Markets", "M", "Marketplaces and auctions", 10),
1|("forums", "Forums", "F", "Discussion boards", 20),
1|("mail", "Mail", "E", "Encrypted and anonymous mail", 30),
1|("search", "Search", "S", "Indexes and search engines", 40),
1|("hosting", "Hosting", "H", "File and site hosting", 50),
1|("vpn", "Network", "N", "VPNs and proxies", 60),
1|("crypto", "Crypto", "C", "Wallets and coin tools", 70),
1|("finance", "Finance", "P", "Payments and transfers", 80),
1|("news", "News", "W", "Press and coverage", 90),
1|("blogs", "Blogs", "B", "Personal blogs", 100),
1|("libraries", "Libraries", "L", "Books and archives", 110),
1|("software", "Software", "D", "Downloads and distro", 120),
1|("security", "Security", "K", "Hardening and audits", 130),
1|("social", "Social", "G", "Networks and groups", 140),
1|("video", "Video", "V", "Streaming and video", 150),
1|("dev", "Dev", "X", "Developer tools", 160),
0|]
0|
0|LINKS = [
1|("duckduckgo", "DuckDuckGo", "https://duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion", "Search engine that does not track queries", "search", "search,privacy", 1, 0, 3120, 210),
1|("tor-project", "Tor Project", "https://2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion", "Official Tor Project page", "search", "tor,official", 1, 0, 2890, 400),
1|("bbc", "BBC News", "https://bbcnewsd73hkzno2ini43t4gblxvycyac5aw4gnv7t2rccijh7745uqd.onion", "Public service broadcaster mirror", "news", "news,world", 1, 0, 1740, 300),
1|("protonmail", "Proton Mail", "https://protonmailrmez3lotccipshtkleegetolb73fuirgj7r4o4vfu7ozyd.onion", "End-to-end encrypted mail", "mail", "mail,encryption", 1, 1, 2210, 380),
1|("facebook", "Facebook", "https://facebookwkhpilnemxj7asaniu7vnjjbiltxjqhye3mhbshg7kx5tfyd.onion", "Reach Facebook over Tor", "social", "social,alternative", 1, 0, 980, 260),
1|("keybase", "Keybase", "https://keybase5wmilwokqirssclfnsqrjdsi7jdir5wy7y7iu3tanwmtp6oid.onion", "Identity, keys and signing", "security", "keys,identity", 1, 0, 640, 250),
1|("riseup", "Riseup Mail", "https://riseup.net", "Mail for activists and groups", "mail", "mail,activism", 1, 0, 870, 340),
1|("mailpile", "Mailpile", "https://mailpile.is", "Local mail client", "mail", "mail,client", 0, 0, 210, 190),
1|("ahmia", "Ahmia", "https://ahmia.fi", "Well-known onion index", "search", "index,search", 1, 0, 1980, 420),
1|("torch", "Torch", "https://torchsearch.com", "Long-running wide-coverage index", "search", "search", 0, 0, 1330, 410),
1|("hidden-wiki", "Hidden Wiki", "https://thehiddenwiki.org", "Community link directory", "search", "directory", 0, 0, 1560, 360),
1|("dream", "Dream Market Mirror", "https://dreammarket.com", "Old market mirror", "markets", "market,mirror", 0, 1, 1420, 330),
1|("archetyp", "Archetyp", "https://archetyp.com", "Modern market, clean UI", "markets", "market", 1, 0, 760, 120),
1|("nexus", "Nexus Market", "https://nexus.com", "Multi-vendor marketplace", "markets", "market", 0, 0, 690, 140),
1|("dread", "Dread", "https://dread.com", "Market news forum", "forums", "forum,markets", 1, 0, 1120, 200),
1|("torrentfreak", "TorrentFreak", "https://torrentfreak.com", "Copyright and privacy news", "news", "news,privacy", 1, 0, 520, 220),
1|("propublica", "ProPublica", "https://propublica.org", "Investigative journalism", "news", "journalism", 1, 0, 430, 240),
1|("securedrop", "SecureDrop", "https://securedrop.org", "Secure leak drop for journalists", "security", "leaks,journalism", 1, 0, 380, 260),
1|("onionshare", "OnionShare", "https://onionshare.org", "Share files over an onion service", "hosting", "sharing,files", 1, 0, 910, 300),
1|("mega", "MEGA", "https://mega.nz", "Encrypted cloud storage", "hosting", "storage,encryption", 0, 0, 1040, 320),
1|("filebin", "Filebin", "https://filebin.net", "Fast uploads without an account", "hosting", "upload,files", 0, 0, 460, 150),
1|("landchad", "LandChad", "https://landchad.net", "Self-hosting guide", "hosting", "hosting,guide", 1, 0, 350, 180),
1|("tor-browser", "Tor Browser", "https://torproject.org/download", "The official browser", "software", "browser,official", 1, 0, 2450, 390),
1|("tails", "Tails", "https://tails.net", "Live privacy operating system", "software", "os,privacy", 1, 0, 1290, 370),
1|("whonix", "Whonix", "https://whonix.org", "Network and machine isolation", "software", "os,isolation", 1, 0, 780, 350),
1|("qtox", "qTox", "https://qtox.github.io", "Decentralised chat client", "software", "chat,decentralised", 0, 0, 410, 210),
1|("signal", "Signal", "https://signal.org", "Encrypted messaging", "software", "messaging,encryption", 1, 0, 1870, 330),
1|("bitwarden", "Bitwarden", "https://bitwarden.com", "Password manager", "security", "passwords", 1, 0, 990, 280),
1|("haveibeenpwned", "Have I Been Pwned", "https://haveibeenpwned.com", "Check account breaches", "security", "breaches,check", 1, 0, 1330, 290),
1|("virustotal", "VirusTotal", "https://virustotal.com", "Scan files and links", "security", "scan,files", 1, 0, 1610, 310),
1|("eff", "EFF", "https://eff.org", "Digital rights advocacy", "security", "rights,privacy", 1, 0, 620, 300),
1|("monero", "Monero", "https://getmonero.org", "Privacy coin", "crypto", "coin,privacy", 1, 0, 1480, 340),
1|("cakewallet", "Cake Wallet", "https://cakewallet.com", "Multi-coin wallet", "crypto", "wallet", 1, 0, 540, 160),
1|("coingecko", "CoinGecko", "https://coingecko.com", "Prices and market data", "finance", "prices,data", 0, 0, 720, 170),
1|("wise", "Wise", "https://wise.com", "Transfers at near-real rates", "finance", "transfer,money", 0, 0, 480, 190),
1|("archive-org", "Internet Archive", "https://archive.org", "Web and book archive", "libraries", "archive,books", 1, 0, 1690, 360),
1|("annas", "Anna Archive", "https://annas-archive.org", "Huge book index", "libraries", "books,index", 1, 0, 1380, 140),
1|("libgen", "Library Genesis", "https://libgen.is", "Library of books and papers", "libraries", "books", 0, 0, 1240, 350),
1|("wikimedia", "Wikimedia", "https://wikimedia.org", "Free knowledge foundation", "libraries", "knowledge,wiki", 1, 0, 380, 260),
1|("writefreely", "WriteFreely", "https://writefreely.org", "Minimal blogging platform", "blogs", "blogging", 0, 0, 240, 200),
1|("bearblog", "Bear Blog", "https://bearblog.dev", "Lightweight blogs", "blogs", "blogging,minimal", 0, 0, 300, 150),
1|("mastodon", "Mastodon", "https://joinmastodon.org", "Federated social network", "social", "social,federated", 1, 0, 760, 240),
1|("matrix", "Matrix", "https://matrix.org", "Federated chat protocol", "social", "chat,federated", 1, 0, 880, 250),
1|("peertube", "PeerTube", "https://joinpeertube.org", "Decentralised video", "video", "video,decentralised", 0, 0, 520, 200),
1|("odysee", "Odysee", "https://odysee.com", "Alternative video platform", "video", "video", 0, 0, 690, 180),
1|("github", "GitHub", "https://github.com", "Code hosting", "dev", "code,dev", 1, 0, 2010, 380),
1|("gitlab", "GitLab", "https://gitlab.com", "Alternative code hosting", "dev", "code", 0, 0, 480, 220),
1|("snyk", "Snyk", "https://snyk.io", "Dependency vulnerability scans", "dev", "vulns,scan", 0, 0, 260, 130),
0|]
0|
0|BANNERS = [
1|("hero", "DARK VIDEO", "Night streaming, no ads", None, "https://example.com", 1, 0, 0),
1|("hero", "ADMAX", "Ad network for dark sites", None, "https://example.com", 1, 0, 0),
1|("inline", "VERIFIED.LINKS", "Links verified daily", None, "https://example.com", 1, 0, 0),
0|]
0|
0|SETTINGS = [
1|("site_name", "ALONE IN THE DARK"),
1|("tagline", "A curated dark web directory"),
1|("hero_title", "Find onion services worth trusting."),
1|("hero_sub", "A hand-checked directory of onion links, built for privacy and speed. No accounts, no trackers, no bloat."),
1|("password", "alone"),
1|("ad_from", "from 64 USD / month"),
1|("contact", "ads@alone.onion"),
0|]
0|
0|
0|def init():
1|DB.parent.mkdir(parents=True, exist_ok=True)
1|with connect() as conn:
2|conn.executescript(SCHEMA)
0|
0|
0|def seed():
1|init()
1|if one("SELECT COUNT() AS n FROM categories")["n"]:
2|return False
1|with connect() as conn:
2|conn.executemany("INSERT INTO categories (slug, name, icon, blurb, sort) VALUES (?, ?, ?, ?, ?)", CATEGORIES)
2|ids = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM categories")}
2|conn.executemany("INSERT INTO links (slug, title, url, description, category_id, tags, verified, sponsored, clicks, created_at, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime("now", ?), ?)", [(s, t, u, d, ids[c], g, v, sp, cl, "-%d days" % ago, "live") for s, t, u, d, c, g, v, sp, cl, ago in LINKS])
2|conn.executemany("INSERT INTO banners (slot, label, sub, image_url, target_url, active, impressions, clicks) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", BANNERS)
2|conn.executemany("INSERT INTO settings (key, value) VALUES (?, ?)", SETTINGS)
2|conn.commit()
1|return True
0|
0|
0|def stats():
1|live = one("SELECT COUNT() AS n FROM links WHERE status = ?", ("live",))["n"]
1|cats = one("SELECT COUNT() AS n FROM categories")["n"]
1|fresh = one("SELECT COUNT() AS n FROM links WHERE status = ? AND created_at > datetime("now", "-1 day")", ("live",))["n"]
1|return {"live": live, "cats": cats, "fresh": fresh}
0|
0|
0|if sys.argv[0].endswith("db.py"):
1|created = seed()
1|print("seeded" if created else "already seeded")
1|print(stats())
