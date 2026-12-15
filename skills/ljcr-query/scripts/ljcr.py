#!/usr/bin/env python3
# Modified for Agent Workbench: close SQLite connections explicitly and use portable locking and per-release cache paths.
"""Look up the La Jolla Combinatorics Repository of D. M. Gordon: covering numbers C(v,k,t) with
their bounds and improvement history, difference sets, cyclic relative difference sets, signed
difference sets and circulant weighing matrices. Standard library only (with sqlite3).

    ljcr.py cover V K T [--all]       C(v,k,t): lower and upper bound, whether it is known
                                      exactly, who recorded the bound and when, the history
                                      (first 25 entries unless --all)
    ljcr.py blocks V K T              where the blocks of that covering are: a 4.2 GB file this
                                      script never downloads
    ljcr.py ds V K LAMBDA [--sets] [--all]
                                      (v,k,lambda) difference sets: the status in each abelian
                                      group of order v that the data lists
    ljcr.py rds M N K LAMBDA [--sets] [--all]
                                      cyclic (m,n,k,lambda) relative difference sets
    ljcr.py sds V K LAMBDA [--sets] [--all]
                                      signed (v,k,lambda) difference sets
    ljcr.py cwm N K [--sets] [--all]  circulant weighing matrices CW(n,k), weight k = s^2
    ljcr.py find DATASET FILTER ... [--all]
                                      rows of DATASET (covers, ds, rds, sds or cwm) matching every
                                      FILTER, first 50 unless --all
    ljcr.py source [DATASET]          versions, files, checksums, DOIs, licence and citation

--sets prints up to 10 stored sets per group (--all: every one) and checks each printed set
against its defining equation.

A FILTER is FIELD OP VALUE with OP one of = != < > <= >= ~ (contains, for text). Quote filters
with < or > for the shell. Fields:
    covers  v k t lower upper gap year by method exact=yes|no
    ds      v k lambda n group status cyclic=yes|no comment
    rds     m n k lambda status comment
    sds     v k lambda n group status cyclic=yes|no comment
    cwm     n k s status comment
status is All, Yes, No or Open, or exists (All or Yes). For covers, year, by and method describe
the entry that first recorded the current upper bound.

Each dataset is downloaded once from a pinned version, checked against its published checksum
(Zenodo's MD5 for the coverings, the Git blob id for the GitHub files) and kept as an SQLite
index under $XDG_CACHE_HOME/open-math-skills/ljcr/. Sizes: coverings 8.3 MB from zenodo.org;
difference sets about 10 MB compressed (93 MB of JSON), signed difference sets 6.1 MB, circulant
weighing matrices 1.4 MB and relative difference sets 79 KB from raw.githubusercontent.com.
"""
import contextlib
import email.utils
import hashlib
import http.client
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import Counter
from pathlib import Path

try:
    import sqlite3
except ImportError:   # some minimal Python builds lack it
    sqlite3 = None
try:
    import fcntl
except ImportError:  # Windows
    import msvcrt

    fcntl = None

AGENT = "open-math-skills/1.0 (ljcr-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "open-math-skills" / "ljcr"
FORMAT = "3"
SHOWN, HISTORY, SETS = 50, 25, 10
LICENCE = ("CC BY 4.0. The site says: \"Each of these databases is being made available under a CC BY "
           "4.0 license. You are free to share and adapt the data any way you like, as long as you give "
           "attribution and indicate what changes have been made.\" (https://dmgordon.org/ljcr/)")
RAW = "https://raw.githubusercontent.com/dmgordo/%s/%s/%s"

SOURCES = {
    "covers": {
        "title": "La Jolla Coverings Repository", "what": "covering designs C(v,k,t)",
        "version": "1.2.1 (Zenodo, 2026-11-10; database frozen after 2026-03-01)",
        "url": "https://zenodo.org/records/24119701/files/coverdata.json?download=1",
        "file": "coverdata.json", "size": 8319503, "md5": "b2c626b07f216aac830d344eff5ad523",
        "short": "1.2.1", "doi": "10.5281/zenodo.24119701", "concept": "10.5281/zenodo.10779736",
        "page": "https://dmgordon.org/covering-designs/",
        "paper": "D. M. Gordon, G. Kuperberg, O. Patashnik, New constructions for covering designs, J. Combin. "
                 "Des. (1995), https://doi.org/10.1002/jcd.3180030404; errata: https://dmgordon.org/errata/",
    },
    "ds": {
        "title": "La Jolla Difference Sets Repository", "what": "difference sets in abelian groups",
        "version": "GitHub dmgordo/difference-sets commit e936aab (2026-11-12, 'Final update'), "
                   "newer than Zenodo version 1.3 (2026-04-24)",
        "repo": "difference-sets", "commit": "e936aaba9374a96feb02fb2c1e8e5b68b135c421",
        "file": "ds.json", "size": 93216974, "blob": "c5a01874dbd28dc284f561dd49fc927fbc057a02",
        "short": "commit e936aab", "doi": None, "concept": "10.5281/zenodo.10775931",
        "archived": "the newest Zenodo version, 1.3 (https://doi.org/10.5281/zenodo.19740740), predates this commit",
        "page": "https://dmgordon.org/difference-sets/", "paper": "",
    },
    "rds": {
        "title": "La Jolla Relative Difference Sets Repository", "what": "cyclic relative difference sets",
        "version": "v2.0 (2026-11-12)",
        "repo": "relative-difference-sets", "commit": "ed71b70c55b5945d39a6f96fa882fadf42c053ed",
        "file": "rds.json", "size": 78846, "blob": "5472cc675bf1361a5d55638e5bec8a64f91f6a0b",
        "short": "v2.0", "doi": "10.5281/zenodo.24170549", "concept": "10.5281/zenodo.14735633",
        "page": "https://dmgordon.org/relative-difference-sets/",
        "paper": "D. M. Gordon, Cyclic relative difference sets and circulant weighing matrices, J. Algebraic "
                 "Combin. (2026), https://doi.org/10.1007/s10801-026-01515-w",
    },
    "sds": {
        "title": "La Jolla Combinatorics Repository: signed difference sets", "what": "signed difference sets",
        "version": "v2.0 (2026-11-12)",
        "repo": "signed-difference-sets", "commit": "0363d5b81eeab023ecb48e4a18facce0423ba45b",
        "file": "sds.json", "size": 6120170, "blob": "34c84a271724562d9a1a4a9eaf64fd0dfb3dac31",
        "short": "v2.0", "doi": "10.5281/zenodo.24170597", "concept": "10.5281/zenodo.7473882",
        "page": "https://dmgordon.org/signed-difference-sets/",
        "paper": "D. M. Gordon, Signed difference sets, Des. Codes Cryptogr. (2023), "
                 "https://doi.org/10.1007/s10623-022-01171-8",
    },
    "cwm": {
        "title": "La Jolla Circulant Weighing Matrices Repository", "what": "proper circulant weighing matrices",
        "version": "v2.0 (2026-11-12)",
        "repo": "circulant-weighing-matrices", "commit": "a0b0e52c720bf9719941e4ab129728f067107cf8",
        "file": "cwm.json", "size": 1394831, "blob": "9728b4b0dd7ac0b8f29cadabcd4e76b631c96203",
        "short": "v2.0", "doi": "10.5281/zenodo.24170503", "concept": "10.5281/zenodo.10775927",
        "page": "https://dmgordon.org/circulant-weighing-matrices/",
        "paper": "K. T. Arasu, D. M. Gordon, Y. Zhang, New nonexistence results on circulant weighing matrices, "
                 "Cryptogr. Commun. (2021), https://doi.org/10.1007/s12095-021-00492-0",
    },
}
BLOCKS = {"url": "https://zenodo.org/records/24119701/files/covers.json?download=1",
          "size": 4191522340, "md5": "bb59d977afd6724b32dcc187f68a229c"}
