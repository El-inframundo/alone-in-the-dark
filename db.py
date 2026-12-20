import hashlib
import hmac
import pathlib
import secrets
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parent
DB = ROOT / "data" / "alone.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 slug TEXT NOT NULL UNIQUE,
 name TEXT NOT NULL,
 icon TEXT,
 blurb TEXT,
 sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS links (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 slug TEXT NOT NULL UNIQUE,
 title TEXT NOT NULL,
 url TEXT NOT NULL,
 description TEXT,
 category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
 tags TEXT,
 status TEXT DEFAULT 'pending',
 verified INTEGER DEFAULT 0,
 sponsored INTEGER DEFAULT 0,
 clicks INTEGER DEFAULT 0,
 created_at TEXT DEFAULT NULL,
 email TEXT,
 check_status TEXT,
 check_code INTEGER,
 check_ms INTEGER,
 check_at TEXT,
 fail_count INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS banners (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 slot TEXT NOT NULL,
 label TEXT NOT NULL,
 sub TEXT,
 image_url TEXT,
 target_url TEXT,
 active INTEGER DEFAULT 1,
 impressions INTEGER DEFAULT 0,
 clicks INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (
 key TEXT PRIMARY KEY,
 value TEXT
);
CREATE TABLE IF NOT EXISTS ad_requests (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 tier TEXT,
 label TEXT,
 contact TEXT,
 url TEXT,
 message TEXT,
 status TEXT DEFAULT 'pending',
 created_at TEXT DEFAULT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 title TEXT NOT NULL,
 body TEXT,
 level TEXT DEFAULT 'info',
 url TEXT,
 active INTEGER DEFAULT 1,
 created_at TEXT DEFAULT NULL
);
CREATE INDEX IF NOT EXISTS idx_links_cat ON links(category_id, status);
CREATE INDEX IF NOT EXISTS idx_links_status ON links(status, created_at);
CREATE INDEX IF NOT EXISTS idx_banners_slot ON banners(slot, active);
CREATE INDEX IF NOT EXISTS idx_alerts_active ON alerts(active, created_at);
"""


def connect():
    conn = sqlite3.connect(DB, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def rows(sql, args=()):
    conn = connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def one(sql, args=()):
    conn = connect()
    try:
        return conn.execute(sql, args).fetchone()
    finally:
        conn.close()


def run(sql, args=()):
    conn = connect()
    try:
        cur = conn.execute(sql, args)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$%s$%s" % (salt.hex(), digest.hex())


def check_password(password, stored):
    try:
        _, n, r, p, salt, want = stored.split("$")
        digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(digest.hex(), want)
    except (ValueError, TypeError):
        return False


def setting(key, default=None):
    row = one("SELECT value FROM settings WHERE key = ?", (key,))
    return row["value"] if row and row["value"] is not None else default


def put_setting(key, value):
    run("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


CATEGORIES = [
    ("markets", "Markets", "M", "Marketplaces and auctions", 10),
    ("forums", "Forums", "F", "Discussion boards", 20),
    ("mail", "Mail", "E", "Encrypted and anonymous mail", 30),
    ("search", "Search", "S", "Indexes and search engines", 40),
    ("hosting", "Hosting", "H", "File and site hosting", 50),
    ("vpn", "Network", "N", "VPNs and proxies", 60),
    ("crypto", "Crypto", "C", "Wallets and coin tools", 70),
    ("finance", "Finance", "P", "Payments and transfers", 80),
    ("news", "News", "W", "Press and coverage", 90),
    ("blogs", "Blogs", "B", "Personal blogs", 100),
    ("libraries", "Libraries", "L", "Books and archives", 110),
    ("software", "Software", "D", "Downloads and distro", 120),
    ("security", "Security", "K", "Hardening and audits", 130),
    ("social", "Social", "G", "Networks and groups", 140),
    ("video", "Video", "V", "Streaming and video", 150),
    ("dev", "Dev", "X", "Developer tools", 160),
]

LINKS = [
    ("duckduckgo", "DuckDuckGo", "https://duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion", "Search engine that does not track queries", "search", "search,privacy", 1, 0, 3120, 210),
    ("brave-search", "Brave Search", "https://search.brave4u7jddbv7cyviptqjc7jusxh72uik7zt6adtckl5f4nwy2v72qd.onion", "Independent privacy-first search engine, official onion", "search", "search,privacy,tor", 1, 0, 0, 20),
    ("startpage", "Startpage", "https://startpagel6srwcjlue4zgq3zevrujfaow726kjytqbbjyrswwmjzcqd.onion", "Google results without tracking, official onion", "search", "search,privacy,tor", 1, 0, 0, 15),
    ("tor-project", "Tor Project", "https://2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion", "Official Tor Project page", "search", "tor,official", 1, 0, 2890, 400),
    ("bbc", "BBC News", "https://bbcnewsd73hkzno2ini43t4gblxvycyac5aw4gnv7t2rccijh7745uqd.onion", "Public service broadcaster mirror", "news", "news,world", 1, 0, 1740, 300),
    ("guardian", "The Guardian", "https://www.guardian2zotagl6tmjucg3lrhxdk4dw3lhbqnkvvkywawy3oqfoprid.onion", "Global news outlet, official onion service", "news", "news,world,tor", 1, 0, 0, 25),
    ("intercept", "The Intercept", "https://27m3p2uv7igmj6kvd4ql3cct5h3sdwrsajovkkndeufumzyfhlfev4qd.onion", "Adversarial investigative journalism, official onion", "news", "news,journalism,tor", 1, 0, 0, 8),
    ("protonmail", "Proton Mail", "https://protonmailrmez3lotccipshtkleegetolb73fuirgj7r4o4vfu7ozyd.onion", "End-to-end encrypted mail", "mail", "mail,encryption", 1, 1, 2210, 380),
    ("facebook", "Facebook", "https://facebookwkhpilnemxj7asaniu7vnjjbiltxjqhye3mhbshg7kx5tfyd.onion", "Reach Facebook over Tor", "social", "social,alternative", 1, 0, 980, 260),
    ("keybase", "Keybase", "https://keybase5wmilwokqirssclfnsqrjdsi7jdir5wy7y7iu3tanwmtp6oid.onion", "Identity, keys and signing", "security", "keys,identity", 1, 0, 640, 250),
    ("riseup", "Riseup Mail", "https://vww6ybal4bd7szmgncyruucpgfkqahzddi37ktceo3ah7ngmcopnpyyd.onion", "Mail for activists and groups", "mail", "mail,activism,tor", 1, 0, 870, 340),
    ("mailpile", "Mailpile", "https://mailpile.is", "Local mail client", "mail", "mail,client", 0, 0, 210, 190),
    ("ahmia", "Ahmia", "https://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion", "Search engine for onion services, built with Tor Project support", "search", "search,index,tor", 1, 0, 1980, 420),
    ("torch", "Torch", "https://torchsearch.com", "Long-running wide-coverage index", "search", "search", 0, 0, 1330, 410),
    ("hidden-wiki", "Hidden Wiki", "https://thehiddenwiki.org", "Community link directory", "search", "directory", 0, 0, 1560, 360),
    ("torrentfreak", "TorrentFreak", "https://torrentfreak.com", "Copyright and privacy news", "news", "news,privacy", 1, 0, 520, 220),
    ("propublica", "ProPublica", "https://p53lf57qovyuvwsc6xnrppyply3vtqm7l6pcobkmyqsiofyeznfu5uqd.onion", "Investigative nonprofit newsroom, first major outlet on Tor", "news", "news,journalism,tor", 1, 0, 430, 240),
    ("bellingcat", "Bellingcat", "https://bellcatmbguthn3age23lrbseln2lryzv3mt7whis7ktjw4qrestbzad.onion", "Open-source investigations, official onion", "news", "news,investigations,tor", 1, 0, 0, 9),
    ("dw", "Deutsche Welle", "https://dwnewsgngmhlplxy6o2twtfgjnrnjxbegbwqx6wnotdhkzt562tszfid.onion", "International broadcaster, official onion mirror", "news", "news,world,tor", 1, 0, 0, 11),
    ("securedrop", "SecureDrop", "https://sdolvtfhatvsysc6l34d65ymdwxcujausv7k5jk4cy5ttzhjoi6fzvyd.onion", "Anonymous whistleblower tip system used by major newsrooms", "security", "whistleblowing,journalism,tor", 1, 0, 380, 260),
    ("cia", "CIA", "https://ciadotgov4sjwlzihbbgxnqg3xiyrg7so2r2o3lt5wz5ypk4sxyjstad.onion", "Official CIA portal, anonymous access and tips", "security", "government,tips,tor", 1, 0, 0, 10),
    ("onionshare", "OnionShare", "https://onionshare.org", "Share files over an onion service", "hosting", "sharing,files", 1, 0, 910, 300),
    ("mega", "MEGA", "https://mega.nz", "Encrypted cloud storage", "hosting", "storage,encryption", 0, 0, 1040, 320),
    ("filebin", "Filebin", "https://filebin.net", "Fast uploads without an account", "hosting", "upload,files", 0, 0, 460, 150),
    ("landchad", "LandChad", "https://landchad.net", "Self-hosting guide", "hosting", "hosting,guide", 1, 0, 350, 180),
    ("tor-browser", "Tor Browser", "https://torproject.org/download", "The official browser", "software", "browser,official", 1, 0, 2450, 390),
    ("tails", "Tails", "https://tails.net", "Live privacy operating system", "software", "os,privacy", 1, 0, 1290, 370),
    ("whonix", "Whonix", "https://dds6qkxpwdeubwucdiaord2xgbbeyds25rbsgr73tbfpqpt4a6vjwsyd.onion", "Network and machine isolation, official onion site", "software", "os,isolation,tor", 1, 0, 780, 350),
    ("debian", "Debian", "https://5ekxbftvqg26oir5wle3p27ax3wksbxcecnm6oemju7bjra2pn26s3qd.onion", "Universal operating system, official onion", "software", "os,distro,tor", 1, 0, 0, 14),
    ("qtox", "qTox", "https://qtox.github.io", "Decentralised chat client", "software", "chat,decentralised", 0, 0, 410, 210),
    ("signal", "Signal", "https://signal.org", "Encrypted messaging", "software", "messaging,encryption", 1, 0, 1870, 330),
    ("bitwarden", "Bitwarden", "https://bitwarden.com", "Password manager", "security", "passwords", 1, 0, 990, 280),
    ("haveibeenpwned", "Have I Been Pwned", "https://haveibeenpwned.com", "Check account breaches", "security", "breaches,check", 1, 0, 1330, 290),
    ("virustotal", "VirusTotal", "https://virustotal.com", "Scan files and links", "security", "scan,files", 1, 0, 1610, 310),
    ("eff", "EFF", "https://iykpqm7jiradoeezzkhj7c4b33g4hbgfwelht2evxxeicbpjy44c7ead.onion", "Digital rights advocacy, official onion site", "security", "rights,privacy,tor", 1, 0, 620, 300),
    ("privacy-guides", "Privacy Guides", "https://xoe4vn5uwdztif6goazfbmogh6wh5jc4up35bqdflu6bkdc5cas5vjqd.onion", "Independent guide to privacy tools and digital security", "security", "privacy,security,guides", 1, 0, 0, 50),
    ("mullvad", "Mullvad VPN", "https://o54hon2e2vj6c7m3aqqu6uyece65by3vgoxxhlqlsvkmacw6a7m7kiad.onion", "No-logging VPN, official onion site", "vpn", "vpn,privacy,tor", 1, 0, 0, 12),
    ("monero", "Monero", "https://getmonero.org", "Privacy coin", "crypto", "coin,privacy", 1, 0, 1480, 340),
    ("cakewallet", "Cake Wallet", "https://cakewallet.com", "Multi-coin wallet", "crypto", "wallet", 1, 0, 540, 160),
    ("coingecko", "CoinGecko", "https://coingecko.com", "Prices and market data", "finance", "prices,data", 0, 0, 720, 170),
    ("wise", "Wise", "https://wise.com", "Transfers at near-real rates", "finance", "transfer,money", 0, 0, 480, 190),
    ("archive-org", "Internet Archive", "https://archivep75mbjunhxc6x4j5mwjmomyxb573v42baldlqu56ruil2oiad.onion", "Web and book archive, official onion site", "libraries", "archive,books,tor", 1, 0, 1690, 360),
    ("annas", "Anna Archive", "https://annas-archive.org", "Huge book index", "libraries", "books,index", 1, 0, 1380, 140),
    ("libgen", "Library Genesis", "https://libgen.is", "Library of books and papers", "libraries", "books", 0, 0, 1240, 350),
    ("wikimedia", "Wikimedia", "https://wikimedia.org", "Free knowledge foundation", "libraries", "knowledge,wiki", 1, 0, 380, 260),
    ("writefreely", "WriteFreely", "https://writefreely.org", "Minimal blogging platform", "blogs", "blogging", 0, 0, 240, 200),
    ("bearblog", "Bear Blog", "https://bearblog.dev", "Lightweight blogs", "blogs", "blogging,minimal", 0, 0, 300, 150),
    ("mastodon", "Mastodon", "https://joinmastodon.org", "Federated social network", "social", "social,federated", 1, 0, 760, 240),
    ("matrix", "Matrix", "https://matrix.org", "Federated chat protocol", "social", "chat,federated", 1, 0, 880, 250),
    ("peertube", "PeerTube", "https://joinpeertube.org", "Decentralised video", "video", "video,decentralised", 0, 0, 520, 200),
    ("odysee", "Odysee", "https://odysee.com", "Alternative video platform", "video", "video", 0, 0, 690, 180),
    ("github", "GitHub", "https://github.com", "Code hosting", "dev", "code,dev", 1, 0, 2010, 380),
    ("gitlab", "GitLab", "https://gitlab.com", "Alternative code hosting", "dev", "code", 0, 0, 480, 220),
    ("snyk", "Snyk", "https://snyk.io", "Dependency vulnerability scans", "dev", "vulns,scan", 0, 0, 260, 130),
]

# the original demo banners (DARK VIDEO / ADMAX / VERIFIED.LINKS pointing at
# example.com) were never real placements; init() also cleans them up from
# databases that were seeded before they were removed
BANNERS = []

SETTINGS = [
    ("site_name", "ALONE IN THE DARK"),
    ("tagline", "A curated dark web directory"),
    ("hero_title", "Find onion services worth trusting."),
    ("hero_sub", "A hand-checked directory of onion links, built for privacy and speed. No accounts, no trackers, no bloat."),
    ("ad_price_hero", "64"),
    ("ad_price_inline", "38"),
    ("ad_price_featured", "19"),
    ("contact", "ads@alone.onion"),
]


def init():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(links)")}
        if "email" not in cols:
            conn.execute("ALTER TABLE links ADD COLUMN email TEXT")
        if "network" not in cols:
            conn.execute("ALTER TABLE links ADD COLUMN network TEXT DEFAULT ''")
        if "verified_at" not in cols:
            conn.execute("ALTER TABLE links ADD COLUMN verified_at TEXT")
        for col, decl in (("check_status", "TEXT"), ("check_code", "INTEGER"),
                          ("check_ms", "INTEGER"), ("check_at", "TEXT"),
                          ("fail_count", "INTEGER DEFAULT 0")):
            if col not in cols:
                conn.execute("ALTER TABLE links ADD COLUMN %s %s" % (col, decl))
        # legacy plaintext passwords are removed; the admin password is set
        # through /admin/setup with the token printed in the server console
        conn.execute("DELETE FROM settings WHERE key = 'password'")
        # demo banners pointed at example.com and were never real placements
        conn.execute("DELETE FROM banners WHERE target_url LIKE '%example.com%'")
        conn.commit()
    finally:
        conn.close()
    fill_network()


def fill_network():
    # the network kind is derived from the URL itself, never from what the
    # submitter picked, so a clearnet link cannot pose as an onion service
    import urllib.parse
    for row in rows("SELECT id, url FROM links WHERE network IS NULL OR network = ''"):
        host = (urllib.parse.urlsplit(row["url"]).netloc or "").lower()
        net = "onion" if host.endswith(".onion") else "clearnet"
        run("UPDATE links SET network = ? WHERE id = ?", (net, row["id"]))


def seed():
    init()
    if one("SELECT COUNT() AS n FROM categories")["n"]:
        return False
    conn = connect()
    try:
        conn.executemany("INSERT INTO categories (slug, name, icon, blurb, sort) VALUES (?, ?, ?, ?, ?)", CATEGORIES)
        ids = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM categories")}
        conn.executemany("INSERT INTO links (slug, title, url, description, category_id, tags, verified, sponsored, clicks, created_at, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now', ?), ?)", [(s, t, u, d, ids[c], g, v, sp, cl, "-%d days" % ago, "live") for s, t, u, d, c, g, v, sp, cl, ago in LINKS])
        conn.executemany("INSERT INTO banners (slot, label, sub, image_url, target_url, active, impressions, clicks) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", BANNERS)
        conn.executemany("INSERT INTO settings (key, value) VALUES (?, ?)", SETTINGS)
        conn.commit()
    finally:
        conn.close()
    fill_network()
    return True


def stats():
    live = one("SELECT COUNT() AS n FROM links WHERE status = ?", ("live",))["n"]
    cats = one("SELECT COUNT() AS n FROM categories")["n"]
    fresh = one("SELECT COUNT() AS n FROM links WHERE status = ? AND created_at > datetime('now', '-1 day')", ("live",))["n"]
    return {"live": live, "cats": cats, "fresh": fresh}


if __name__ == "__main__":
    created = seed()
    print("seeded" if created else "already seeded")
    print(stats())
