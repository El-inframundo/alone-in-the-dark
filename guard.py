import time

RATE = {}
SEEN = {}

# Tor services see every visitor as 127.0.0.1, so these counters are best
# effort: wide enough for real users, tight enough to make automation dull
LIMITS = {
    "submit": (5, 3600),
    "login": (8, 900),
    "adreq": (3, 3600),
}


def limited(key, limit, window):
    now = time.time()
    hits = [t for t in RATE.get(key, []) if now - t < window]
    if len(hits) >= limit:
        RATE[key] = hits
        return True
    hits.append(now)
    RATE[key] = hits
    if len(RATE) > 10000:
        for k in [k for k, v in RATE.items() if not any(now - t < window for t in v)]:
            RATE.pop(k, None)
    return False


def seen_recently(kind, ident, window):
    # a click or impression from the same viewer for the same target inside the
    # window is not counted again, which keeps the numbers honest enough
    now = time.time()
    key = (kind, ident)
    if now - SEEN.get(key, 0) < window:
        return True
    SEEN[key] = now
    if len(SEEN) > 20000:
        for k in [k for k, t in SEEN.items() if now - t >= window]:
            SEEN.pop(k, None)
    return False