STATUS = {"All": "exists, all known up to equivalence", "Yes": "exists", "No": "does not exist",
          "Open": "unknown"}


class Fail(Exception):
    pass


def checksum(src):
    return ("md5:" + src["md5"]) if "md5" in src else ("git-blob:" + src["blob"])


def source_url(src):
    return src.get("url") or RAW % (src["repo"], src["commit"], src["file"])


# ---------------------------------------------------------------- download and verify

def retry_after(headers):
    value = (headers or {}).get("Retry-After", "")
    if value.strip().isdigit():
        return int(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
        return max(0, int(when.timestamp() - time.time()))
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def fetch(url, size, tries=3):
    """The body of URL, at most SIZE bytes after any gzip transfer encoding is undone."""
    host = urllib.parse.urlsplit(url).netloc
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=120) as r:
                encoding = (r.headers.get("Content-Encoding") or "identity").strip().lower()
                body = r.read(size + 1)
            if encoding == "gzip":
                d = zlib.decompressobj(16 + zlib.MAX_WBITS)
                body = d.decompress(body, size + 1)
                if not d.eof or d.unconsumed_tail:
                    raise Fail("the compressed download from %s is incomplete or larger than expected" % host)
            elif encoding != "identity":
                raise Fail("%s sent an unexpected encoding %r" % (host, encoding))
            return body
        except urllib.error.HTTPError as e:
            wait = retry_after(e.headers)
            if e.code not in (429, 500, 502, 503, 504) or attempt == tries - 1:
                raise Fail("HTTP %s from %s%s" % (e.code, host, "; it asks to wait %d s" % wait if wait else ""))
            if wait is not None and wait > 60:
                raise Fail("%s answered HTTP %s and asks to wait %d s; try again after that" % (host, e.code, wait))
            time.sleep(max(10 * (attempt + 1), wait or 0))   # zenodo.org asks for 10 s between requests
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, zlib.error) as e:
            if attempt == tries - 1:
                raise Fail("cannot download from %s: %s" % (host, e))
            time.sleep(5 * (attempt + 1))


def verified(name, body):
    src = SOURCES[name]
    if len(body) != src["size"]:
        raise Fail("the download of %s has %d bytes, not the published %d" % (src["file"], len(body), src["size"]))
    if "md5" in src:
        ok = hashlib.md5(body).hexdigest() == src["md5"]
    else:
        ok = hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest() == src["blob"]
    if not ok:
        raise Fail("the download of %s does not match its published checksum (%s)" % (src["file"], checksum(src)))
    return body


# ---------------------------------------------------------------- reading the JSON files

_WS = re.compile(r"\s*")


def entries(text):
    """(key, value) pairs of a top-level JSON object, one at a time (ds.json is 93 MB)."""
    dec = json.JSONDecoder()
    try:
        i = _WS.match(text).end()
        if text[i:i + 1] != "{":
            raise ValueError("not a JSON object")
        i = _WS.match(text, i + 1).end()
        if text[i:i + 1] == "}":
            i += 1
        else:
            while True:
                key, i = dec.raw_decode(text, i)
                i = _WS.match(text, i).end()
                if not isinstance(key, str) or text[i:i + 1] != ":":
                    raise ValueError("bad key at offset %d" % i)
                value, i = dec.raw_decode(text, _WS.match(text, i + 1).end())
                yield key, value
                i = _WS.match(text, i).end()
                c = text[i:i + 1]
                i = _WS.match(text, i + 1).end()
                if c == "}":
                    break
                if c != ",":
                    raise ValueError("expected , or } at offset %d" % i)
        if text[i:].strip():
            raise ValueError("text after the object")
    except ValueError as e:
        raise Fail("the data file is not the expected JSON (%s)" % e)


def bad(key, why):
    raise Fail("unexpected record %s in the data (%s)" % (key[:60], why))


def ints(s):
    return [int(x) for x in s.split(",")]


def entry_fields(key, e, need_sets_len=None):
    """status, comment, sets (list or None) of a difference-set-like record."""
    if not isinstance(e, dict) or e.get("status") not in STATUS:
        bad(key, "status")
    comment = e.get("comment", "")
    sets = e.get("sets")
    if not isinstance(comment, str) or (sets is not None and not isinstance(sets, list)):
        bad(key, "comment or sets")
    if sets and need_sets_len is not None and any(not isinstance(s, list) or len(s) != need_sets_len for s in sets):
        bad(key, "a set of the wrong form")
    return e["status"], comment, sets


def first_and_last(size, imps):
    """The oldest and the newest history entries recording SIZE (the history is newest first)."""
    same = [i for i in imps if i[0] == str(size)]
    return (same[-1], same[0]) if same else (None, None)


def date_of(stamp):
    m = re.match(r"\d{4}-\d\d-\d\d", stamp.strip())
    return m.group(0) if m else ""


def rows_covers(text):
    for key, e in entries(text):
        m = re.fullmatch(r"C\((\d+),(\d+),(\d+)\)", key)
        if not m or not isinstance(e, dict):
            bad(key, "key")
        v, k, t = map(int, m.groups())
        size, low, imps = e.get("size"), e.get("low_bd"), e.get("imps")
        if not (type(size) is int and type(low) is int and 1 <= low <= size and 1 <= t < k < v
                and isinstance(imps, list) and all(isinstance(i, list) and len(i) == 4 and all(
                    isinstance(x, str) for x in i) and re.fullmatch(r"[0-9]+", i[0]) for i in imps)):
            bad(key, "size, lower bound or history")
        first, _ = first_and_last(size, imps)
        year = date_of(first[3])[:4] if first else ""
        yield (v, k, t, low, size, size - low, int(year) if year else None,
               first[2] if first else None, first[1] if first else None, json.dumps(imps, ensure_ascii=False))


