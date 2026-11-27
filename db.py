import pathlib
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
  status TEXT DEFAULT NULL,
  verified INTEGER DEFAULT 0,
  sponsored INTEGER DEFAULT 0,
  clicks INTEGER DEFAULT 0,
  created_at TEXT DEFAULT NULL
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
CREATE INDEX IF NOT EXISTS idx_links_cat ON links(category_id, status);
CREATE INDEX IF NOT EXISTS idx_links_status ON links(status, created_at);
CREATE INDEX IF NOT EXISTS idx_banners_slot ON banners(slot, active);
"""


def connect():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def rows(sql, args=()):
    with connect() as conn:
        return conn.execute(sql, args).fetchall()


def one(sql, args=()):
    with connect() as conn:
        return conn.execute(sql, args).fetchone()


def run(sql, args=()):
    with connect() as conn:
        cur = conn.execute(sql, args)
        conn.commit()
        return cur.lastrowid


def setting(key, default=None):
    row = one("SELECT value FROM settings WHERE key = ?", (key,))
    return row["value"] if row and row["value"] is not None else default


def put_setting(key, value):
    run("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


CATEGORIES = [
    ("markets", "الأسواق", "⚖️", "منصات بيع وشراء ومزادات", 10),
    ("forums", "المنتديات", "💬", "مجتمعات نقاش وحوار", 20),
    ("mail", "البريد", "✉️", "بريد مشفّر ومجهول", 30),
    ("search", "محركات البحث", "🔍", "فهرسة وبحث", 40),
    ("hosting", "الاستضافة", "🗄️", "استضافة ملفات ومواقع", 50),
    ("vpn", "الشبكات والبروكسي", "🛡️", "أنفاق وبروكسي", 60),
    ("crypto", "العملات", "🪙", "محافظ وأدوات عملات", 70),
    ("finance", "المال", "💳", "دفع وتحويل", 80),
    ("news", "الأخبار", "📰", "صحافة وتغطيات", 90),
    ("blogs", "المدونات", "📝", "مدونات شخصية", 100),
    ("libraries", "المكتبات", "📚", "كتب وأرشيفات", 110),
    ("software", "البرامج", "💾", "تحميل وتوزيع", 120),
    ("security", "الأمن", "🔐", "أدوات حماية وتدقيق", 130),
    ("social", "التواصل", "👥", "شبكات ومجموعات", 140),
    ("video", "الفيديو", "🎬", "بث ومشاهدة", 150),
    ("dev", "التطوير", "⌨️", "أدوات مبرمجين", 160),
]

LINKS = [
    ("duckduckgo", "DuckDuckGo", "https://duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion", "محرك بحث لا يتتبّع الاستعلامات", "search", "بحث,خصوصية", 1, 0, 3120, 210),
    ("tor-project", "Tor Project", "https://2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion", "الصفحة الرسمية لمشروع تور", "search", "تور,رسمي", 1, 0, 2890, 400),
    ("bbc", "BBC News", "https://bbcnewsd73hkzno2ini43t4gblxvycyac5aw4gnv7t2rccijh7745uqd.onion", "نسخة الخدمة العامة البريطانية", "news", "أخبار,عالمي", 1, 0, 1740, 300),
    ("protonmail", "Proton Mail", "https://protonmailrmez3lotccipshtkleegetolb73fuirgj7r4o4vfu7ozyd.onion", "بريد مشفّر من طرف إلى طرف", "mail", "بريد,تشفير", 1, 1, 2210, 380),
    ("facebook", "Facebook", "https://facebookwkhpilnemxj7asaniu7vnjjbiltxjqhye3mhbshg7kx5tfyd.onion", "الوصول إلى فيسبوك عبر تور", "social", "تواصل,بديل", 1, 0, 980, 260),
    ("keybase", "Keybase", "https://keybase5wmilwokqirssclfnsqrjdsi7jdir5wy7y7iu3tanwmtp6oid.onion", "هوية ومفاتيح وتوقيع", "security", "مفاتيح,هوية", 1, 0, 640, 250),
    ("riseup", "Riseup Mail", "https://riseup.net", "بريد ناشطين ومجموعات", "mail", "بريد,نشطاء", 1, 0, 870, 340),
    ("mailpile", "Mailpile", "https://mailpile.is", "عميل بريد محلي", "mail", "بريد,عميل", 0, 0, 210, 190),
    ("ahmia", "Ahmia", "https://ahmia.fi", "فهرس onion معروف", "search", "فهرس,بحث", 1, 0, 1980, 420),
    ("torch", "Torch", "https://torchsearch.com", "محرك فهرسة قديم واسع التغطية", "search", "بحث", 0, 0, 1330, 410),
    ("hidden-wiki", "Hidden Wiki", "https://thehiddenwiki.org", "دليل روابط مجتمعي", "search", "دليل", 0, 0, 1560, 360),
    ("dream", "Dream Market Mirror", "https://dreammarket.com", "مرآة سوق قديم", "markets", "سوق,مرآة", 0, 1, 1420, 330),
    ("archetyp", "Archetyp", "https://archetyp.com", "سوق حديث بواجهة نظيفة", "markets", "سوق", 1, 0, 760, 120),
    ("nexus", "Nexus Market", "https://nexus.com", "سوق متعدد البائعين", "markets", "سوق", 0, 0, 690, 140),
    ("dread", "Dread", "https://dread.com", "منتدى أخبار الأسواق", "forums", "منتدى,أسواق", 1, 0, 1120, 200),
    ("torrentfreak", "TorrentFreak", "https://torrentfreak.com", "أخبار حقوق النشر والخصوصية", "news", "أخبار,خصوصية", 1, 0, 520, 220),
    ("propublica", "ProPublica", "https://propublica.org", "صحافة استقصائية", "news", "صحافة", 1, 0, 430, 240),
    ("securedrop", "SecureDrop", "https://securedrop.org", "تسريب آمن للصحفيين", "security", "تسريب,صحافة", 1, 0, 380, 260),
    ("onionshare", "OnionShare", "https://onionshare.org", "مشاركة ملفات عبر خدمة onion", "hosting", "مشاركة,ملفات", 1, 0, 910, 300),
    ("mega", "MEGA", "https://mega.nz", "تخزين سحابي مشفّر", "hosting", "تخزين,تشفير", 0, 0, 1040, 320),
    ("filebin", "Filebin", "https://filebin.net", "رفع سريع بلا حساب", "hosting", "رفع,ملفات", 0, 0, 460, 150),
    ("landchad", "LandChad", "https://landchad.net", "دليل استضافة ذاتية", "hosting", "استضافة,دليل", 1, 0, 350, 180),
    ("tor-browser", "Tor Browser", "https://torproject.org/download", "المتصفح الرسمي", "software", "متصفح,رسمي", 1, 0, 2450, 390),
    ("tails", "Tails", "https://tails.net", "نظام حي للخصوصية", "software", "نظام,خصوصية", 1, 0, 1290, 370),
    ("whonix", "Whonix", "https://whonix.org", "عزل الشبكة والجهاز", "software", "نظام,عزل", 1, 0, 780, 350),
    ("qtox", "qTox", "https://qtox.github.io", "عميل محادثة لامركزي", "software", "محادثة,لامركزي", 0, 0, 410, 210),
    ("signal", "Signal", "https://signal.org", "تراسل مشفّر", "software", "تراسل,تشفير", 1, 0, 1870, 330),
    ("bitwarden", "Bitwarden", "https://bitwarden.com", "مدير كلمات مرور", "security", "كلمات مرور", 1, 0, 990, 280),
    ("haveibeenpwned", "Have I Been Pwned", "https://haveibeenpwned.com", "فحص تسريبات الحساب", "security", "تسريبات,فحص", 1, 0, 1330, 290),
    ("virustotal", "VirusTotal", "https://virustotal.com", "فحص ملفات وروابط", "security", "فحص,ملفات", 1, 0, 1610, 310),
    ("eff", "EFF", "https://eff.org", "مناصرة الحريات الرقمية", "security", "حقوق,خصوصية", 1, 0, 620, 300),
    ("monero", "Monero", "https://getmonero.org", "عملة خصوصية", "crypto", "عملة,خصوصية", 1, 0, 1480, 340),
    ("cakewallet", "Cake Wallet", "https://cakewallet.com", "محفظة متعددة العملات", "crypto", "محفظة", 1, 0, 540, 160),
    ("coingecko", "CoinGecko", "https://coingecko.com", "أسعار وبيانات السوق", "finance", "أسعار,بيانات", 0, 0, 720, 170),
    ("wise", "Wise", "https://wise.com", "تحويلات بأسعار قريبة من الحقيقة", "finance", "تحويل,مال", 0, 0, 480, 190),
    ("archive-org", "Internet Archive", "https://archive.org", "أرشيف الويب والكتب", "libraries", "أرشيف,كتب", 1, 0, 1690, 360),
    ("annas", "Anna Archive", "https://annas-archive.org", "فهرس كتب ضخم", "libraries", "كتب,فهرس", 1, 0, 1380, 140),
    ("libgen", "Library Genesis", "https://libgen.is", "مكتبة كتب ومقالات", "libraries", "كتب", 0, 0, 1240, 350),
    ("wikimedia", "Wikimedia", "https://wikimedia.org", "مؤسسة المعرفة الحرة", "libraries", "معرفة,موسوعة", 1, 0, 380, 260),
    ("writefreely", "WriteFreely", "https://writefreely.org", "منصة تدوين بسيطة", "blogs", "تدوين", 0, 0, 240, 200),
    ("bearblog", "Bear Blog", "https://bearblog.dev", "مدونات خفيفة", "blogs", "تدوين,خفيف", 0, 0, 300, 150),
    ("mastodon", "Mastodon", "https://joinmastodon.org", "شبكة اجتماعية موزّعة", "social", "تواصل,موزّع", 1, 0, 760, 240),
    ("matrix", "Matrix", "https://matrix.org", "بروتوكول محادثة موزّع", "social", "محادثة,موزّع", 1, 0, 880, 250),
    ("peertube", "PeerTube", "https://joinpeertube.org", "بث فيديو لامركزي", "video", "فيديو,لامركزي", 0, 0, 520, 200),
    ("odysee", "Odysee", "https://odysee.com", "منصة فيديو بديلة", "video", "فيديو", 0, 0, 690, 180),
    ("github", "GitHub", "https://github.com", "استضافة شيفرة", "dev", "شيفرة,تطوير", 1, 0, 2010, 380),
    ("gitlab", "GitLab", "https://gitlab.com", "استضافة شيفرة بديلة", "dev", "شيفرة", 0, 0, 480, 220),
    ("snyk", "Snyk", "https://snyk.io", "فحص ثغرات الاعتماديات", "dev", "ثغرات,فحص", 0, 0, 260, 130),
]

BANNERS = [
    ("hero", "DARK VIDEO", "بث ليلي بلا إعلانات", None, "https://example.com", 1, 0, 0),
    ("hero", "ADMAX", "شبكة إعلانات للمواقع المظلمة", None, "https://example.com", 1, 0, 0),
    ("inline", "VERIFIED.LINKS", "روابط موثّقة يومياً", None, "https://example.com", 1, 0, 0),
]

SETTINGS = [
    ("site_name", "ALONE IN THE DARK"),
    ("tagline", "دليل المواقع المظلمة"),
    ("hero_title", "اكتشف خدمات onion الموثوقة."),
    ("hero_sub", "دليل منسّق يدوياً لروابط onion مُتحقَّق منها، مبني للخصوصية والسرعة. بلا تسجيل، بلا تتبّع، بلا اعتماديات زائدة."),
    ("password", "alone"),
    ("ad_from", "من 64 دولاراً/شهر"),
    ("contact", "ads@alone.onion"),
]


def init():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)


def seed():
    init()
    if one("SELECT COUNT(*) AS n FROM categories")["n"]:
        return False
    with connect() as conn:
        conn.executemany("INSERT INTO categories (slug, name, icon, blurb, sort) VALUES (?, ?, ?, ?, ?)", CATEGORIES)
        ids = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM categories")}
        conn.executemany("INSERT INTO links (slug, title, url, description, category_id, tags, verified, sponsored, clicks, created_at, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime(\"now\", ?), ?)", [(s, t, u, d, ids[c], g, v, sp, cl, "-%d days" % ago, "live") for s, t, u, d, c, g, v, sp, cl, ago in LINKS])
        conn.executemany("INSERT INTO banners (slot, label, sub, image_url, target_url, active, impressions, clicks) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", BANNERS)
        conn.executemany("INSERT INTO settings (key, value) VALUES (?, ?)", SETTINGS)
        conn.commit()
    return True


def stats():
    live = one("SELECT COUNT(*) AS n FROM links WHERE status = ?", ("live",))["n"]
    cats = one("SELECT COUNT(*) AS n FROM categories")["n"]
    fresh = one("SELECT COUNT(*) AS n FROM links WHERE status = ? AND created_at > datetime(\"now\", \"-1 day\")", ("live",))["n"]
    return {"live": live, "cats": cats, "fresh": fresh}


if __name__ == "__main__":
    created = seed()
    print("seeded" if created else "already seeded")
    print(stats())
