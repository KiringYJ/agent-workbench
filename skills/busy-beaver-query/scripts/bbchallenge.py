#!/usr/bin/env python3
# Modified for Agent Workbench: use native file locks and a portable monotonic clock.
"""Look up Busy Beaver Challenge machines and BusyBeaverWiki pages, and run Turing machines from
a blank tape. Standard library only.

    bbchallenge.py machine ID|CODE [ID|CODE ...]
                        a 5-state 2-symbol machine of the challenge's seed database, by its id
                        (0 to 88,664,063) or its code: the code as stored, its status, the decider
                        run that settled it, and the BusyBeaverWiki page about it if there is one
                        (at most 10 machines)
    bbchallenge.py simulate CODE [--steps N]
                        run a machine (up to 25 states and 10 symbols) from a blank tape for at
                        most N steps (default 1,000,000; at most 100,000,000): whether it halted,
                        the steps, the non-zero symbols left and the cells the head visited
    bbchallenge.py search WORDS [--limit N] [--offset N]
                        BusyBeaverWiki pages whose title, then whose text, contains every word
                        (10 text matches per page, --limit at most 50, with the total)
    bbchallenge.py page TITLE [--section NAME|NUMBER] [--lines N | --all]
                        a BusyBeaverWiki page as plain text with its revision, link and licence
                        (first 100 lines; its sections are listed first)

CODE is in the standard text format: one group per state (A, B, C, ...), separated by "_" (or
spaces, as in wiki titles); each group lists, for each symbol read (0, 1, ...), the symbol
written, the move (L or R) and the next state, e.g. 1RB0LD_1LC1RC_1LA0RC_---0LE_0RB1LD. "---" is
an undefined transition, which halts; a next state beyond the machine's states (usually Z or H)
is a halting transition. ID is a seed database index such as 7410754 (also #7,410,754, or a
bbchallenge.org/ID link).

Requests go one at a time, at least 1 second apart across runs that share the cache, and answers
are reused for an hour from $XDG_CACHE_HOME/open-math-skills/bbchallenge/. `simulate` runs
locally and sends nothing.
"""
import email.utils
import hashlib
import html
import http.client
import json
import math
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    import msvcrt

    fcntl = None

API = "https://api.bbchallenge.org"
SITE = "https://bbchallenge.org"
WIKI = "https://wiki.bbchallenge.org"
WIKI_API = WIKI + "/w/api.php"
INDEXES = "https://docs.bbchallenge.org/bb5_decided_indexes/"
AGENT = "open-math-skills/1.0 (busy-beaver-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "open-math-skills" / "bbchallenge"
SPACING = 1.0           # no documented rate limit: one request at a time, a second apart
MAX_AGE = 3600          # reuse an answer for an hour
MAX_BYTES = 20 * 2 ** 20
SEED_SIZE = 88664064    # machines in the seed database, ids 0 to 88,664,063
MAX_STEPS = 100000000
# control and bidirectional-override characters never reach the terminal
CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u2069]")
SEED_CODE = re.compile(r"(?:(?:[01][LR][A-E]|---){2}_){4}(?:[01][LR][A-E]|---){2}")
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# Proved maximum step counts S(n states, m symbols) of halting machines started on a blank tape,
# all verified in Coq/Rocq by Coq-BB5 (https://github.com/ccz181078/Coq-BB5).
PROVED_S = {(2, 2): 6, (3, 2): 21, (4, 2): 107, (5, 2): 47176870, (2, 3): 38, (2, 4): 3932964}

# The decider runs of the challenge's database (2022-2024), with the names, dates, parameters and
# counts that bbchallenge.org shows for them (src/lib/tm_decider.svelte in
# https://github.com/bbchallenge/bbchallenge, Apache-2.0 OR MIT). The counts are the sizes of the
# index files at INDEXES; together they cover all 88,664,064 seed machines.
DECIDERS = {
    "cyclers-run-11c0ef00e9c2-time-1000-space-500-minIndex-0-maxIndex-14322029":
        ("Cyclers", "Cycler", "28 January 2022", "time limit 1,000, space limit 500", 11229238,
         "https://discuss.bbchallenge.org/t/decider-cyclers/"),
    "translated-cyclers-run-8f5b2539279a-time-1000-space-500-minIndex-14322029-maxIndex-88664064":
        ("Translated Cyclers", "Translated cycler", "29 January 2022", "time limit 1,000, space limit 500",
         73857622, "https://discuss.bbchallenge.org/t/decider-translated-cyclers"),
    "translated-cyclers-run-725fd45b37eb-time-10000-space-5000-minIndex-14322029-maxIndex-88664064":
        ("Translated Cyclers", "Translated cycler", "5 March 2022", "time limit 10,000, space limit 5,000",
         1664, "https://discuss.bbchallenge.org/t/decider-translated-cyclers"),
    "translated-cyclers-run-85454189d410-time-10000-space-5000-minIndex-14322029-maxIndex-88664064":
        ("Translated Cyclers", "Translated cycler", "1 April 2022", "time limit 10,000, space limit 5,000",
         1318, "https://discuss.bbchallenge.org/t/decider-translated-cyclers"),
    "FAR-finite-automata-reduction-run-JEB-max-6-DFA-states":
        ("Finite Automata Reduction", "Finite Automata Reduction", "9 April 2022", "at most 6 DFA states",
         503169, "https://discuss.bbchallenge.org/t/decider-finite-automata-reduction/"),
    "translated-cyclers-run-TonyG-time-4000000":
        ("Translated Cyclers", "Translated cycler", "5 October 2022", "time limit 4,000,000", 15,
         "http://discuss.bbchallenge.org/t/decider-translated-cyclers/34/2?u=cosmo"),
    "backward-reasoning-run-7edeea99bc2d-depth-50-minIndex-0-maxIndex-88664064":
        ("Backward Reasoning", "Backward Reasoning", "9 October 2022", "depth 50", 2035598,
         "https://discuss.bbchallenge.org/t/decider-backward-reasoning/"),
    "halting-segment-reproduction-run-2vlymsaql86b-max-distance-to-end-6":
        ("Halting Segment", "Halting Segment", "25 December 2022",
         "segments of odd size up to 13, head in the middle", 1002808,
         "https://discuss.bbchallenge.org/t/decider-halting-segment"),
    "bouncers-run-225d25f379a-steps-250000-macro-steps-50000-formula-limit-20":
        ("Bouncers", "Bouncer", "2 May 2024", "250,000 steps, 50,000 macro steps, formula tape limit 20",
         29799, "https://discuss.bbchallenge.org/t/decider-bouncers/126/25"),
    "coq-BB5-run-solves-remaining-bbchallenge-holdouts":
        ("Coq-BB5", "Coq-BB5", "2 July 2024", "the last holdouts of the database", 2833,
         "https://github.com/ccz181078/Coq-BB5"),
}