def rows_ds(text, signed=False):
    pat = r"%s\((\d+),(\d+),(%s\d+),\[([\d,]+)\]\)" % (("SDS", "-?") if signed else ("DS", ""))
    for key, e in entries(text):
        m = re.fullmatch(pat, key)
        if not m:
            bad(key, "key")
        v, k, lam, grp = int(m.group(1)), int(m.group(2)), int(m.group(3)), ints(m.group(4))
        if math.prod(grp) != v:
            bad(key, "group")
        inv = invariant(grp) if any(b % a for a, b in zip(grp, grp[1:])) else grp   # SDS(475,...,[5,5,19])
        status, comment, sets = entry_fields(key, e, 2 if signed else k)
        rep = e.get("G_rep")
        if isinstance(rep, str) and re.fullmatch(r"\[\s*\d+(\s*,\s*\d+)*\s*\]", rep):
            rep = ints(rep.strip("[] ").replace(" ", ""))
        if rep is not None and (not isinstance(rep, list) or not all(type(x) is int and x > 0 for x in rep)
                                or math.prod(rep) != v):
            bad(key, "G_rep")
        if rep is None and inv != grp:
            rep = grp   # the elements are then written in the factors of the key
        yield (v, k, lam, k - lam, ",".join(map(str, inv)), len(inv), status, comment, len(sets or []),
               json.dumps(sets) if sets else None, ",".join(map(str, rep)) if rep else None)


def rows_rds(text):
    for key, e in entries(text):
        m = re.fullmatch(r"RDS\((\d+),(\d+),(\d+),(\d+)\)", key)
        if not m:
            bad(key, "key")
        mm, n, k, lam = map(int, m.groups())
        status, comment, sets = entry_fields(key, e, k)
        yield mm, n, k, lam, status, comment, len(sets or []), json.dumps(sets) if sets else None


def rows_cwm(text):
    for key, e in entries(text):
        m = re.fullmatch(r"CW\((\d+),(\d+)\)", key)
        if not m:
            bad(key, "key")
        n, s = map(int, m.groups())
        status, comment, sets = entry_fields(key, e, 2)
        yield n, s * s, s, status, comment, len(sets or []), json.dumps(sets) if sets else None


SCHEMA = {
    "covers": ("v INT, k INT, t INT, lower INT, upper INT, gap INT, year INT, who TEXT, method TEXT, imps TEXT",
               "v, k, t", rows_covers),
    "ds": ("v INT, k INT, lambda INT, n INT, grp TEXT, factors INT, status TEXT, comment TEXT, nsets INT, sets TEXT, "
           "rep TEXT", "v, k, lambda", rows_ds),
    "rds": ("m INT, n INT, k INT, lambda INT, status TEXT, comment TEXT, nsets INT, sets TEXT", "m, n, k, lambda",
            rows_rds),
    "sds": ("v INT, k INT, lambda INT, n INT, grp TEXT, factors INT, status TEXT, comment TEXT, nsets INT, sets TEXT, "
            "rep TEXT", "v, k, lambda", lambda text: rows_ds(text, signed=True)),
    "cwm": ("n INT, k INT, s INT, status TEXT, comment TEXT, nsets INT, sets TEXT", "n, k", rows_cwm),
}


# ---------------------------------------------------------------- the SQLite cache

def connect(path, readonly=True):
    if readonly:
        return sqlite3.connect("file:%s?mode=ro" % urllib.request.pathname2url(str(path)), uri=True)
    return sqlite3.connect(str(path))


def cache_path(name):
    src = SOURCES[name]
    return CACHE / ("%s-%s.sqlite" % (name, src.get("md5") or src["blob"]))


def usable(name):
    """(connection, meta) of the cached index of NAME, or (None, None) if it is missing or damaged."""
    path = cache_path(name)
    if not path.is_file():
        return None, None
    con = None
    try:
        con = connect(path)
        meta = dict(con.execute("SELECT name, val FROM meta"))
        columns = [r[1] for r in con.execute("PRAGMA table_info(data)")]
        wanted = ["pos"] + [c.split()[0] for c in SCHEMA[name][0].split(", ")]
        rows = con.execute("SELECT COUNT(*) FROM data").fetchone()[0]
        if (meta.get("format") == FORMAT and meta.get("dataset") == name and meta.get("rows") == str(rows)
                and columns == wanted):
            return con, meta
    except sqlite3.DatabaseError:
        pass
    if con:
        con.close()
    return None, None


@contextlib.contextmanager
def lock(name):
    with (CACHE / ("%s.lock" % name)).open("a+b") as f:
        if fcntl is not None:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        else:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        yield


def build(name, body):
    columns, index, rows = SCHEMA[name]
    path = cache_path(name)
    tmp = path.with_suffix(".%d.tmp" % os.getpid())
    try:
        tmp.unlink(missing_ok=True)
        con = connect(tmp, readonly=False)
        try:
            con.execute("PRAGMA journal_mode=OFF")
            if name in ("ds", "sds"):   # a million small rows: cluster them by their key
                con.execute("CREATE TABLE data (pos INTEGER, %s, PRIMARY KEY (%s, grp)) WITHOUT ROWID"
                            % (columns, index))
            else:
                con.execute("CREATE TABLE data (pos INTEGER, %s)" % columns)
                con.execute("CREATE UNIQUE INDEX params ON data (%s)" % index)
            con.execute("CREATE TABLE meta (name TEXT PRIMARY KEY, val TEXT)")
            marks = ",".join("?" * (columns.count(",") + 2))
            con.executemany("INSERT INTO data VALUES (%s)" % marks,
                            ((i,) + row for i, row in enumerate(rows(body.decode("utf-8")))))
            count = con.execute("SELECT COUNT(*) FROM data").fetchone()[0]
            if not count:
                raise Fail("the %s data file has no records" % name)
            meta = {"format": FORMAT, "dataset": name, "rows": str(count), "checksum": checksum(SOURCES[name]),
                    "version": SOURCES[name]["version"], "built": time.strftime("%Y-%m-%d")}
            con.executemany("INSERT INTO meta VALUES (?, ?)", meta.items())
            con.commit()
        except sqlite3.IntegrityError:
            raise Fail("the %s data file repeats a parameter set" % name)
        finally:
            con.close()
        os.replace(tmp, path)
    except UnicodeError:
        raise Fail("the %s data file is not UTF-8" % name)
    except (OSError, sqlite3.Error) as e:
        raise Fail("cannot write the cache in %s: %s" % (CACHE, e))
    finally:
        if tmp.exists():
            tmp.unlink()


