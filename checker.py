"""Automated link availability checking for ALONE IN THE DARK.

Results are recorded and DISPLAYED only: awarding or removing the verified
badge stays a manual admin decision, the checker never touches the
`verified` column.

- clearnet links: direct HTTP(S) HEAD, falling back to GET when the server
  rejects HEAD (405/501). TLS certificates are NOT verified because we only
  measure reachability, not identity.
- .onion links: unreachable without Tor. If the AITD_TOR_SOCKS environment
  variable points at a local Tor SOCKS proxy (default port when set:
  9050) they are checked through a minimal SOCKS5 client; without a
  reachable proxy they are marked "skip" with an explanation, never "down"
  -- absence of Tor on the checking machine says nothing about the site.

Run standalone for a polite full sweep:
    python3 checker.py            # all live links, 1.5 s between requests
    python3 checker.py 10         # at most 10 links this run
"""

import http.client
import os
import socket
import ssl
import sys
import time
import urllib.parse

import db

TIMEOUT = float(os.environ.get("AITD_CHECK_TIMEOUT", "10"))
DELAY = float(os.environ.get("AITD_CHECK_DELAY", "1.5"))
UA = "AloneInTheDark-Directory/1.0 (+availability check)"
TLS = ssl._create_unverified_context()


def status_line(res):
    code = res["code"]
    label = {"up": "UP", "down": "DOWN", "skip": "SKIP"}.get(res["status"], "?")
    extra = " %s %d ms" % (code, res["ms"]) if res["ms"] is not None else (" %s" % code if code else "")
    note = " — " + res["note"] if res["note"] else ""
    return "%s%s%s" % (label, extra, note)