class Fail(Exception):
    pass


class RetryLater(Fail):
    pass


def clean(s):
    return " ".join(CONTROL.sub(" ", s or "").split())


def commas(n):
    return "{:,}".format(n)


def s_name(n, m):
    """S(5) for 2 symbols, S(2,4) otherwise, as the wiki writes them."""
    return "S(%d)" % n if m == 2 else "S(%d,%d)" % (n, m)


# ---- machines: the standard text format -----------------------------------------------------

class Machine:
    """A Turing machine in standard text format: rows[state][symbol] is None (undefined, ---) or
    (write, move -1/+1, next state index or -1 for a halting transition)."""

    def __init__(self, rows, letters):
        self.rows, self.letters = rows, letters
        self.n, self.m = len(rows), len(rows[0])

    def text(self, seed=False):
        """The code; with seed=True halting transitions are written --- as in the seed database."""
        out = []
        for i, row in enumerate(self.rows):
            out.append("".join("---" if t is None or (seed and t[2] < 0) else
                               "%d%s%s" % (t[0], "L" if t[1] < 0 else "R", self.letters[i][j])
                               for j, t in enumerate(row)))
        return "_".join(out)

    def table(self):
        head = "     " + "".join("%-5s" % s for s in range(self.m))
        lines = [head.rstrip()]
        codes = self.text().split("_")
        for i, code in enumerate(codes):
            lines.append("  %s  %s" % (LETTERS[i], "  ".join(code[k:k + 3] for k in range(0, len(code), 3))))
        return lines

    def name(self, i, s):
        return "%s%d" % (LETTERS[i], s)


def parse_code(s):
    """A Machine from a code in standard text format, or Fail with the reason."""
    raw = s.strip()
    if not raw:
        raise Fail("empty machine code")
    if not re.fullmatch(r"[0-9A-Za-z_ -]+", raw):
        raise Fail("not a machine code: %r (use digits, L or R, capital letters, --- and _ only, e.g. "
                   "1RB0LD_1LC1RC_1LA0RC_---0LE_0RB1LD)" % s)
    groups = re.split(r"[_ ]+", raw.upper().strip("_ "))
    n = len(groups)
    if n > 25:
        raise Fail("the standard text format allows at most 25 states, not %d" % n)
    width = len(groups[0])
    if width % 3 or not 2 <= width // 3 <= 10 or any(len(g) != width for g in groups):
        raise Fail("not a machine code: %r (every state needs one 3-character transition per symbol, "
                   "2 to 10 symbols, the same number in every state, e.g. 1RB1LB_1LA1RZ)" % s)
    m = width // 3
    rows, letters = [], []
    for i, g in enumerate(groups):
        row, lets = [], []
        for j in range(m):
            t = g[3 * j:3 * j + 3]
            if t == "---":
                row.append(None)
                lets.append("-")
                continue
            if not re.fullmatch(r"[0-9][LR][A-Z]", t):
                raise Fail("transition %s%d of %r is %r: write it as symbol, L or R, state (1RB), or --- "
                           "if undefined" % (LETTERS[i], j, s, t))
            if int(t[0]) >= m:
                raise Fail("transition %s%d writes symbol %s, but the machine has %d symbols (0 to %d)"
                           % (LETTERS[i], j, t[0], m, m - 1))
            nxt = LETTERS.index(t[2])
            row.append((int(t[0]), -1 if t[1] == "L" else 1, nxt if nxt < n else -1))
            lets.append(t[2])
        rows.append(row)
        letters.append(lets)
    return Machine(rows, letters)


def parse_target(s):
    """('id', N) or ('code', Machine) from a command-line argument."""
    t = s.strip()
    t = re.sub(r"^(?:https?://)?(?:www\.)?bbchallenge\.org/", "", t, flags=re.I)
    t = t.split("&", 1)[0]
    if re.fullmatch(r"#?[0-9]+|#?[0-9]{1,3}(?:,[0-9]{3})+", t):
        n = int(t.lstrip("#").replace(",", ""))
        if n >= SEED_SIZE:
            raise Fail("seed database ids run from 0 to 88,664,063, not %s" % commas(n))
        return "id", n
    if re.fullmatch(r"#?[0-9,]+", t):
        raise Fail("not a seed database id: %r (write 7410754 or 7,410,754)" % s)
    return "code", parse_code(t)


def options(args, valued, flags=()):
    """Positional arguments and options; an option given twice is refused."""
    pos, opt = [], {k: None for k in valued}
    opt.update({f: False for f in flags})
    i = 0
    while i < len(args):
        a = args[i]
        if a in valued:
            if i + 1 >= len(args):
                raise Fail("%s takes a value" % a)
            if opt[a] is not None:
                raise Fail("give %s once" % a)
            opt[a] = args[i + 1]
            i += 2
            continue
        if a in flags:
            opt[a] = True
        elif a.startswith("--"):
            raise Fail("unknown option %s (see bbchallenge.py --help)" % a)
        else:
            pos.append(a)
        i += 1
    return pos, opt


def number(o, flag, default, lo, hi):
    v = o.get(flag)
    if v is None:
        return default
    if not re.fullmatch(r"[0-9][0-9_,]*", v.strip()):
        raise Fail("%s takes a whole number, not %r" % (flag, v))
    n = int(v.strip().replace(",", "").replace("_", ""))
    if not lo <= n <= hi:
        raise Fail("%s is %s to %s" % (flag, commas(lo), commas(hi)))
    return n


# ---- network --------------------------------------------------------------------------------