def dataset(name):
    """A read-only connection to the index of NAME, downloading and building it if needed."""
    if sqlite3 is None:
        raise Fail("this Python has no sqlite3 module; use a standard CPython build")
    con, meta = usable(name)
    if con and meta.get("checksum") == checksum(SOURCES[name]):
        return con
    if con:
        con.close()
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        with lock(name):
            con, meta = usable(name)   # another process may have built it meanwhile
            if con and meta.get("checksum") == checksum(SOURCES[name]):
                return con
            if con:
                con.close()
            src = SOURCES[name]
            print("ljcr.py: downloading %s (%s%s, once) from %s and indexing it" % (
                src["file"], human(src["size"]), ", about 10 MB compressed" if name == "ds" else "",
                urllib.parse.urlsplit(source_url(src)).netloc), file=sys.stderr)
            build(name, verified(name, fetch(source_url(src), src["size"])))
            con, meta = usable(name)
            if con and meta.get("checksum") == checksum(src):
                return con
            if con:
                con.close()
            raise Fail("the new %s index could not be opened with the expected checksum" % name)
    except (Fail, OSError) as e:
        raise Fail("%s (no usable cached copy for the pinned %s release %s in %s)"
                   % (e, name, SOURCES[name]["short"], CACHE))


def human(n):
    return "%.1f MB" % (n / 1e6) if n >= 1e6 else "%d KB" % max(1, round(n / 1e3))


# ---------------------------------------------------------------- arithmetic helpers

def factor(n):
    out, p = {}, 2
    while p * p <= n:
        while n % p == 0:
            out[p] = out.get(p, 0) + 1
            n //= p
        p += 1 if p == 2 else 2
    if n > 1:
        out[n] = out.get(n, 0) + 1
    return out


def invariant(cyclic):
    """Invariant factors n1 | n2 | ... of the product of cyclic groups of the given orders."""
    powers = {}
    for c in cyclic:
        for p, e in factor(c).items():
            powers.setdefault(p, []).append(e)
    width = max((len(es) for es in powers.values()), default=0)
    out = [1] * width
    for p, es in powers.items():
        for i, e in enumerate(sorted(es, reverse=True)):
            out[width - 1 - i] *= p ** e
    return out or [1]


def partitions(n):
    p = [1] + [0] * n
    for part in range(1, n + 1):
        for i in range(part, n + 1):
            p[i] += p[i - part]
    return p[n]


def abelian_groups(v):
    return math.prod(partitions(e) for e in factor(v).values())