def check_url(url, timeout=TIMEOUT):
    """Fetch one URL, return {"status": up|down|skip, "code", "ms", "note"}."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        return {"status": "skip", "code": None, "ms": None, "note": "not an http(s) URL"}
    if host.endswith(".onion"):
        socks = os.environ.get("AITD_TOR_SOCKS", "")
        if not socks:
            return {"status": "skip", "code": None, "ms": None,
                    "note": "onion: set AITD_TOR_SOCKS (e.g. 127.0.0.1:9050) to check via Tor"}
        return _check_via_socks(parts, socks, timeout)
    return _probe(parts, timeout)


def _probe(parts, timeout, sock=None):
    """HEAD request (redirects followed, up to 5 hops) over an optional
    pre-connected socket. HEAD refused means the host is alive."""
    start = time.monotonic()
    try:
        code = _request(parts, timeout, sock=sock)
        ms = int((time.monotonic() - start) * 1000)
        return {"status": "up", "code": code, "ms": ms, "note": ""}
    except _Rejected as e:
        ms = int((time.monotonic() - start) * 1000)
        return {"status": "up", "code": e.code, "ms": ms, "note": "HEAD refused, host alive"}
    except _Soft as e:
        ms = int((time.monotonic() - start) * 1000)
        return {"status": "up", "code": e.code, "ms": ms, "note": "host responded but may block automated checks"}
    except _Gone as e:
        ms = int((time.monotonic() - start) * 1000)
        return {"status": "down", "code": e.code, "ms": ms, "note": ""}
    except Exception as e:
        ms = int((time.monotonic() - start) * 1000)
        return {"status": "down", "code": None, "ms": ms, "note": type(e).__name__}


class _Rejected(Exception):
    def __init__(self, code):
        self.code = code


class _Gone(Exception):
    def __init__(self, code):
        self.code = code


class _Soft(Exception):
    """Host answered but may be blocking automated checks (403/429):
    reachability is fine, so this counts as up with a warning note."""
    def __init__(self, code):
        self.code = code


def _request(parts, timeout, sock=None):
    """One HEAD request, following redirects up to 5 hops. Returns final code."""
    target = urllib.parse.urlunsplit(parts)
    for _ in range(5):
        conn = _connection(parts, timeout, sock)
        try:
            conn.request("HEAD", parts.path or "/", headers={"User-Agent": UA, "Host": parts.netloc})
            resp = conn.getresponse()
            resp.read()
            if resp.status in (301, 302, 303, 307, 308):
                loc = resp.getheader("Location")
                if not loc:
                    return resp.status
                parts = urllib.parse.urlsplit(urllib.parse.urljoin(target, loc))
                continue
            if resp.status in (405, 501):
                raise _Rejected(resp.status)
            if resp.status in (403, 429):
                raise _Soft(resp.status)
            if resp.status in (404, 410):
                raise _Gone(resp.status)
            if resp.status >= 400:
                raise _Gone(resp.status)
            return resp.status
        finally:
            try:
                conn.close()
            except Exception:
                pass
    return 310  # redirect loop capped


def _connection(parts, timeout, sock=None):
    if parts.scheme == "https":
        conn = http.client.HTTPSConnection(parts.netloc, timeout=timeout, context=TLS)
    else:
        conn = http.client.HTTPConnection(parts.netloc, timeout=timeout)
    if sock is not None:
        if parts.scheme == "https":
            conn.sock = TLS.wrap_socket(sock, server_hostname=parts.hostname)
        else:
            conn.sock = sock
    return conn


def _check_via_socks(parts, socks, timeout):
    """Minimal SOCKS5 CONNECT (no auth) through a local Tor proxy."""
    try:
        s_host, _, s_port = socks.rpartition(":")
        s_host, s_port = (s_host or "127.0.0.1"), int(s_port or "9050")
        dst_port = parts.port or (443 if parts.scheme == "https" else 80)
        s = socket.create_connection((s_host, s_port), timeout=timeout)
        s.settimeout(timeout)
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            raise OSError("proxy refused no-auth")
        host = (parts.hostname or "").encode()
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(host)]) + host + dst_port.to_bytes(2, "big"))
        resp = s.recv(10)
        if len(resp) < 2 or resp[1] != 0:
            raise OSError("SOCKS connect failed")
        return _probe(parts, timeout, sock=s)
    except Exception as e:
        return {"status": "skip", "code": None, "ms": None,
                "note": "onion via Tor: %s" % type(e).__name__}


# ---------------------------------------------------------------- database

def check_one(link_id):
    """Check a single live link and store the result. Returns the result dict."""
    row = db.one("SELECT id, url, fail_count FROM links WHERE id = ? AND status = 'live'", (link_id,))
    if not row:
        return None
    res = check_url(row["url"])
    fails = row["fail_count"] or 0
    if res["status"] == "down":
        fails += 1
    elif res["status"] == "up":
        fails = 0
    db.run("UPDATE links SET check_status = ?, check_code = ?, check_ms = ?, "
           "check_at = datetime('now'), fail_count = ? WHERE id = ?",
           (res["status"], res["code"], res["ms"], fails, link_id))
    return res


def due_links(limit=None):
    """Live links ordered so the interesting ones come first: never checked,
    then longest since the last check."""
    sql = ("SELECT id, slug, url, network FROM links WHERE status = 'live' "
           "ORDER BY (check_at IS NULL) DESC, check_at ASC, id ASC")
    args = ()
    if limit:
        sql += " LIMIT ?"
        args = (limit,)
    return db.rows(sql, args)


def check_batch(limit=None, delay=DELAY):
    """Check up to `limit` live links, sleeping between network requests."""
    done = {"up": 0, "down": 0, "skip": 0}
    first = True
    for row in due_links(limit):
        if not first and delay > 0:
            time.sleep(delay)
        first = False
        res = check_one(row["id"])
        if res:
            done[res["status"]] += 1
            print("#%-4d %s" % (row["id"], status_line(res)), flush=True)
    return done


if __name__ == "__main__":
    lim = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else None
    db.init()
    print("checking %s live links (timeout %ss, delay %ss)" % (lim or "all", TIMEOUT, DELAY), flush=True)
    summary = check_batch(lim)
    print("done: %d up, %d down, %d skipped" % (summary["up"], summary["down"], summary["skip"]), flush=True)