def spaced(do, before=None):
    """Run do() at least SPACING seconds after the end of the previous request of any run of this
    script that uses this cache. Under the lock, a non-None before() is returned instead, so that
    a run that waited for another one can use the answer that one cached."""
    stamp = CACHE / "last-request"

    def mark():
        tmp = stamp.with_name("last-request.%d.tmp" % os.getpid())
        tmp.write_text(repr(time.monotonic()))
        os.replace(tmp, stamp)

    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        lock = open(CACHE / "request.lock", "a+b")
    except OSError as e:
        raise Fail("requests need a writable cache directory: %s" % e) from e
    with lock:
        try:
            if fcntl is not None:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            else:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            if before is not None:
                hit = before()
                if hit is not None:
                    return hit
            now = time.monotonic()
            try:
                last = float(stamp.read_text())
                if not math.isfinite(last):
                    last = now
            except FileNotFoundError:
                last = now - SPACING
            except ValueError:
                last = now
            wait = min(last + SPACING - now, SPACING)
            if wait > 0:
                time.sleep(wait)
                if before is not None:
                    hit = before()
                    if hit is not None:
                        return hit
            mark()
        except OSError as e:
            raise Fail("cannot coordinate requests through the cache: %s" % e) from e
        try:
            return do()
        finally:
            try:
                mark()
            except OSError as e:
                raise Fail("could not record the request in the cache: %s" % e) from e


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None     # a redirect would be a second request outside spaced()


OPENER = urllib.request.build_opener(NoRedirect())


def retry_after(value):
    value = (value or "").strip()
    if value.isdigit():
        return int(value)
    try:
        return max(0, email.utils.parsedate_to_datetime(value).timestamp() - time.time())
    except (ValueError, TypeError, OverflowError, OSError):
        return 0


def detail(body):
    """A short reason from an error body: a JSON error, or the text of an HTML page."""
    try:
        data = json.loads(body.decode("utf-8"))
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                err = err.get("info") or err.get("code")
            if isinstance(err, str) and err.strip():
                return ": " + clean(err)[:300]
    except (UnicodeDecodeError, ValueError):
        pass
    text = clean(re.sub(r"<[^>]*>", " ", body.decode("utf-8", "replace")))
    return (": " + text[:200]) if text else ""


def fetch(url, accept=(200,), tries=3, cached=None):
    """(status, body) of url when the status is in accept; bounded retries for rate limits and
    unavailability, Fail otherwise. If cached() returns an answer once the request lock is held,
    ("cached", that answer) is returned and no request is made."""
    host = urllib.parse.urlsplit(url).netloc

    def do():
        req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
        try:
            response = OPENER.open(req, timeout=60)
        except urllib.error.HTTPError as e:
            with e:
                try:
                    body = e.read(65536)
                except (OSError, http.client.HTTPException):
                    body = b""
                return e.code, body, retry_after(e.headers.get("Retry-After", "") if e.headers else "")
        with response:
            return response.status, response.read(MAX_BYTES + 1), 0

    def before():
        hit = cached() if cached else None
        return None if hit is None else ("cached", hit, 0)

    for i in range(tries):
        delay = 2 * (i + 1)
        try:
            code, body, retry = spaced(do, before)
        except (urllib.error.URLError, http.client.HTTPException, socket.timeout, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise Fail("cannot reach %s: %s (no internet access? simulate works offline)" % (
                    host, getattr(e, "reason", e)))
        else:
            if code == "cached":
                return code, body
            if code in accept:
                if len(body) > MAX_BYTES:
                    raise Fail("the answer from %s is larger than %d MB" % (host, MAX_BYTES >> 20))
                return code, body
            msg = "%s answered HTTP %d%s" % (host, code, detail(body))
            retryable = code in (429, 502, 503, 504)
            if retry > 30 or i == tries - 1 or not retryable:
                if retry:
                    raise RetryLater(msg + ". Retry after at least %d seconds." % math.ceil(retry))
                if code == 500 and host == "api.bbchallenge.org":
                    msg += " (the API answers 500 to inputs it cannot handle; check the id or code)"
                raise Fail(msg)
            delay = max(delay, retry)
        time.sleep(delay)


def cache_file(url):
    return CACHE / "answers" / (hashlib.sha256(url.encode()).hexdigest()[:40] + ".json")


def get_json(url, check, accept=(200,)):
    """(status, data) of a JSON answer that check(status, data) accepts: from the cache if younger
    than MAX_AGE, else from the service. Only accepted answers are cached (temporary file, then
    os.replace); check raises Fail for an error or an unexpected shape."""
    path, host = cache_file(url), urllib.parse.urlsplit(url).netloc

    def from_cache():
        try:
            if time.time() - path.stat().st_mtime < MAX_AGE:
                rec = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(rec, dict) and rec.get("url") == url and rec.get("status") in accept:
                    check(rec["status"], rec.get("data"))
                    return rec["status"], rec["data"]
        except (OSError, ValueError, Fail):
            pass        # missing, stale or damaged: ask again
        return None
    hit = from_cache()
    if hit is not None:
        return hit
    status, body = fetch(url, accept, cached=from_cache)
    if status == "cached":
        return body
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Fail("%s did not answer with JSON (an error or maintenance page?); try again later" % host)
    check(status, data)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps({"url": url, "status": status, "data": data}), encoding="utf-8")
        os.replace(tmp, path)
        for old in path.parent.iterdir():       # drop answers older than a day
            if time.time() - old.stat().st_mtime > 86400:
                old.unlink()
    except OSError:
        pass
    return status, data


# ---- the bbchallenge API --------------------------------------------------------------------

def _shape(ok, what):
    if not ok:
        raise Fail("unexpected answer from api.bbchallenge.org (%s); the API may have changed" % what)


def api_machine(i):
    """{'machine_id', 'machine_code', 'status'} of seed machine i."""
    def check(status, d):
        _shape(isinstance(d, dict) and d.get("machine_id") == i and isinstance(d.get("machine_code"), str)
               and SEED_CODE.fullmatch(d["machine_code"]) and isinstance(d.get("status"), str), "machine")
    return get_json("%s/machine/%d" % (API, i), check)[1]


def api_decider(i):
    """The name of the decided-index file that lists seed machine i, or None."""
    def check(status, d):
        _shape(isinstance(d, dict) and "decider_file" in d and (
            d["decider_file"] is None or isinstance(d["decider_file"], str)
            and re.fullmatch(r"[A-Za-z0-9._-]{1,200}", d["decider_file"])), "decider")
    return get_json("%s/machine/%d/decider" % (API, i), check)[1]["decider_file"]