def schoenheim(v, k, t):
    bound = 1
    for i in range(t - 1, -1, -1):
        bound = -(-(v - i) * bound // (k - i))
    return bound


def is_square(x):
    return x >= 0 and math.isqrt(x) ** 2 == x


# ---------------------------------------------------------------- input

NUMBER = re.compile(r"-?[0-9]+")


def number(text, what, low=1):
    if not NUMBER.fullmatch(text or ""):
        raise Fail("%s must be a whole number written with digits 0-9, not %r" % (what, text))
    x = int(text)
    if x < low:
        raise Fail("%s must be at least %d, not %d" % (what, low, x))
    if x > 10 ** 9:
        raise Fail("%s=%d is far outside the data" % (what, x))
    return x


def fmt_group(grp):
    return "[%s]" % grp


def element(x):
    return "(%s)" % ",".join(map(str, x)) if isinstance(x, list) else str(x)


def fmt_set(s):
    return "{%s}" % ", ".join(element(x) for x in s)


def plural(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else many or one + "s")


# ---------------------------------------------------------------- covering designs

def trivial(v, k, t):
    """The value of a trivial covering number, or None; refuses impossible parameters."""
    if v > 1000:
        raise Fail("C(%d,%d,%d) is far outside the data, which has v <= 99" % (v, k, t))
    if not t <= k <= v:
        raise Fail("a (v,k,t) covering design needs t <= k <= v; got v=%d, k=%d, t=%d" % (v, k, t))
    if k == v:
        return "C(v,v,t) = 1"
    if t == k:
        return "C(v,k,k) = binomial(v,k) = %d" % math.comb(v, k)
    if t == 1:
        return "C(v,k,1) = ceiling(v/k) = %d" % -(-v // k)
    return None


def cover(v, k, t, every):
    known = trivial(v, k, t)
    if known:
        print("%s (a trivial case, not stored in the database)" % known)
        return
    with contextlib.closing(dataset("covers")) as con:
        row = con.execute("SELECT lower, upper, imps FROM data WHERE v=? AND k=? AND t=?", (v, k, t)).fetchone()
        name = "C(%d,%d,%d)" % (v, k, t)
        if row is None:
            span = con.execute("SELECT MIN(v), MAX(v) FROM data WHERE k=? AND t=?", (k, t)).fetchone()
            where = ("for k=%d, t=%d it has v from %d to %d" % ((k, t) + span) if span[0] else
                     "it has 3 <= k <= 25 and 2 <= t <= 8")
            raise Fail("%s is not in the database: %s (v <= 99; coverings with more than about 150,000 blocks "
                       "were mostly not kept). For more see https://coveringrepository.com" % (name, where))
    low, up, imps = row[0], row[1], json.loads(row[2])
    if low == up:
        print("%s = %d: known exactly (the lower bound equals the upper bound)" % (name, up))
    else:
        print("%d <= %s <= %d: not known exactly (gap %d)" % (low, name, up, up - low))
    print("  lower bound %d; the data gives no source for lower bounds (Schoenheim bound, computed here: %d)"
          % (low, schoenheim(v, k, t)))
    first, last = first_and_last(up, imps)
    if first:
        print("  upper bound %d first recorded %s" % (up, entry_text(first)))
        if last is not first:
            print("  newest entry of this size: %s" % entry_text(last))
    else:
        print("  no history entry records the size %d" % up)
    smaller = [i for i in imps if int(i[0]) < up]
    if smaller:
        s = min(smaller, key=lambda i: int(i[0]))
        print("  note: the history also records size %s (%s), below the database's upper bound %d; the database "
              "keeps %d%s" % (s[0], entry_text(s), up, up,
                              "; see the errata of the JCD article: https://dmgordon.org/errata/"
                              if s[2] == "JCD article" else ""))
    print("history (%s, newest first, as stored; sizes are numbers of blocks):" % plural(len(imps), "entry", "entries"))
    for i in imps if every else imps[:HISTORY]:
        print("  %7s  %-10s  %s%s" % (i[0], date_of(i[3]) or "(no date)", i[2] or "(no contributor recorded)",
                                       "  [%s]" % i[1] if i[1] else ""))
    if len(imps) > HISTORY and not every:
        print("  ... %d more entries (--all shows them)" % (len(imps) - HISTORY))
    print("blocks: ljcr.py blocks %d %d %d; %s" % (v, k, t, cite("covers")))


def entry_text(i):
    return "%s, %s%s" % (date_of(i[3]) or "no date", i[2] or "no contributor recorded",
                         ", method: %s" % i[1] if i[1] else "")


def blocks(v, k, t):
    known = trivial(v, k, t)
    if known:
        raise Fail("%s is a trivial case; the database stores no blocks for it" % known)
    with contextlib.closing(dataset("covers")) as con:
        row = con.execute("SELECT upper FROM data WHERE v=? AND k=? AND t=?", (v, k, t)).fetchone()
    name = "C(%d,%d,%d)" % (v, k, t)
    if row is None:
        raise Fail("%s is not in the database (ljcr.py cover %d %d %d explains)" % (name, v, k, t))
    print("%s <= %d: the database's covering has %d blocks of %d points from 1..%d." % (name, row[0], row[0], k, v))
    print("Its blocks are in covers.json of https://doi.org/%s, under the key \"%s\":"
          % (SOURCES["covers"]["doi"], name))
    print("  %s" % BLOCKS["url"])
    print("  %s bytes (%.1f GiB), md5 %s" % (format(BLOCKS["size"], ","), BLOCKS["size"] / 2 ** 30, BLOCKS["md5"]))
    print("This script never downloads it. Download it only if the person asks for the blocks and "
          "accepts the size, then check the md5.")


# ---------------------------------------------------------------- difference sets and relatives

def show_rows(rows, header, every, want_sets, signed=False, check=None):
    """Print each row; with WANT_SETS also its stored sets, each checked by CHECK(row, set) if given."""
    for r in rows:
        print("  " + header(r))
        if want_sets and r["sets"]:
            sets = json.loads(r["sets"])
            if r.get("rep"):
                print("    elements written in Z%s, not in the invariant factors" % " x Z".join(r["rep"].split(",")))
            shown = sets if every else sets[:SETS]
            for i, s in enumerate(shown):
                print("    %d: %s" % (i, "P = %s, N = %s" % (fmt_set(s[0]), fmt_set(s[1])) if signed else fmt_set(s)))
            if len(sets) > SETS and not every:
                print("    ... %d more (--all prints them)" % (len(sets) - SETS))
            if check:
                results = [check(r, s) for s in shown]
                bad = [str(i) for i, ok in enumerate(results) if ok is False]
                if bad:
                    print("    CHECK FAILED here for set %s: not a solution of the difference equation"
                          % ", ".join(bad))
                elif all(results):
                    print("    checked here: %s the difference equation" % (
                        "the set shown satisfies" if len(shown) == 1 else "all %d sets shown satisfy" % len(shown)))
                else:
                    print("    not checked here (too large)")


def differences(elements, signs, factors, limit=4000000):
    """Signed counts of the nonzero differences x - y in Z_f1 x ... x Z_fr; None if the elements are not
    distinct elements of that group, False if the check would take too long."""
    pts = [tuple(x) if isinstance(x, list) else (x,) for x in elements]
    if (len(set(pts)) != len(pts) or any(len(x) != len(factors) or not all(
            type(a) is int and 0 <= a < f for a, f in zip(x, factors)) for x in pts)):
        return None
    if len(pts) ** 2 > limit:
        return False
    c = Counter()
    for i, (x, sx) in enumerate(zip(pts, signs)):
        for j, (y, sy) in enumerate(zip(pts, signs)):
            if i != j:
                c[tuple((a - b) % f for a, b, f in zip(x, y, factors))] += sx * sy
    return c


def satisfies(plus, minus, factors, lam, forbidden=None):
    """Whether D = sum(plus) - sum(minus) has every nonzero element as a signed difference LAM times,
    and 0 times inside the FORBIDDEN subgroup (m, n) = mZ_mn: True, False, or None if too large."""
    c = differences(plus + minus, [1] * len(plus) + [-1] * len(minus), factors)
    if c is None or c is False:
        return False if c is None else None

    def inside(g):
        return forbidden is not None and g[0] % forbidden[0] == 0
    if any(n != (0 if inside(g) else lam) for g, n in c.items()):
        return False
    outside = math.prod(factors) - (forbidden[1] if forbidden else 1)
    return lam == 0 or sum(1 for g in c if not inside(g)) == outside


def factors_of(r):
    return [int(x) for x in (r.get("rep") or r["grp"]).split(",")]


def status_text(r):
    s = "%s: %s" % (r["status"], STATUS[r["status"]])
    if r["status"] in ("All", "Yes"):
        s += "; %s stored" % plural(r["nsets"], "set") if r["nsets"] else "; none stored"
    return s + ("  -- %s" % r["comment"] if r["comment"] else "")


def dict_rows(cur):
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur]


def ds(v, k, lam, want_sets, every, signed=False):
    name = "signed (%d,%d,%d) difference set" % (v, k, lam) if signed else "(%d,%d,%d) difference set" % (v, k, lam)
    n = k - lam
    if not signed:
        if k >= v:
            raise Fail("this difference-set query requires k < v")
        if k * (k - 1) != lam * (v - 1):
            print("No %s exists in any group: k(k-1) = %d differs from lambda(v-1) = %d (counting)."
                  % (name, k * (k - 1), lam * (v - 1)))
            return
        if n == 1:
            print("A %s exists in every group of order %d: take a %s. The database omits these "
                  "trivial parameters." % (name, v, "singleton" if k == 1 else "singleton's complement"))
            return
        if v % 2 == 0 and not is_square(n):
            print("No difference set exists: v is even and n = %d is not a square (Schutzenberger)." % n)
            return
        if 2 * k > v:
            k2, lam2 = v - k, v - 2 * k + lam
            print("The data lists k < v/2. The complement of a (%d,%d,%d) difference set is a (%d,%d,%d) difference "
                  "set in the same group. Complement a stored set below to get one for the requested parameters."
                  % (v, k, lam, v, k2, lam2))
            return ds(v, k2, lam2, want_sets, every)
    else:
        if k > v:
            raise Fail("a signed difference set has k <= v")
        if not is_square(k + lam * (v - 1)):
            print("No %s exists in any group: applying the augmentation map gives (|P|-|N|)^2 = k + lambda(v-1) "
                  "= %d, which is not a square." % (name, k + lam * (v - 1)))
            return
    with contextlib.closing(dataset("sds" if signed else "ds")) as con:
        rows = dict_rows(con.execute("SELECT * FROM data WHERE v=? AND k=? AND lambda=? ORDER BY pos", (v, k, lam)))
        groups = abelian_groups(v)
        if not rows:
            lo, hi = con.execute("SELECT MIN(v), MAX(v) FROM data").fetchone()
            if signed:
                print("No row for (%d,%d,%d) in the signed difference set data (v from %d to %d). No row is not a "
                      "proof of nonexistence." % (v, k, lam, lo, hi))
            else:
                print("No row for (%d,%d,%d) in the difference set data (it lists v from %d to %d)." % (v, k, lam, lo, hi))
                claim = "The repository says every parameter set with v < 100000 passing the counting, Schutzenberger " \
                        "and Bruck-Ryser-Chowla tests is listed"
                if v % 2 == 0 and v < 100000:
                    print("%s. These parameters pass the counting and Schutzenberger tests (checked here; Bruck-Ryser-"
                          "Chowla concerns odd v), so the missing row is unexpected: check the source." % claim)
                elif v < 100000:
                    print("%s. These pass the counting test. Consult the source and check Bruck-Ryser-Chowla "
                          "before drawing a conclusion." % claim)
                else:
                    print("Above v = 100000 the data is not described as complete: no row is not a proof of "
                          "nonexistence.")
            return
    print("%s%s (n = k - lambda = %d); %s of order %d, %s:" % (
        name[0].upper(), name[1:] + "s", n, plural(groups, "abelian group"), v, "%d listed" % len(rows)))
    if signed:
        def check(r, s):
            return len(s[0]) + len(s[1]) == k and satisfies(s[0], s[1], factors_of(r), lam)
    else:
        def check(r, s):
            return len(s) == k and satisfies(s, [], factors_of(r), lam)
    show_rows(rows, lambda r: "%-14s %s" % (fmt_group(r["grp"]), status_text(r)), every, want_sets, signed, check)
    if not want_sets and any(r["nsets"] for r in rows):
        print("(--sets prints the stored sets%s)" % (" as P (sign +1) and N (sign -1)" if signed else ""))
    print("Groups are given by invariant factors ([2,8] is Z2 x Z8). %s" % cite("sds" if signed else "ds"))


def rds(m, n, k, lam, want_sets, every):
    if n < 2 or k > m * n or lam < 1:
        raise Fail("a relative (m,n,k,lambda) difference set here has n >= 2, k <= mn and lambda >= 1")
    if k * (k - 1) != lam * n * (m - 1):
        print("No (%d,%d,%d,%d) relative difference set exists: k(k-1) = %d differs from lambda*n*(m-1) = %d "
              "(counting)." % (m, n, k, lam, k * (k - 1), lam * n * (m - 1)))
        return
    with contextlib.closing(dataset("rds")) as con:
        rows = dict_rows(con.execute("SELECT * FROM data WHERE m=? AND n=? AND k=? AND lambda=?", (m, n, k, lam)))
        print("Cyclic (%d,%d,%d,%d) relative difference sets: in Z%d relative to the subgroup %dZ%d of order %d; "
              "they lift a cyclic (%d,%d,%d) difference set (ljcr.py ds %d %d %d)."
              % (m, n, k, lam, m * n, m, m * n, n, m, k, lam * n, m, k, lam * n))
        if not rows:
            kmax, mmax = con.execute("SELECT MAX(k), MAX(m) FROM data").fetchone()
            print("No row for these parameters (the data covers cyclic relative difference sets with k <= %d, m <= %d). "
                  "No row is not a proof of nonexistence." % (kmax, mmax))
            return
    show_rows(rows, status_text, every, want_sets,
              check=lambda r, s: len(s) == k and satisfies(s, [], [m * n], lam, forbidden=(m, n)))
    if not want_sets and rows[0]["nsets"]:
        print("(--sets prints the stored sets as residues mod %d)" % (m * n))
    print(cite("rds"))


def cwm(n, k, want_sets, every):
    if k < 1 or k > n:
        raise Fail("a circulant weighing matrix CW(n,k) has 1 <= k <= n")
    if not is_square(k):
        print("No CW(%d,%d) exists: the weight of a circulant weighing matrix is a square (k = s^2). If you meant "
              "the data's s = %d, the weight is %d: ljcr.py cwm %d %d" % (n, k, k, k * k, n, k * k))
        return
    s = math.isqrt(k)
    if s == 1:
        print("CW(n,1) is a signed permutation matrix (trivial; not in the data).")
        return
    with contextlib.closing(dataset("cwm")) as con:
        lo, hi = con.execute("SELECT MIN(s), MAX(s) FROM data").fetchone()
        top = con.execute("SELECT MAX(n) FROM data WHERE s=?", (s,)).fetchone()[0]
        rows = dict_rows(con.execute("SELECT * FROM data WHERE n=? AND s=?", (n, s)))
        print("CW(%d,%d) (data key CW(%d,%d): the data writes s, the square root of the weight)" % (n, k, n, s))
        if not rows:
            print("Not in the data: it covers weights s^2 with %d <= s <= %d and orders s^2 <= n <= %s."
                  % (lo, hi, top or "?"))
            return
        show_rows(rows, lambda r: "proper CW(%d,%d): %s" % (n, k, status_text(r)), every, want_sets, signed=True,
                  check=lambda r, x: (len(x[0]) + len(x[1]) == k and abs(len(x[0]) - len(x[1])) == s
                                      and satisfies(x[0], x[1], [n], 0)))
        # A CW(d,k) with d | n blows up to a (not proper) CW(n,k); every CW(n,k) arises so from a proper one.
        divs = [d for d in range(s * s, n) if n % d == 0]
        found = dict_rows(con.execute("SELECT n, status FROM data WHERE s=? AND n IN (%s)" % ",".join("?" * len(divs)),
                                      [s] + divs)) if divs else []
    yes = [r["n"] for r in found if r["status"] in ("All", "Yes")]
    open_ = [r["n"] for r in found if r["status"] == "Open"]
    if rows[0]["status"] in ("All", "Yes") or yes:
        note = "exists" + (" (as a blow-up of a proper CW(d,%d) for d = %s, dividing %d)" % (
            k, ", ".join(map(str, yes)), n) if rows[0]["status"] not in ("All", "Yes") else "")
    elif rows[0]["status"] == "Open" or open_:
        note = "unknown: the proper case is open for d = %s" % ", ".join(
            map(str, ([n] if rows[0]["status"] == "Open" else []) + open_))
    elif len(found) == len(divs):
        note = "does not exist (no proper CW(d,%d) for any d dividing %d with %d <= d <= %d)" % (k, n, k, n)
    else:
        note = "not decided from the data"
    print("  any CW(%d,%d), proper or not: %s" % (n, k, note))
    if not want_sets and rows[0]["nsets"]:
        print("(--sets prints the first rows as P = positions of +1, N = positions of -1)")
    print(cite("cwm"))


# ---------------------------------------------------------------- find

INT, TEXT, STAT, BOOL, GROUP = "int", "text", "status", "bool", "group"
FIELDS = {
    "covers": {"v": INT, "k": INT, "t": INT, "lower": INT, "upper": INT, "gap": INT, "year": INT, "by": TEXT,
               "method": TEXT, "exact": BOOL},
    "ds": {"v": INT, "k": INT, "lambda": INT, "n": INT, "group": GROUP, "status": STAT, "cyclic": BOOL,
           "comment": TEXT},
    "rds": {"m": INT, "n": INT, "k": INT, "lambda": INT, "status": STAT, "comment": TEXT},
    "sds": {"v": INT, "k": INT, "lambda": INT, "n": INT, "group": GROUP, "status": STAT, "cyclic": BOOL,
            "comment": TEXT},
    "cwm": {"n": INT, "k": INT, "s": INT, "status": STAT, "comment": TEXT},
}
FILTER = re.compile(r"^([A-Za-z]+)\s*(!=|<=|>=|=|<|>|~)(.*)$")


def where(name, args):
    """SQL condition and parameters for the filters ARGS of dataset NAME."""
    fields, seen, bounds, sql, params = FIELDS[name], set(), {}, [], []
    for a in args:
        m = FILTER.match(a)
        if not m:
            raise Fail("not a filter: %r (want FIELD=VALUE, FIELD<=VALUE, FIELD~TEXT; fields of %s: %s)"
                       % (a, name, " ".join(fields)))
        field, op, value = m.group(1).lower(), m.group(2), m.group(3).strip()
        if field not in fields:
            raise Fail("%s has no field %r; its fields: %s" % (name, field, " ".join(fields)))
        if (field, op) in seen:
            raise Fail("the filter %s%s is given twice" % (field, op))
        seen.add((field, op))
        kind = fields[field]
        if not value:
            raise Fail("the filter %s%s has no value" % (field, op))
        if kind == INT:
            if op == "~":
                raise Fail("%s is a number: use = != < > <= >=" % field)
            x = number(value, field, low=-10 ** 9)
            lo, hi = bounds.get(field, (None, None))
            if op in ("=", ">=", ">"):
                lo = max(lo, x + (op == ">")) if lo is not None else x + (op == ">")
            if op in ("=", "<=", "<"):
                hi = min(hi, x - (op == "<")) if hi is not None else x - (op == "<")
            bounds[field] = (lo, hi)
            sql.append("%s %s ?" % (field, op))
            params.append(x)
        elif op not in (("=", "!=", "~") if kind == TEXT else ("=", "!=")):
            raise Fail("%s takes = or !=%s" % (field, " or ~" if kind == TEXT else ""))
        elif kind == TEXT:
            column = "who" if field == "by" else field
            if op == "~":
                sql.append("instr(lower(COALESCE(%s, '')), ?) > 0" % column)
            else:
                sql.append("lower(COALESCE(%s, '')) %s ?" % (column, op))
            params.append(value.lower())
        elif kind == STAT:
            wanted = {"all": ["All"], "yes": ["Yes"], "no": ["No"], "open": ["Open"], "exists": ["All", "Yes"]}
            if value.lower() not in wanted:
                raise Fail("status is All, Yes, No, Open or exists (All or Yes), not %r" % value)
            vals = wanted[value.lower()]
            sql.append("status %sIN (%s)" % ("NOT " if op == "!=" else "", ",".join("?" * len(vals))))
            params += vals
        elif kind == BOOL:
            if value.lower() not in ("yes", "no"):
                raise Fail("%s is yes or no, not %r" % (field, value))
            truth = (value.lower() == "yes") == (op == "=")
            sql.append({"exact": "gap %s 0", "cyclic": "factors %s 1"}[field] % ("=" if truth else "!="))
        else:
            orders = [number(p, "a cyclic factor in group=", 1) for p in value.strip("[]").split(",")]
            sql.append("grp %s ?" % op)
            params.append(",".join(map(str, invariant(orders))))
    for field, (lo, hi) in bounds.items():
        if lo is not None and hi is not None and lo > hi:
            raise Fail("no row can satisfy the %s filters (empty range)" % field)
    return " AND ".join(sql) or "1", params


COLUMNS = {
    "covers": (("v", "v"), ("k", "k"), ("t", "t"), ("lower", "lower"), ("upper", "upper"), ("exact", None),
               ("since", "year"), ("by", "who")),
    "ds": (("v", "v"), ("k", "k"), ("lambda", "lambda"), ("n", "n"), ("group", "grp"), ("status", "status"),
           ("sets", "nsets"), ("comment", "comment")),
    "rds": (("m", "m"), ("n", "n"), ("k", "k"), ("lambda", "lambda"), ("status", "status"), ("sets", "nsets"),
            ("comment", "comment")),
    "sds": (("v", "v"), ("k", "k"), ("lambda", "lambda"), ("n", "n"), ("group", "grp"), ("status", "status"),
            ("sets", "nsets"), ("comment", "comment")),
    "cwm": (("n", "n"), ("k", "k"), ("s", "s"), ("status", "status"), ("sets", "nsets"), ("comment", "comment")),
}
UNITS = {"covers": "covering entries (v,k,t)", "ds": "difference-set rows (v,k,lambda, group)",
         "rds": "relative difference set rows (m,n,k,lambda)", "sds": "signed difference set rows (v,k,lambda, group)",
         "cwm": "circulant weighing matrix rows (n,k)"}


def find(name, args, every):
    if name not in FIELDS:
        raise Fail("find takes a dataset first: covers, ds, rds, sds or cwm (not %r)" % name)
    if not args:
        raise Fail("give at least one filter, such as %s" % {"covers": "k=6 t=3", "ds": "status=Open 'v<=100'",
                                                             "rds": "status=Open", "sds": "status=exists 'v<=50'",
                                                             "cwm": "status=Open 'n<=200'"}[name])
    cond, params = where(name, args)
    with contextlib.closing(dataset(name)) as con:
        total = con.execute("SELECT COUNT(*) FROM data WHERE " + cond, params).fetchone()[0]
        everything = con.execute("SELECT COUNT(*) FROM data").fetchone()[0]
        limit = "" if every else " LIMIT %d" % SHOWN
        rows = dict_rows(con.execute("SELECT * FROM data WHERE %s ORDER BY pos%s" % (cond, limit), params))
        table = []
        for r in rows:
            line = []
            for head, col in COLUMNS[name]:
                if head == "exact":
                    x = "yes" if r["gap"] == 0 else "no"
                elif col == "grp":
                    x = fmt_group(r["grp"])
                elif col in ("who", "comment"):
                    x = (r[col] or "") if len(r[col] or "") <= 60 else r[col][:57] + "..."
                else:
                    x = "" if r[col] is None else str(r[col])
                line.append(x)
            table.append(line)
        heads = [h for h, _ in COLUMNS[name]]
        widths = [max([len(h)] + [len(l[i]) for l in table]) for i, h in enumerate(heads)]
        if table:
            print("  ".join(h.ljust(w) for h, w in zip(heads, widths)).rstrip())
            for l in table:
                print("  ".join(x.ljust(w) for x, w in zip(l, widths)).rstrip())
        note = ""
        if name == "covers" and any(a.lower().startswith("year") for a in args):
            undated = con.execute("SELECT COUNT(*) FROM data WHERE year IS NULL").fetchone()[0]
            note = "; %d entries whose upper bound has no dated history entry never match year filters" % undated
    print("(%d of %d %s match%s%s)" % (total, everything, UNITS[name],
                                       "; first %d shown, --all lists them" % SHOWN if total > len(rows) else "", note))
    if name == "covers":
        print("(since = year the current upper bound was first recorded; by = who recorded it)")
    print(cite(name))


# ---------------------------------------------------------------- source and citation

def doi_link(src):
    return "https://doi.org/%s" % (src["doi"] or src["concept"])


def cite(name):
    src = SOURCES[name]
    return "Source: %s, %s, %s (CC BY 4.0; ljcr.py source %s)." % (src["title"], src["short"], doi_link(src), name)


def citation(name):
    src = SOURCES[name]
    if src["doi"] is None:
        return ("Gordon, D. M. (2026). %s [Data set]. GitHub, dmgordo/%s, commit %s. Archived versions: %s"
                % (src["title"], src["repo"], src["commit"][:7], doi_link(src)))
    return "Gordon, D. M. (2026). %s (%s) [Data set]. Zenodo. %s" % (src["title"], src["short"], doi_link(src))


def source(names):
    for name in names:
        src = SOURCES[name]
        print("%s (%s): %s" % (name, src["what"], src["title"]))
        print("  version   %s" % src["version"])
        print("  file      %s" % source_url(src))
        print("            %s bytes, %s" % (format(src["size"], ","), checksum(src)))
        if src["doi"]:
            print("  DOI       https://doi.org/%s (all versions: https://doi.org/%s)" % (src["doi"], src["concept"]))
        else:
            print("  DOI       none for this commit; all archived versions: https://doi.org/%s;" % src["concept"])
            print("            %s" % src["archived"])
        print("  page      %s" % src["page"])
        if src["paper"]:
            print("  paper     %s" % src["paper"])
        print("  cite      %s" % citation(name))
        con, meta = usable(name) if sqlite3 else (None, None)
        if con:
            print("  cache     %s rows, built %s from %s" % (format(int(meta["rows"]), ","), meta["built"],
                                                             meta["checksum"]))
            con.close()
        else:
            print("  cache     not downloaded yet (%s)" % human(src["size"]))
        if name == "covers":
            print("  blocks    covers.json, %s bytes (%.1f GiB), never downloaded by this script; see ljcr.py blocks"
                  % (format(BLOCKS["size"], ","), BLOCKS["size"] / 2 ** 30))
        print()
    print("Licence: %s" % LICENCE)
    print("Not affiliated with D. M. Gordon or IDA/CCR La Jolla. Cache: %s" % CACHE)


# ---------------------------------------------------------------- command line

ALLOWED = {"cover": {"--all"}, "blocks": set(), "ds": {"--sets", "--all"}, "rds": {"--sets", "--all"},
           "sds": {"--sets", "--all"}, "cwm": {"--sets", "--all"}, "find": {"--all"}, "source": set()}
ARITY = {"cover": ("V K T", 3), "blocks": ("V K T", 3), "ds": ("V K LAMBDA", 3), "rds": ("M N K LAMBDA", 4),
         "sds": ("V K LAMBDA", 3), "cwm": ("N K", 2)}


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if not argv or argv[0] not in ALLOWED:
        print(__doc__)
        return 2
    cmd, rest = argv[0], list(argv[1:])
    flags = {f: rest.count(f) for f in ("--all", "--sets")}
    if any(n > 1 for n in flags.values()):
        raise Fail("an option is given twice")
    rest = [a for a in rest if a not in flags]
    used = {f for f, n in flags.items() if n}
    for a in rest:
        if a.startswith("--"):
            raise Fail("unknown option %s" % a)
    if used - ALLOWED[cmd]:
        raise Fail("%s does not take %s" % (cmd, ", ".join(sorted(used - ALLOWED[cmd]))))
    every, sets = bool(flags["--all"]), bool(flags["--sets"])
    if cmd == "source":
        unknown = [a for a in rest if a not in SOURCES]
        if unknown:
            raise Fail("unknown dataset %r; choose from %s" % (unknown[0], ", ".join(SOURCES)))
        source(rest or list(SOURCES))
        return 0
    if cmd == "find":
        if not rest:
            raise Fail("find takes a dataset (covers, ds, rds, sds or cwm) and filters")
        find(rest[0].lower(), rest[1:], every)
        return 0
    usage, count = ARITY[cmd]
    if len(rest) != count:
        raise Fail("%s takes %s (got %d values)" % (cmd, usage, len(rest)))
    names = usage.lower().split()
    if cmd in ("ds", "sds"):
        x = [number(rest[0], "v"), number(rest[1], "k"),
             number(rest[2], "lambda", low=-10 ** 9 if cmd == "sds" else 0)]
    else:
        x = [number(a, n) for a, n in zip(rest, names)]
    if cmd == "cover":
        cover(x[0], x[1], x[2], every)
    elif cmd == "blocks":
        blocks(x[0], x[1], x[2])
    elif cmd in ("ds", "sds"):
        ds(x[0], x[1], x[2], sets, every, signed=cmd == "sds")
    elif cmd == "rds":
        rds(x[0], x[1], x[2], x[3], sets, every)
    else:
        cwm(x[0], x[1], sets, every)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("ljcr.py: %s" % e, file=sys.stderr)
        sys.exit(1)
    except sqlite3.Error as e:
        print("ljcr.py: the cached index in %s cannot be read (%s); delete the .sqlite file there and retry"
              % (CACHE, e), file=sys.stderr)
        sys.exit(1)
    except BrokenPipeError:
        sys.exit(1)