def api_equivalent(code):
    """(normalized code or None, id or None, status or None, error or None) for a seed-form code."""
    def check(status, d):
        _shape(isinstance(d, dict), "equivalent")
        if status == 400:
            _shape(isinstance(d.get("error"), str), "equivalent error")
            return
        eq, i = d.get("equivalent_machine_code"), d.get("equivalent_machine_id")
        _shape("equivalent_machine_code" in d and (eq is None or isinstance(eq, str) and SEED_CODE.fullmatch(eq)),
               "equivalent code")
        _shape(i is None or isinstance(i, int) and not isinstance(i, bool) and 0 <= i < SEED_SIZE, "equivalent id")
        _shape(i is None or eq is not None and isinstance(d.get("status"), str), "equivalent status")
    status, d = get_json("%s/machine/equivalent/%s" % (API, urllib.parse.quote(code, safe="")), check,
                         accept=(200, 400))
    if status == 400:
        return None, None, None, clean(d["error"])
    return d.get("equivalent_machine_code"), d.get("equivalent_machine_id"), d.get("status"), None


# ---- BusyBeaverWiki (MediaWiki API) ---------------------------------------------------------

def wiki_url(params):
    q = dict(params, format="json", formatversion="2")
    return WIKI_API + "?" + urllib.parse.urlencode(sorted(q.items()), quote_via=urllib.parse.quote)


def wiki_check(inner):
    def check(status, d):
        if isinstance(d, dict) and isinstance(d.get("error"), dict):
            err = d["error"]
            raise Fail("BusyBeaverWiki: %s (%s)" % (clean(str(err.get("info", ""))), clean(str(err.get("code", "")))))
        if not isinstance(d, dict) or not inner(d):
            raise Fail("unexpected answer from wiki.bbchallenge.org; the wiki's API may have changed")
    return check


def page_link(title):
    return WIKI + "/wiki/" + urllib.parse.quote(title.replace(" ", "_"), safe="()_,:'!*-.~/")


def wiki_titles(titles):
    """Pages for up to 50 titles (redirects followed) and the wiki's licence (rightsinfo)."""
    url = wiki_url({"action": "query", "titles": "|".join(titles), "redirects": "1", "prop": "info|revisions",
                    "rvprop": "ids|timestamp", "inprop": "url", "meta": "siteinfo", "siprop": "rightsinfo"})
    ok = lambda d: isinstance(d.get("query"), dict) and isinstance(d["query"].get("pages"), list) and all(
        isinstance(p, dict) and isinstance(p.get("title"), str) for p in d["query"]["pages"])
    q = get_json(url, wiki_check(ok))[1]["query"]
    return q


def licence_line(q):
    r = q.get("rightsinfo") if isinstance(q, dict) else None
    if isinstance(r, dict) and r.get("text"):
        return "%s (%s)" % (clean(r["text"]), clean(r.get("url", "")))
    return "not stated in the wiki's site information; see the page footer"


def resolve(q, title):
    """The page dict for a requested title after normalization and redirects, or None."""
    t = title
    for key in ("normalized", "redirects"):
        for r in q.get(key) or []:
            if isinstance(r, dict) and r.get("from") == t:
                t = r.get("to", t)
    for p in q["pages"]:
        if p.get("title") == t:
            return p
    return None


def wiki_parse(revid):
    url = wiki_url({"action": "parse", "oldid": str(revid), "prop": "text|revid|displaytitle",
                    "disableeditsection": "1", "disablelimitreport": "1", "disabletoc": "1"})
    ok = lambda d: isinstance(d.get("parse"), dict) and isinstance(d["parse"].get("text"), str) \
        and d["parse"].get("revid") == revid
    return get_json(url, wiki_check(ok))[1]["parse"]


def wiki_search(words, what, limit, offset):
    url = wiki_url({"action": "query", "list": "search", "srsearch": words, "srwhat": what,
                    "srlimit": str(limit), "sroffset": str(offset), "srnamespace": "0",
                    "srinfo": "totalhits|suggestion", "srprop": "snippet|size|timestamp|redirecttitle",
                    "meta": "siteinfo", "siprop": "rightsinfo"})
    ok = lambda d: isinstance(d.get("query"), dict) and isinstance(d["query"].get("search"), list) and all(
        isinstance(r, dict) and isinstance(r.get("title"), str) for r in d["query"]["search"])
    return get_json(url, wiki_check(ok))[1]["query"]


# ---- wiki HTML to plain text ----------------------------------------------------------------

VOID = {"br", "img", "hr", "meta", "link", "input", "wbr", "col", "area", "base", "source", "track", "embed",
        "param"}
BLOCKS = {"p", "div", "ul", "ol", "li", "table", "tr", "td", "th", "pre", "dl", "dt", "dd", "blockquote",
          "figure", "figcaption", "center", "section", "caption", "hr", "tbody", "thead", "tfoot",
          "h1", "h2", "h3", "h4", "h5", "h6"}
SKIP_CLASSES = {"mw-editsection", "mw-cite-backlink", "mw-empty-elt", "noprint", "toc"}
SPACED_OPS = {"=", "<", ">", "\u2264", "\u2265", "\u2192", "\u2260", "\u2248", "+", "\u2212", "\u00d7", "\u2208"}
INVISIBLE = re.compile("[\u2061-\u2064\u200b]")
BR = "\ue000"       # a line break (<br>) inside inline text; newlines in the HTML source are spaces


class Node:
    def __init__(self, tag, attrs):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def classes(self):
        return set((self.attrs.get("class") or "").split())


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", [])
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, attrs))

    def handle_endtag(self, tag):
        for k in range(len(self.stack) - 1, 0, -1):
            if self.stack[k].tag == tag:
                del self.stack[k:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def skipped(node):
    return node.tag in ("style", "script", "img", "annotation", "annotation-xml") or node.classes() & SKIP_CLASSES


def mathml(node):
    """MathML written on one line: a^b, a_b, (a/b), sqrt(a)."""
    if isinstance(node, str):
        return INVISIBLE.sub("", node).strip()
    if skipped(node):
        return ""
    kids = [c for c in node.children if not isinstance(c, str) or c.strip()]
    parts = [mathml(c) for c in kids]
    wrap = lambda s: s.strip() if re.fullmatch(r"\s*(?:.|[0-9.,]+)\s*", s) else "(%s)" % " ".join(s.split())
    tag = node.tag
    if tag == "mo":
        s = "".join(parts)
        return " %s " % s if s in SPACED_OPS else s
    if tag in ("msup", "msub") and len(parts) == 2:
        return parts[0] + ("^" if tag == "msup" else "_") + wrap(parts[1])
    if tag in ("msubsup", "munderover") and len(parts) == 3:
        return parts[0] + "_" + wrap(parts[1]) + "^" + wrap(parts[2])
    if tag in ("munder", "mover") and len(parts) == 2:
        return parts[0] + ("_" if tag == "munder" else "^") + wrap(parts[1])
    if tag == "mfrac" and len(parts) == 2:
        return "(%s/%s)" % (wrap(parts[0]), wrap(parts[1]))
    if tag == "msqrt":
        return "sqrt(%s)" % "".join(parts)
    if tag == "mroot" and len(parts) == 2:
        return "root_%s(%s)" % (wrap(parts[1]), parts[0])
    if tag == "mspace":
        return " "
    if tag in ("mtable",):
        return "; ".join(p for p in parts if p)
    if tag in ("mtr", "mlabeledtr"):
        return " ".join(p for p in parts if p)
    return "".join(parts)


class Renderer:
    """Plain text of MediaWiki HTML: headings as '== Title ==', lists with '-' or numbers, table
    rows with cells joined by ' | ', math written linearly, external link targets in references."""

    def __init__(self):
        self.lines, self.headings = [], []

    def emit(self, text, indent=""):
        for piece in text.replace("\n", " ").split(BR):
            s = " ".join(piece.split())
            if s:
                self.lines.append(indent + s)

    def inline(self, node, refs=False):
        if isinstance(node, str):
            return node
        if skipped(node):
            return ""
        tag = node.tag
        if tag == "br":
            return BR
        if tag == "math":
            return " " + " ".join(mathml(node).split()) + " "
        inner = "".join(self.inline(c, refs) for c in node.children)
        if tag == "sup" and "reference" not in node.classes():
            t = " ".join(inner.replace(BR, " ").split())
            return t if re.fullmatch(r"[A-Za-z]*", t) else "^" + (t if len(t) == 1 else "(%s)" % t)
        if tag == "sub":
            t = " ".join(inner.replace(BR, " ").split())
            return "_" + (t if len(t) == 1 else "(%s)" % t)
        if tag == "a" and refs and "external" in node.classes():
            href = node.attrs.get("href") or ""
            t = " ".join(inner.replace(BR, " ").split())
            if href.startswith(("http://", "https://")) and t != href:
                return "%s <%s>" % (t, href)
        if tag in BLOCKS:
            return " " + inner + " "
        return inner

    def has_block(self, node):
        return any(not isinstance(c, str) and not skipped(c) and (c.tag in BLOCKS or self.has_block(c))
                   for c in node.children)

    def block(self, node, indent="", refs=False):
        buf = []

        def flush():
            if buf:
                self.emit("".join(buf), indent)
                del buf[:]
        refs = refs or "references" in node.classes() or "mw-references-wrap" in node.classes()
        for c in node.children:
            display = not isinstance(c, str) and c.tag == "math" and c.attrs.get("display") == "block"
            if isinstance(c, str) or (c.tag not in BLOCKS and not display and not self.has_block(c)):
                buf.append(self.inline(c, refs))
                continue
            if skipped(c):
                continue
            flush()
            tag = c.tag
            if tag == "math":
                self.emit(" ".join(mathml(c).split()), indent + "    ")
            elif re.fullmatch(r"h[1-6]", tag):
                title = " ".join(self.inline(c).replace(BR, " ").split())
                if title:
                    level = int(tag[1])
                    self.headings.append((level, title, len(self.lines)))
                    self.lines.append("%s %s %s" % ("=" * level, title, "=" * level))
            elif tag in ("ul", "ol"):
                self.listing(c, indent, refs)
            elif tag == "dl":
                for d in c.children:
                    if isinstance(d, Node) and d.tag in ("dt", "dd"):
                        self.block(d, indent + ("" if d.tag == "dt" else "  "), refs)
            elif tag == "table":
                self.table(c, indent, refs)
            elif tag == "pre":
                text = "".join(self.inline(x, refs) for x in c.children).replace(BR, "\n")
                for line in text.strip("\n").split("\n"):
                    self.lines.append(indent + "    " + CONTROL.sub(" ", line).rstrip())
            elif tag == "figcaption":
                cap = " ".join(self.inline(c, refs).replace(BR, " ").split())
                if cap:
                    self.lines.append(indent + "[Figure] " + cap)
            elif tag == "hr":
                continue
            else:
                self.block(c, indent, refs)
        flush()

    def listing(self, node, indent, refs):
        k = 0
        for li in node.children:
            if not isinstance(li, Node) or li.tag != "li" or skipped(li):
                continue
            k += 1
            mark = "%d. " % k if node.tag == "ol" else "- "
            start = len(self.lines)
            self.block(li, indent + " " * len(mark), refs)
            if len(self.lines) > start:
                first = self.lines[start]
                self.lines[start] = indent + mark + first[len(indent) + len(mark):]
            else:
                self.lines.append(indent + mark.rstrip())

    def rows(self, table):
        for c in table.children:
            if isinstance(c, Node):
                if c.tag == "tr":
                    yield c
                elif c.tag in ("tbody", "thead", "tfoot"):
                    for r in self.rows(c):
                        yield r

    def table(self, node, indent, refs):
        for c in node.children:
            if isinstance(c, Node) and c.tag == "caption":
                cap = " ".join(self.inline(c, refs).replace(BR, " ").split())
                if cap:
                    self.lines.append(indent + "Table: " + cap)
        for row in self.rows(node):
            cells = [c for c in row.children if isinstance(c, Node) and c.tag in ("td", "th") and not skipped(c)]
            if any(self.has_block(c) and any(isinstance(x, Node) and x.tag == "table" or self.nested_table(x)
                                             for x in c.children) for c in cells):
                for c in cells:         # a layout table: each cell as blocks
                    self.block(c, indent, refs)
                continue
            texts = [" ".join(self.inline(c, refs).replace(BR, " ").split()) for c in cells]
            if any(texts):
                self.lines.append(indent + " | ".join(texts))

    def nested_table(self, node):
        return isinstance(node, Node) and any(isinstance(x, Node) and (x.tag == "table" or self.nested_table(x))
                                              for x in node.children)


def html_to_text(text):
    """(lines, headings[(level, title, line index)]) of MediaWiki HTML; external link targets are
    written in the references only."""
    b = TreeBuilder()
    b.feed(text)
    b.close()
    r = Renderer()
    r.block(b.root)
    # " (bbch)" is the wiki's link from a machine code to bbchallenge.org's simulator
    lines = [re.sub(r" \(bbch\)", "", CONTROL.sub(" ", x)).rstrip() for x in r.lines]
    return lines, r.headings


def numbered(headings):
    """[(number '2.1', level, title, start line)] numbered as MediaWiki numbers sections."""
    out, counters, levels = [], [], []
    for level, title, start in headings:
        while levels and levels[-1] > level:
            levels.pop()
            counters.pop()
        if levels and levels[-1] == level:
            counters[-1] += 1
        else:
            levels.append(level)
            counters.append(1)
        out.append((".".join(str(c) for c in counters), level, title, start))
    return out


# ---- the simulator --------------------------------------------------------------------------

def simulate(machine, limit):
    """Run machine from a blank tape for at most limit steps. A result dict: steps, halted
    ('transition' for a halting transition, 'undefined' for ---, None if still running),
    the transition that halted, ones (non-zero cells), cells visited, state, and the symbol under the head."""
    n, m = machine.n, machine.m
    table = [t for row in machine.rows for t in row]
    chunk = 1 << 16
    tape = bytearray(chunk)
    pos = lo = hi = chunk // 2
    state, steps, used, halted, last = 0, 0, bytearray(n * m), None, None
    while steps < limit:
        idx = state * m + tape[pos]
        t = table[idx]
        if t is None:
            halted, last = "undefined", idx
            break
        used[idx] = 1
        tape[pos] = t[0]
        pos += t[1]
        steps += 1
        if pos < lo:
            lo = pos
            if pos < 0:
                grow = min(len(tape), 1 << 24)
                tape[0:0] = bytes(grow)
                pos += grow
                lo += grow
                hi += grow
        elif pos > hi:
            hi = pos
            if pos >= len(tape):
                tape.extend(bytes(min(len(tape), 1 << 24)))
        if t[2] < 0:
            halted, last = "transition", idx
            break
        state = t[2]
    return {"steps": steps, "halted": halted, "last": last, "ones": len(tape) - tape.count(0),
            "cells": hi - lo + 1, "state": state, "used": used, "under": tape[pos]}


# ---- commands -------------------------------------------------------------------------------

def decider_lines(name):
    if name is None:
        return ["Decider:  none listed for this id (the API found it in no index file)"]
    if name not in DECIDERS:
        return ["Decider:  index file %s (not among the runs this script knows; see %s)" % (name, INDEXES)]
    label, page, date, params, total, link = DECIDERS[name]
    return ["Decider:  %s, run of %s (%s), which settled %s seed machines" % (label, date, params, commas(total)),
            "          index file %s%s" % (INDEXES, name),
            "          %s; wiki page: %s" % (link, page)]


def wiki_line(q, titles):
    for t in titles:
        p = resolve(q, t)
        if p is not None and not p.get("missing") and not p.get("invalid"):
            return "Wiki:     %s  %s  (read it: bbchallenge.py page \"%s\")" % (p["title"], page_link(p["title"]),
                                                                              p["title"])
    return ("Wiki:     no page titled with this code; pages that mention it: bbchallenge.py search %s"
            % titles[0].replace(" ", "_"))


def show_seed(i, given=None, note="", expected=None, require_decided=False):
    d = api_machine(i)
    code = d["machine_code"]
    status = d["status"]
    if expected is not None and code != expected:
        raise Fail("the API returned two different codes for seed machine #%d" % i)
    if require_decided and status != "decided":
        raise Fail("the API did not confirm that trimmed candidate #%d was proved nonhalting" % i)
    print("Machine #%s of the seed database  %s/%d" % (commas(i), SITE, i))
    if given and given != code:
        print("You gave:  %s" % given)
    print("Code:     %s%s" % (code, note))
    for line in parse_code(code).table():
        print("    " + line)
    if status == "decided":
        print("Status:   decided: proved not to halt from the blank tape (the API's \"decided\"; every seed "
              "machine has been decided since 2 July 2024)")
    else:
        print("Status:   %s (as the API reports it)" % clean(status))
    for line in decider_lines(api_decider(i)):
        print(line)
    titles = [code.replace("_", " ")] + ([given.replace("_", " ")] if given and given != code else [])
    try:
        print(wiki_line(wiki_titles(titles), titles))
    except Fail as e:
        print("Wiki:     not checked (%s)" % e)


def show_code(machine):
    given, seed = machine.text(), machine.text(seed=True)
    if (machine.n, machine.m) != (5, 2):
        print("Machine %s: %d states, %d symbols" % (given, machine.n, machine.m))
        for line in machine.table():
            print("    " + line)
        print("Seed database: not applicable (it holds 5-state 2-symbol machines only)")
        try:
            print(wiki_line(wiki_titles([given.replace("_", " ")]), [given.replace("_", " ")]))
        except Fail as e:
            print("Wiki:     not checked (%s)" % e)
        print("Run it:   " + run_hint(machine))
        return
    why_not = None
    if machine.rows[0][0] is None or machine.rows[0][0][2] < 0:
        why_not = "its first transition A0 halts, so it stops at step 1"
    elif machine.rows[0][0][0] == 0:
        why_not = ("its first transition A0 writes 0; the seed database was enumerated from A0 = 1RB (TNF-1RB), "
                   "so it holds no such machine")
    found, expected, note = None, None, ""
    trimmed_match = False
    if why_not is None:
        eq, i, _, err = api_equivalent(seed)
        if err:
            why_not = "the API refused it: %s" % err
        elif eq is None:
            why_not = ("within its first 117 steps it reaches an undefined or halting transition, or visits fewer "
                       "than 5 states; the enumeration settled such machines before the database was built")
        elif i is not None:
            found, expected = i, eq
            if eq != seed:
                note = "  (the stored form: mirror image and state order normalized)"
        else:
            # A proved nonhalter with these transitions undefined can never reach them.
            # The short run only chooses which candidate to look up.
            r = simulate(machine, 100000)
            unused = [k for k, t in enumerate(t for row in machine.rows for t in row)
                      if t is not None and t[2] >= 0 and not r["used"][k]]
            if r["halted"] is None and unused:
                rows = [list(row) for row in machine.rows]
                for k in unused:
                    rows[k // machine.m][k % machine.m] = None
                trimmed = Machine(rows, machine.letters).text(seed=True)
                eq2, i2, status2, _ = api_equivalent(trimmed)
                if i2 is not None and status2 == "decided":
                    found, expected, trimmed_match = i2, eq2, True
                    note = ("  (stored with %s, unused in its first 100,000 steps, as ---; the stored machine "
                            "never reaches them, so both run the same)" % ", ".join(
                                machine.name(k // machine.m, k % machine.m) for k in unused))
                elif i2 is not None:
                    why_not = "trimmed candidate #%d has no confirmed nonhalting proof" % i2
    if found is not None:
        show_seed(found, given, note, expected, require_decided=trimmed_match)
        return
    print("No confirmed seed database match: %s" % given)
    if why_not:
        print("Reason:   %s" % why_not)
    else:
        print("Reason:   the API did not return a matching seed id. The "
              "database lists only the 88,664,064 machines the 2021 enumeration left undecided (over 47,176,870 "
              "steps or 12,289 cells); a machine that halts sooner, or that the enumeration settled or pruned, is "
              "not in it.")
    try:
        print(wiki_line(wiki_titles([given.replace("_", " ")]), [given.replace("_", " ")]))
    except Fail as e:
        print("Wiki:     not checked (%s)" % e)
    print("Run it:   " + run_hint(machine))


def run_hint(machine):
    bound = PROVED_S.get((machine.n, machine.m))
    if bound is not None and bound < MAX_STEPS:
        return "bbchallenge.py simulate %s --steps %d   (past %s = %s: halts by then or never)" % (
            machine.text(), bound + 1, s_name(machine.n, machine.m), commas(bound))
    return "bbchallenge.py simulate %s --steps N" % machine.text()


def cmd_machine(args):
    pos, _ = options(args, [])
    if not pos:
        raise Fail("machine takes seed ids or codes, e.g. bbchallenge.py machine 7410754")
    targets = list(dict.fromkeys((k, v if k == "id" else v.text()) for k, v in (parse_target(a) for a in pos)))
    if len(targets) > 10:
        raise Fail("machine takes at most 10 ids or codes at a time")
    for n, (kind, value) in enumerate(targets):
        if n:
            print("\n" + "-" * 72)
        if kind == "id":
            show_seed(value)
        else:
            show_code(parse_code(value))


def cmd_simulate(args):
    pos, o = options(args, ["--steps"])
    if len(pos) != 1:
        raise Fail("simulate takes one code, e.g. bbchallenge.py simulate 1RB1LB_1LA1RZ --steps 100")
    machine = parse_code(pos[0])
    limit = number(o, "--steps", 1000000, 1, MAX_STEPS)
    started = time.time()
    r = simulate(machine, limit)
    elapsed = time.time() - started
    word = "ones" if machine.m == 2 else "non-zero symbols"
    print("Machine %s: %d states, %d symbols, started on a blank tape in state A" % (
        machine.text(), machine.n, machine.m))
    for line in machine.table():
        print("    " + line)
    if r["halted"] == "transition":
        k = r["last"]
        t = machine.text().split("_")[k // machine.m][3 * (k % machine.m):3 * (k % machine.m) + 3]
        print("Halted after %s steps, the last one the halting transition %s = %s; %s %s left on the tape; the "
              "head visited %s cells." % (commas(r["steps"]), machine.name(k // machine.m, k % machine.m), t,
                                         commas(r["ones"]), word, commas(r["cells"])))
    elif r["halted"] == "undefined":
        k = r["last"]
        extra = 1 if r["under"] == 0 else 0
        print("Halts: after %s steps it reaches the undefined transition %s (---). Read as 1RZ, the usual "
              "convention for scores, it halts after %s steps with %s %s on the tape (%s before that step); the "
              "head visited %s cells." % (commas(r["steps"]), machine.name(k // machine.m, k % machine.m),
                                          commas(r["steps"] + 1), commas(r["ones"] + extra), word,
                                          commas(r["ones"]), commas(r["cells"])))
    else:
        print("Did not halt within %s steps (now in state %s, %s %s on the tape, %s cells visited)." % (
            commas(r["steps"]), LETTERS[r["state"]], commas(r["ones"]), word, commas(r["cells"])))
        bound = PROVED_S.get((machine.n, machine.m))
        if bound is not None and r["steps"] > bound:
            print("It never halts: a %d-state %d-symbol machine that halts from a blank tape does so within "
                  "%s = %s steps (proved, verified in Coq-BB5), and this one ran %s steps." % (
                      machine.n, machine.m, s_name(machine.n, machine.m), commas(bound), commas(r["steps"])))
        elif bound is not None:
            print("This alone says nothing about later steps. %s = %s is proved (Coq-BB5): if it runs more "
                  "than %s steps it never halts; try --steps %d." % (
                      s_name(machine.n, machine.m), commas(bound), commas(bound), bound + 1))
        else:
            print("This alone says nothing about later steps: no maximum is proved for %d states and %d symbols."
                  % (machine.n, machine.m))
    unused = [machine.name(i, s) for i, row in enumerate(machine.rows) for s, t in enumerate(row)
              if not r["used"][i * machine.m + s] and i * machine.m + s != r["last"]]
    if unused:
        print("Transitions not used in this run: %s" % ", ".join(unused))
    print("(%s steps simulated in %.1f s, locally)" % (commas(r["steps"]), elapsed))


def snippet(s, n=240):
    t = re.sub(r"<[^<>]{0,80}>", " ", html.unescape(re.sub(r"<[^>]*>", "", s or "")))
    t = re.sub(r"\{\{TM\|([^|}]*)[^}]*\}\}", r"\1", t)
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"'{2,}", "", t)
    t = clean(t)
    return t if len(t) <= n else t[:n].rstrip() + "..."


def title_label(title):
    try:
        if " " in title.strip() or re.fullmatch(r"[0-9A-Z-]+", title):
            m = parse_code(title)
            return "%s (machine %s)" % (title, m.text())
    except Fail:
        pass
    return title


def cmd_search(args):
    pos, o = options(args, ["--limit", "--offset"])
    words = " ".join(pos).strip()
    if not words:
        raise Fail("search takes words, e.g. bbchallenge.py search antihydra")
    limit = number(o, "--limit", 10, 1, 50)
    offset = number(o, "--offset", 0, 0, 10000)
    titles = wiki_search(words, "title", 10, 0) if offset == 0 else None
    text = wiki_search(words, "text", limit, offset)
    if titles is not None:
        hits = titles["search"]
        tinfo = titles.get("searchinfo") or {}
        ttotal = tinfo.get("totalhits") if isinstance(tinfo.get("totalhits"), int) else len(hits)
        if hits:
            print("Pages whose title contains the words (%s%s):" % (
                len(hits), " of %s" % commas(ttotal) if ttotal > len(hits) else ""))
            for r in hits:
                raw = html.unescape(re.sub(r"<[^>]*>", "", r.get("snippet", "")))
                target = re.match(r"#REDIRECT\s*\[\[([^\]|]+)", raw, re.I)
                print("  %s%s  %s" % (title_label(r["title"]), " -> " + clean(target.group(1)) if target else "",
                                       page_link(r["title"])))
        else:
            print("No page title contains all the words.")
    info = text.get("searchinfo") or {}
    total = info.get("totalhits") if isinstance(info.get("totalhits"), int) else None
    hits = text["search"]
    if not hits:
        if total and offset >= total:
            print("The text search has %d results; --offset must be below %d." % (total, total))
        else:
            print("No page text contains all the words.")
        if info.get("suggestion"):
            print("The wiki suggests: %s" % clean(info["suggestion"]))
    else:
        print("Pages whose text contains the words: %s; %d-%d:" % (
            commas(total) if total is not None else "?", offset + 1, offset + len(hits)))
        for n, r in enumerate(hits, offset + 1):
            sn = snippet(r.get("snippet", ""))
            target = re.match(r"#REDIRECT\s*(.*)", sn, re.I)
            when = (r.get("timestamp") or "")[:10]
            print("%2d. %s%s" % (n, title_label(r["title"]), " -> " + target.group(1) if target else ""))
            print("    %s  (%s bytes, edited %s)" % (page_link(r["title"]), commas(r.get("size") or 0), when or "?"))
            if sn and not target:
                print("    %s" % sn)
        if total is not None and offset + len(hits) < total:
            print("(more: --offset %d)" % (offset + len(hits)))
    print("Snippets are wikitext from BusyBeaverWiki, licence: %s." % licence_line(text))


def wiki_title(words):
    t = " ".join(words.replace("_", " ").split())
    m = re.fullmatch(r"(?i)bb\s*\(?\s*([0-9]+)\s*(?:[,x]\s*([0-9]+))?\s*\)?", t)
    if m:
        n, k = m.group(1), m.group(2)
        return "BB(%s)" % n if k in (None, "2") else "BB(%s,%s)" % (n, k)
    return t


def cmd_page(args):
    pos, o = options(args, ["--section", "--lines"], ["--all"])
    if not pos:
        raise Fail('page takes a title, e.g. bbchallenge.py page "BB(6)"')
    if o["--all"] and o["--lines"] is not None:
        raise Fail("use --lines N or --all, not both")
    title = wiki_title(" ".join(pos))
    if not title:
        raise Fail("empty title")
    if re.search(r"[#<>\[\]|{}]", title) or CONTROL.search(title):
        raise Fail("a wiki title cannot contain # < > [ ] | { } or control characters: %r (for a part of a "
                   "page use --section)" % title)
    cap = None if o["--all"] else number(o, "--lines", 100, 1, 100000)
    q = wiki_titles([title])
    p = resolve(q, title)
    if p is None or p.get("invalid"):
        raise Fail("not a valid wiki title: %r" % title)
    if p.get("missing"):
        raise Fail("BusyBeaverWiki has no page %r; find one with: bbchallenge.py search %s" % (p["title"], title))
    if p.get("special") or p.get("ns", 0) < 0:
        raise Fail("%r is a special page, not an article" % p["title"])
    revs = p.get("revisions")
    if not (isinstance(revs, list) and revs and isinstance(revs[0], dict) and isinstance(revs[0].get("revid"), int)):
        raise Fail("unexpected page information from wiki.bbchallenge.org")
    revid, stamp = revs[0]["revid"], clean(str(revs[0].get("timestamp", "")))
    parsed = wiki_parse(revid)
    lines, heads = html_to_text(parsed["text"])
    sections = numbered(heads)
    name = p["title"]
    print("%s  -  BusyBeaverWiki  %s" % (name, page_link(name)))
    if name != title:
        print("(you asked for %r; the wiki redirects or normalizes it to %r)" % (title, name))
    print("Revision %d of %s; %d lines of text." % (revid, stamp.replace("T", " ").replace("Z", " UTC"), len(lines)))
    bounds = []
    for k, (num, level, t, start) in enumerate(sections):
        end = next((s for _, lv, _, s in sections[k + 1:] if lv <= level), len(lines))
        bounds.append((num, level, t, start, end))
    if bounds:
        print("Sections: " + "; ".join("%s %s (%d)" % (num, t, end - start) for num, _, t, start, end in bounds))
    sel = o["--section"]
    if sel is not None:
        sel = " ".join(sel.split())
        if not sel:
            raise Fail("empty --section")
        match = [b for b in bounds if b[0] == sel] or [b for b in bounds if b[2].lower() == sel.lower()] or \
            [b for b in bounds if sel.lower() in b[2].lower()]
        if not match:
            raise Fail("no section %r; the sections are listed above (by number or name)" % sel)
        if len(match) > 1:
            raise Fail("%r matches several sections: %s; give its number" % (
                sel, "; ".join("%s %s" % (b[0], b[2]) for b in match)))
        _, _, _, start, end = match[0]
    else:
        start, end = 0, len(lines)
    body = lines[start:end]
    shown = body if cap is None else body[:cap]
    print("")
    for line in shown:
        print(line)
    if len(shown) < len(body):
        print("\n(lines %d-%d shown of %s; --lines N, --section NAME or --all for more)" % (
            start + 1, start + len(shown), "this section's lines %d-%d" % (start + 1, end) if sel
            else "%d" % len(lines)))
    history = urllib.parse.quote(name.replace(" ", "_"), safe="()_,:'!*-.~/")
    print("\nSource: \"%s\", BusyBeaverWiki, revision %d (%s), %s/w/index.php?oldid=%d. Text by "
          "BusyBeaverWiki contributors (%s/w/index.php?title=%s&action=history), licence: %s. "
          "Converted to plain text: tables flattened, math written on one line, images left out." % (
              name, revid, stamp[:10], WIKI, revid, WIKI, history, licence_line(q)))


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if argv in (["-h"], ["--help"], ["help"]):
        print(__doc__)
        return 0
    cmds = {"machine": cmd_machine, "simulate": cmd_simulate, "search": cmd_search, "page": cmd_page}
    if not argv or argv[0] not in cmds:
        print(__doc__)
        return 2
    cmds[argv[0]](argv[1:])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("bbchallenge.py: %s" % e, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
