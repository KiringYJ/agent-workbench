#!/usr/bin/env python3
# Modified for Agent Workbench: use native file locking on Windows as well as POSIX.
"""Find problems in the TPTP problem library for automated theorem proving (ATP), print them
verbatim, save them with the axiom files they include for a local prover, and list the TSTP
solutions of ATP systems. Standard library only.

    tptp.py search [WORD ...] [--domain D,...] [--form F,...] [--status S,...] [--rating LO-HI]
                   [--spc C_C] [--all]
                              problems whose title or known name has every WORD (at the start of
                              a word) and which pass every filter; first 30 unless --all
    tptp.py show NAME [--header | --formulae] [--all]
                              a problem (PUZ001+1) or an axiom file (Axioms/SET001-0.ax),
                              verbatim; --header or --formulae prints only that part; first 200
                              lines unless --all
    tptp.py get NAME ... --dir DIR
                              save up to 20 problems verbatim with every axiom file they include,
                              as DIR/Problems/DDD/NAME.p and DIR/Axioms/..., for E or Vampire
    tptp.py solutions NAME    the TSTP solution files of a problem: system, version, SZS result,
                              output
    tptp.py domains           the domains with their problem counts

D is a domain (GRP, SET, ...). F is THF, TFF, FOF or CNF, or a finer form from the SPC (TH0,
TH1, TF0, TF1, TX0, TX1, NX0, NH0, DH0, DH1, ...). S is an SZS status, short or long (THM or
Theorem, UNS, SAT, CSA, CAX, UNK, OPN, ...). LO-HI is an inclusive rating range (0.5-1, 0.5-)
or one value. --spc C_C keeps problems whose Specialist Problem Class has every component
(RFO_PEQ, EPR, UEQ, ARI). Several values of --domain, --form or --status are separated by
commas and mean "any of these".

Files are read from the TPTP's web viewer (seetptp.tptp.org/file/). search and domains use an
index built from the TPTP documents there and one whole-library TPTP2T query
(tptp.org/cgi-bin/TPTP2TFormReply), checked against the TPTP's own counts and cached per
release; the release is checked at most once a day. Nothing is sent to SystemOnTPTP.
"""
import email.utils
import gzip
import html
import http.client
import json
import os
import re
import shlex
import socket
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    import msvcrt

    fcntl = None

SEE = "https://seetptp.tptp.org"
TPTP2T = "https://tptp.org/cgi-bin/TPTP2TFormReply"
HOME = "https://tptp.tptp.org/"
AGENT = "open-math-skills/1.0 (tptp-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "open-math-skills" / "tptp"
INDEX_VERSION = 1
GAP = 1.0                     # seconds between requests in one run
TIMEOUT = 60
MAX_BYTES = 64 * 2 ** 20      # the viewer refuses large files (12.6 MB is refused); TPTP2T's table is 8 MB
SHOW_LINES, SEARCH_SHOWN, MAX_GET, MAX_FILES = 200, 30, 20, 300
DAY = 86400

PROBLEM = re.compile(r"[A-Z]{3}[0-9]{3}[-+^=_][1-9][0-9]*(?:\.[0-9]{3})*")    # the TPTP manual's
AXIOM = re.compile(r"Axioms/(?:[A-Z]{3}[0-9]{3}/)?[A-Z]{3}[0-9]{3}[-+^=_][0-9]+\.ax")
FORMS = ("THF", "TFF", "FOF", "CNF")
STATUS = {"THM": "Theorem", "CAX": "ContradictoryAxioms", "FTH": "FiniteTheorem",
          "CSA": "CounterSatisfiable", "SAT": "Satisfiable", "UNS": "Unsatisfiable",
          "FSA": "FinitelySatisfiable", "FUN": "FinitelyUnsatisfiable", "UNK": "Unknown",
          "OPN": "Open"}
RESULTS = dict(STATUS, TMO="Timeout", GUP="GaveUp", ERR="Error", IAP="Inappropriate",
               MMO="MemoryOut", RSO="ResourceOut", INC="Incomplete", NOS="NoSuccess", SUC="Success")
OUTPUTS = {"Prf": "Proof", "Ref": "Refutation", "CRf": "CNFRefutation", "Mod": "Model",
           "FMo": "FiniteModel", "Sat": "Saturation", "Ass": "Assurance", "Non": "None",
           "Sol": "Solution"}
CNF_STATUS = ("UNS", "SAT", "UNK", "OPN", "FSA", "FUN")


class Fail(Exception):
    pass


class TooLarge(Fail):
    pass


# ---------------------------------------------------------------- network

_last = [0.0]


def retry_after(value):
    value = (value or "").strip()
    if value.isdigit():
        return int(value)
    try:
        return max(0, email.utils.parsedate_to_datetime(value).timestamp() - time.time())
    except (ValueError, TypeError, OverflowError, OSError):
        return 0


def fetch(url, data=None, ok=(200,), tries=3, timeout=TIMEOUT):
    """(HTTP status, text) for a status in OK. Retries 429 and 5xx a bounded number of times and
    reports a Retry-After of more than 30 seconds instead of waiting."""
    host = urllib.parse.urlsplit(url).netloc
    for i in range(tries):
        wait = _last[0] + GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        delay = 2 * (i + 1)
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": AGENT, "Accept-Encoding": "gzip"})
            try:
                response = urllib.request.urlopen(req, timeout=timeout)
            except urllib.error.HTTPError as e:
                response = e
            with response:
                code = response.code if isinstance(response, urllib.error.HTTPError) else response.status
                if code in ok:
                    raw = response.read(MAX_BYTES + 1)
                    if len(raw) > MAX_BYTES:
                        raise Fail("%s sent more than %d MB for %s" % (host, MAX_BYTES >> 20, url))
                    if (response.headers.get("Content-Encoding") or "").lower() == "gzip":
                        try:
                            raw = gzip.decompress(raw)
                        except (OSError, EOFError, zlib.error):
                            raise Fail("the answer from %s was cut off or damaged; try again" % host)
                    charset = response.headers.get_content_charset() or "utf-8"
                    return code, raw.decode(charset, "replace")
                retry = retry_after(response.headers.get("Retry-After") if response.headers else "")
                message = "HTTP %s from %s for %s" % (code, host, url)
                if retry > 30 or retry and i == tries - 1:
                    raise Fail(message + "; the server asks to wait at least %d seconds" % retry)
                if code not in (429, 500, 502, 503, 504) or i == tries - 1:
                    raise Fail(message + ("; the server is busy: wait a few minutes" if code in (429, 503) else ""))
                delay = max(delay, retry)
        except (urllib.error.URLError, http.client.HTTPException, socket.timeout, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise Fail("cannot reach %s: %s" % (host, getattr(e, "reason", e)))
        time.sleep(delay)


def see_url(path):
    """The viewer's URL for PATH below TPTPWorld/ (TPTP/Problems/PUZ/PUZ001+1.p)."""
    return "%s/file/TPTPWorld/%s" % (SEE, urllib.parse.quote(path, safe="/"))


ANCHOR = re.compile(r"<a\s[^<>]*>|</a>")
ENTITY = re.compile(r"&(?!(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#[xX][0-9A-Fa-f]+);)")


def page_text(page, filename):
    """The verbatim text of FILENAME from the viewer's page: its one <pre> block without the
    links the viewer adds, with the HTML escapes undone. Any other markup is refused."""
    h1 = re.search(r"<h1>(.*?)</h1>", page, re.S)
    if not h1 or html.unescape(h1.group(1)).strip() != filename:
        raise Fail("the TPTP viewer did not return %s (maintenance or a changed page?); try again later" % filename)
    big = re.search(r'class="note">\s*This file is too large to display here \(([^()<]*)\)', page)
    if big:
        raise TooLarge("%s is too large for the TPTP web viewer (%s), and robots.txt keeps scripts away from its "
                       "/download/ links. It is in the full TPTP distribution (about 0.9 GB for v10.0.0, linked from "
                       "%s); download that only if the person agrees" % (filename, big.group(1), HOME))
    blocks = re.findall(r"<pre>(.*?)</pre>", page, re.S)
    if len(blocks) != 1:
        raise Fail("the TPTP viewer's page for %s has an unexpected form" % filename)
    body = ANCHOR.sub("", blocks[0])
    if "<" in body or ">" in body or ENTITY.search(body):
        raise Fail("the TPTP viewer's page for %s holds markup other than links; it cannot be read verbatim" % filename)
    return html.unescape(body)


def file_text(path):
    """The verbatim text of TPTPWorld/PATH from the viewer."""
    name = path.rsplit("/", 1)[-1]
    code, page = fetch(see_url(path), ok=(200, 404))
    if code == 404:
        raise Fail("the TPTP has no file %s (the viewer answered 'File not found')" % path.split("/", 1)[-1])
    return page_text(page, name)


# ---------------------------------------------------------------- names

def target(name):
    """The path below TPTPWorld/ of a problem (PUZ001+1, PUZ001+1.p, Problems/PUZ/PUZ001+1.p, a
    viewer URL) or an axiom file (Axioms/SET001-0.ax, SET001-0.ax)."""
    s = urllib.parse.unquote(name.strip())
    s = re.sub(r"^(?:https?://)?seetptp\.tptp\.org/file/TPTPWorld/", "", s)
    s = re.sub(r"^TPTP/", "", s)
    if s.endswith(".ax"):
        s = s if s.startswith("Axioms/") else "Axioms/" + s
        if not AXIOM.fullmatch(s):
            raise Fail("not a TPTP axiom file: %r (such as Axioms/SET001-0.ax or Axioms/SET007/SET007+0.ax)" % name)
        return "TPTP/" + s
    name = problem_name(name)
    return "TPTP/Problems/%s/%s.p" % (name[:3], name)


def problem_name(name):
    s = urllib.parse.unquote(name.strip())
    s = re.sub(r"^(?:https?://)?seetptp\.tptp\.org/file/TPTPWorld/", "", s)
    s = re.sub(r"^(?:TPTP/)?Problems/[A-Za-z]{3}/", "", s)
    s = s[:-2] if s.endswith(".p") else s
    s = s[:3].upper() + s[3:]
    if not PROBLEM.fullmatch(s):
        raise Fail("not a TPTP problem name: %r (domain, number, form sign, version: PUZ001+1, GRP001-1, "
                   "SET014^4, ARI001_1, SYN001-1.005)" % name)
    return s


TOKEN = re.compile(r"""%[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|[A-Za-z0-9_$]+|\S""", re.S)


def includes(text):
    """The files named by top-level include directives, in order."""
    tokens = (m.group() for m in TOKEN.finditer(text) if not m.group().startswith(("%", "/*")))
    names = []
    start, depth = True, 0
    for token in tokens:
        if start and token == "include":
            opening, path = next(tokens, ""), next(tokens, "")
            if opening != "(" or len(path) < 2 or not (path.startswith("'") and path.endswith("'")):
                raise Fail("malformed TPTP include directive")
            names.append(path[1:-1])
            start, depth = False, 1
        else:
            depth += (token == "(") - (token == ")")
            start = depth == 0 and token == "."
    return names


def split_header(text):
    """(header lines, the other lines): the header runs to its closing %---- line."""
    lines = lines_of(text)
    marks = [i for i, line in enumerate(lines[:400]) if re.fullmatch(r"%-{20,}\s*", line)]
    if len(marks) < 2 or marks[0] != 0:
        return None, lines
    return lines[:marks[1] + 1], lines[marks[1] + 1:]


def lines_of(text):
    lines = text.split("\n")
    return lines[:-1] if lines and lines[-1] == "" else lines


def release_of(text):
    m = re.search(r"^% File\s*:\s*\S+\s*:\s*TPTP (v[0-9.]*[0-9])", text[:2000], re.M)
    return m.group(1) if m else None


# ---------------------------------------------------------------- the index

def parse_readme(text):
    m = re.match(r"\s*TPTP-(v[0-9]+(?:\.[0-9]+)+) ReadMe", text)
    if not m:
        raise Fail("the TPTP ReadMe does not start with its release line")
    return m.group(1)


def parse_synopsis(text):
    m = re.search(r"^Problems\s+([0-9]+)\s*:", text, re.M)
    if not m:
        raise Fail("the TPTP OverallSynopsis has no problem count")
    return int(m.group(1))


def parse_problem_list(text):
    """(domains: code -> [name, problems, abstract, cnf, fof, tff, thf],
        abstract: DDDNNN -> [cnf, fof, tff, thf, title])"""
    domains, abstract, cur = {}, {}, None
    for line in text.split("\n"):
        m = re.fullmatch(r"Domain ([A-Z]{3}) = (.+?)\s*", line)
        if m:
            cur = m.group(1)
            domains[cur] = [m.group(2)]
            continue
        m = re.fullmatch(r"([0-9]+) problems \(([0-9]+) abstract\), ([0-9]+) CNF, ([0-9]+) FOF, ([0-9]+) TFF, "
                         r"([0-9]+) THF\s*", line)
        if m and cur and len(domains[cur]) == 1:
            domains[cur] += [int(x) for x in m.groups()]
            continue
        m = re.fullmatch(r"([A-Z]{3}[0-9]{3}) \(\s*-\s*([0-9]+)\s*\+\s*([0-9]+)\s*_\s*([0-9]+)\s*\^\s*([0-9]+)\)"
                         r" ?(.*?)\s*", line)
        if m:
            abstract[m.group(1)] = [int(x) for x in m.groups()[1:5]] + [m.group(6)]
    if not domains or any(len(v) != 7 for v in domains.values()) or not abstract:
        raise Fail("the TPTP ProblemList has an unexpected form")
    return domains, abstract


def parse_reverse_index(text):
    """problem -> ["known name [source]", ...]"""
    known = {}
    for line in text.split("\n"):
        left, sep, file = line.rpartition(" : ")
        m = re.fullmatch(r"(.*\S)\s+\[([^\[\]]*)\]\s*", left)
        if sep and m and file.strip().endswith(".p"):
            known.setdefault(file.strip()[:-2], []).append("%s [%s]" % (m.group(1), m.group(2)))
    if not known:
        raise Fail("the TPTP ReverseIndex has an unexpected form")
    return known


ROW = re.compile(r'<A HREF="https://seetptp\.tptp\.org/file/TPTPWorld/TPTP/Problems/([A-Z]{3})/([^"]+)\.p">'
                 r"([^<]+)</A>(.*)")


def parse_tptp2t(page):
    """[[name, form, status, rating, spc, formulae], ...] from TPTP2T's answer to the whole-library
    problem query, checked against its own final count."""
    echo = re.search(r"<HR>\s*(tptp2T[^<]*?)\s*<HR>", page)
    if not echo or echo.group(1).split() != ["tptp2T", "-q2", "-pp"]:
        raise Fail("TPTP2T did not answer the whole-library query (maintenance or a changed form?)")
    pre = re.search(r"<PRE>(.*?)</PRE>", page, re.S | re.I)
    if not pre:
        raise Fail("TPTP2T's answer has no table")
    lines = pre.group(1).split("\n")
    head = next((line.split() for line in lines if line.startswith("%Problem")), None)
    if not head or head[:6] != ["%Problem", "Frm", "SZS", "Rtng", "SPC", "FmlCls"]:
        raise Fail("TPTP2T's table has unexpected columns")
    rows, seen = [], set()
    for line in lines:
        m = ROW.fullmatch(line.rstrip())
        if not m:
            if line.strip() and not line.startswith("%"):
                raise Fail("TPTP2T's table has an unexpected line: %r" % line[:80])
            continue
        domain, file, name, rest = m.group(1), urllib.parse.unquote(m.group(2)), html.unescape(m.group(3)), m.group(4)
        cols = rest.split()
        if (file != name or not PROBLEM.fullmatch(name) or name[:3] != domain or name in seen or len(cols) < 5
                or cols[0] not in FORMS or not re.fullmatch(r"[A-Z]{3}", cols[1])
                or not re.fullmatch(r"[01]\.[0-9]{2}|\?", cols[2]) or not re.fullmatch(r"[A-Z0-9]+(?:_[A-Z0-9]+)*", cols[3])):
            raise Fail("TPTP2T's table has an unexpected row: %r" % line[:120])
        seen.add(name)
        rows.append([name, cols[0], cols[1], cols[2], cols[3], int(cols[4]) if cols[4].isdigit() else None])
    final = re.search(r"^% ([0-9]+) problems and [0-9]+ solutions found", pre.group(1), re.M)
    if not final or int(final.group(1)) != len(rows):
        raise Fail("TPTP2T's table is incomplete (%d rows%s)" % (
            len(rows), ", it reports %s" % final.group(1) if final else " and no final count"))
    return rows


def verify(rows, total, domains, abstract):
    """The reason the TPTP2T table disagrees with the TPTP's documents, or None."""
    if len(rows) != total:
        return "TPTP2T lists %d problems, the OverallSynopsis %d" % (len(rows), total)
    if sum(d[1] for d in domains.values()) != total:
        return "the ProblemList's domains add up to %d problems, not %d" % (sum(d[1] for d in domains.values()), total)
    sign = {"-": "CNF", "+": "FOF", "_": "TFF", "=": "TFF", "^": "THF"}
    odd = [r[0] for r in rows if sign[r[0][6]] != r[1]]
    if odd:
        return "the name of %s does not fit its form %s" % (odd[0], [r[1] for r in rows if r[0] == odd[0]][0])
    per = {}
    for name, form, *_ in rows:
        c = per.setdefault(name[:6], [0, 0, 0, 0])
        c[("CNF", "FOF", "TFF", "THF").index(form)] += 1
    for a in set(per) | set(abstract):
        if per.get(a, [0, 0, 0, 0]) != abstract.get(a, [0, 0, 0, 0, ""])[:4]:
            return "abstract problem %s has %s CNF/FOF/TFF/THF problems in TPTP2T but %s in the ProblemList" % (
                a, per.get(a, [0] * 4), abstract.get(a, [0] * 4)[:4])
    return None


def build(release):
    """(index, None) when verified, or (index, reason) when the sources disagree."""
    synopsis = parse_synopsis(file_text("TPTP/Documents/OverallSynopsis"))
    domains, abstract = parse_problem_list(file_text("TPTP/Documents/ProblemList"))
    known = parse_reverse_index(file_text("TPTP/Documents/ReverseIndex"))
    body = urllib.parse.urlencode([("PrintFlag1", "-pp"), ("OutputMode1", "List"), ("QuietnessOption1", "-q2")])
    rows = parse_tptp2t(fetch(TPTP2T, data=body.encode(), tries=1, timeout=180)[1])
    names = {r[0] for r in rows}
    index = {"version": INDEX_VERSION, "release": release, "built": time.strftime("%Y-%m-%d", time.gmtime()),
             "problems": rows, "titles": {a: v[4] for a, v in abstract.items()},
             "known": {n: v for n, v in known.items() if n in names}, "domains": domains}
    return index, verify(rows, synopsis, domains, abstract)


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)   # never leave a half-written file for another process to read
    finally:
        if tmp.exists():
            tmp.unlink()


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None


def good_index(index):
    """INDEX when it has the shape this script writes, else None."""
    try:
        ok = (index["version"] == INDEX_VERSION and re.fullmatch(r"v[0-9.]+", index["release"])
              and isinstance(index["built"], str) and index["problems"]
              and all(isinstance(r, list) and len(r) == 6 and all(isinstance(x, str) for x in r[:5])
                      and PROBLEM.fullmatch(r[0]) and r[1] in FORMS and re.fullmatch(r"[01]\.[0-9]{2}|\?", r[3])
                      and (r[5] is None or type(r[5]) is int) for r in index["problems"])
              and all(isinstance(t, str) for t in index["titles"].values())
              and all(isinstance(v, list) and all(isinstance(k, str) for k in v) for v in index["known"].values())
              and index["domains"] and all(isinstance(v, list) and len(v) == 7 and isinstance(v[0], str)
                                           and all(type(n) is int for n in v[1:]) for v in index["domains"].values()))
        return index if ok else None
    except (KeyError, TypeError, AttributeError):
        return None


def note(msg):
    print("tptp.py: " + msg, file=sys.stderr)


def load_index(refresh_after=DAY):
    """The cached index, refreshed when the TPTP has a new release (checked once a day)."""
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        with (CACHE / "refresh.lock").open("a+b") as lock:
            if fcntl is not None:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            else:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            return load_locked(refresh_after)
    except OSError as e:
        index = cached_index()
        message = "cannot refresh the index in %s (%s)" % (CACHE, e)
        if not index:
            raise Fail(message) from e
        note("%s. Using the cached index of TPTP %s built %s." % (message, index["release"], index["built"]))
        return index


def load_locked(refresh_after):
    index = cached_index()
    state_path = CACHE / "state.json"
    state = read_json(state_path)
    state = state if isinstance(state, dict) else {}
    checked, now = state.get("checked"), time.time()
    if type(checked) in (int, float) and now - refresh_after < checked <= now:
        error = state.get("error")
        if error and not index:
            retry = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(checked + refresh_after))
            raise Fail("the last index build failed (%s). The next attempt is after %s." % (error, retry))
        if index:
            if error:
                note("the last release check failed (%s). Using the index of TPTP %s built %s."
                     % (error, index["release"], index["built"]))
            return index
    try:
        release = parse_readme(file_text("TPTP/Documents/ReadMe"))
        if not index or index["release"] != release:
            write_atomic(state_path, json.dumps({"checked": now, "error": "the index build did not finish"}))
            new, problem = build(release)
            if problem:
                raise Fail("the index of TPTP %s does not check out (%s)" % (release, problem))
            write_atomic(CACHE / "index.json", json.dumps(new, separators=(",", ":")))
            index = new
    except Fail as e:
        write_atomic(state_path, json.dumps({"checked": now, "error": str(e)}))
        if not index:
            raise Fail("could not build the TPTP index: %s" % e) from e
        note("%s. Using the cached index of TPTP %s built %s." % (e, index["release"], index["built"]))
        return index
    write_atomic(state_path, json.dumps({"checked": now}))
    return index


def cached_index():
    """The cached index without any network access, or None."""
    return good_index(read_json(CACHE / "index.json"))


# ---------------------------------------------------------------- search

def fold(s):
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def values(text, what):
    out = [v.strip() for v in text.split(",")]
    if not text.strip() or any(not v for v in out):
        raise Fail("--%s takes one value or several separated by commas" % what)
    if len(set(out)) != len(out):
        raise Fail("--%s names a value twice" % what)
    return out


def number_range(text, what):
    """(lo, hi) from LO-HI, LO- or one value; hi None when open."""
    num = r"[0-9]+(?:\.[0-9]+)?|\.[0-9]+"
    m = re.fullmatch(r"\s*(%s)\s*(?:(-)\s*(%s)?)?\s*" % (num, num), text)
    if not m:
        raise Fail("--%s takes LO-HI, LO- or one value, with ASCII digits (0.5-1)" % what)
    lo = float(m.group(1))
    hi = float(m.group(3)) if m.group(3) else (None if m.group(2) else lo)
    if hi is not None and hi < lo:
        raise Fail("--%s %s is a reversed range" % (what, text.strip()))
    if lo > 1 or hi is not None and hi > 1:
        raise Fail("ratings lie between 0 and 1")
    return lo, hi


def status_code(s):
    for code, long in STATUS.items():
        if s.upper() == code or s.lower() == long.lower():
            return code
    raise Fail("unknown status %r; one of %s" % (s, ", ".join("%s (%s)" % kv for kv in STATUS.items())))


def search(words, opts, every=False):
    terms = [fold(w).strip() for w in words]
    if any(not t for t in terms):
        raise Fail("an empty word; give words such as: tptp.py search steamroller")
    if len(set(terms)) != len(terms):
        raise Fail("a word is given twice")
    index = load_index()
    rows = index["problems"]
    spcs = {c for r in rows for c in r[4].split("_")}
    domains = forms = statuses = spc = rating = None
    if "domain" in opts:
        domains = [d.upper() for d in values(opts["domain"], "domain")]
        unknown = [d for d in domains if d not in index["domains"]]
        if unknown:
            raise Fail("unknown domain %s; tptp.py domains lists the %d domains" % (unknown[0], len(index["domains"])))
    if "form" in opts:
        forms = [f.upper() for f in values(opts["form"], "form")]
        fine = sorted({r[4].split("_")[0] for r in rows} - set(FORMS))
        for f in forms:
            if f not in FORMS and f not in fine:
                raise Fail("unknown form %s; one of %s, or from the SPC: %s" % (f, " ".join(FORMS), " ".join(fine)))
    if "status" in opts:
        statuses = [status_code(s) for s in values(opts["status"], "status")]
        if len(set(statuses)) != len(statuses):
            raise Fail("--status names a status twice")
        if forms and all(f == "CNF" for f in forms) and not any(s in CNF_STATUS for s in statuses):
            raise Fail("CNF problems have no conjecture: their status is Unsatisfiable, Satisfiable, Unknown or Open")
    if "spc" in opts:
        spc = opts["spc"].strip().upper().split("_")
        if not all(spc):
            raise Fail("--spc takes SPC components joined by _, such as RFO_PEQ")
        bad = [c for c in spc if c not in spcs]
        if bad:
            raise Fail("unknown SPC component %s; known: %s" % (bad[0], " ".join(sorted(spcs))))
    if "rating" in opts:
        rating = number_range(opts["rating"], "rating")
    pats = [re.compile((r"(?<![a-z0-9])" if t[0].isalnum() else "") + re.escape(t)) for t in terms]
    hits, unrated = [], 0
    for r in rows:
        name, form, status, rate, cls, size = r
        if domains and name[:3] not in domains or statuses and status not in statuses:
            continue
        if forms and form not in forms and (cls.split("_")[0] in FORMS or cls.split("_")[0] not in forms):
            continue   # THF TFF FOF CNF name the file's form, TH0 TF1 ... the SPC's
        if spc and not set(spc) <= set(cls.split("_")):
            continue
        names = []
        if pats:
            title = fold(index["titles"].get(name[:6], ""))
            known = index["known"].get(name, [])
            if not all(p.search(title) or any(p.search(fold(k)) for k in known) for p in pats):
                continue
            names = [k for k in known if any(p.search(fold(k)) for p in pats)]
        if rating:
            if rate == "?":
                unrated += 1
                continue
            if float(rate) < rating[0] or rating[1] is not None and float(rate) > rating[1]:
                continue
        hits.append((r, names))
    what = []
    if words:
        what.append("words " + " ".join(words))
    for key in ("domain", "form", "status", "rating", "spc"):
        if key in opts:
            what.append("%s %s" % (key, opts[key]))
    left_out = "; %d unrated problems left out by --rating" % unrated if unrated else ""
    if not hits:
        print("No TPTP %s problem matches (%s)%s. %s" % (
            index["release"], "; ".join(what), left_out,
            "Words match the one-line title of the abstract problem and the problem's known names, at the start "
            "of a word; try fewer or other words." if words else "Try wider filters."))
        return
    print("TPTP %s: %d of its %d problems match (%s)%s." % (
        index["release"], len(hits), len(rows), "; ".join(what) or "no filter", left_out))
    for r, names in hits if every else hits[:SEARCH_SHOWN]:
        name, form, status, rate, cls, size = r
        line = "%-14s %s %s %4s  %-24s %8s  %s" % (name, form, status, rate, cls, "-" if size is None else size,
                                                  index["titles"].get(name[:6], ""))
        print(line.rstrip())
        if names:
            print("               known as " + "; ".join(names[:3]) + (" (and %d more)" % (len(names) - 3) if len(names) > 3 else ""))
    if len(hits) > SEARCH_SHOWN and not every:
        print("(first %d of %d shown; --all lists them, or narrow with more words or filters)" % (SEARCH_SHOWN, len(hits)))
    print("(columns: problem, form, SZS status, rating in %s (0.00 all state-of-the-art systems solve it, 1.00 none "
          "does, ? unrated), SPC, formulae, title; index built %s)" % (index["release"], index["built"]))


def domains_cmd():
    index = load_index()
    print("TPTP %s: %d domains" % (index["release"], len(index["domains"])))
    print("%-4s %-36s %8s %8s %6s %6s %6s %6s" % ("", "domain", "problems", "abstract", "CNF", "FOF", "TFF", "THF"))
    for code, (name, problems, abstract, cnf, fof, tff, thf) in sorted(index["domains"].items()):
        print("%-4s %-36s %8d %8d %6d %6d %6d %6d" % (code, name[:36], problems, abstract, cnf, fof, tff, thf))
    print("(from the TPTP ProblemList; a problem is one file, an abstract problem DDDNNN groups its versions)")


# ---------------------------------------------------------------- files

def show(name, part=None, every=False):
    path = target(name)
    filename = path.rsplit("/", 1)[-1]
    try:
        text = file_text(path)
    except Fail as e:
        if "File not found" not in str(e):
            raise
        if path.endswith(".p"):
            raise Fail(str(e) + close(problem_name(name)))
        folder = "TPTP/Axioms/%s/%s" % (filename[:6], filename)
        if path != "TPTP/Axioms/" + filename or not AXIOM.fullmatch(folder[5:]):
            raise
        try:   # SET007+0.ax lives in Axioms/SET007/
            text, path = file_text(folder), folder
        except Fail as e2:
            if "File not found" not in str(e2):
                raise
            raise Fail("%s, nor %s" % (e, folder[5:]))
    header, rest = split_header(text)
    if part and header is None:
        raise Fail("%s has no standard header block, so --%s does not apply" % (filename, part))
    total = len(lines_of(text))
    lines = header if part == "header" else rest if part == "formulae" else lines_of(text)
    first = len(header) + 1 if part == "formulae" else 1
    release = release_of(text)
    what = {"header": "its header only", "formulae": "without its header"}.get(part, "")
    print("==> %s (TPTP %s, verbatim%s) %s" % (filename, release or "release not stated", ", " + what if what else "",
                                              see_url(path)))
    shown = lines if every else lines[:SHOW_LINES]
    for line in shown:
        print(line)
    span = "lines %d-%d of %d" % (first, first + len(shown) - 1, total) if shown else "no lines of %d" % total
    if len(shown) < len(lines):
        print("<== %s shown: --all prints the %d lines%s" % (
            span, len(lines), "" if path.endswith(".ax") else ", or save the file with: tptp.py get %s --dir DIR"
            % problem_name(name)))
    else:
        print("<== %s (%s)" % (filename, span))
    inc = includes(text)
    if inc and part != "header":
        print("It includes %s: tptp.py show FILE prints one, tptp.py get saves them all." % ", ".join(inc))
    elif part != "header" and path.endswith(".p"):
        print("It includes no axiom file.")
    if part == "formulae":
        print("The header (status, rating, source, English description) is left out. If an ATP system or an agent "
              "acting as one is told anything from it, say so when reporting results.")
    print("From the TPTP problem library %s (c) G. Sutcliffe and C. Suttner, reproduced verbatim." % (release or ""))


def close(name):
    index = cached_index()
    if not index:
        return "; tptp.py search finds problems by words"
    import difflib
    near = difflib.get_close_matches(name, [r[0] for r in index["problems"]], n=5, cutoff=0.8)
    return "; close names in TPTP %s: %s" % (index["release"], ", ".join(near)) if near else \
        "; it is not in the cached index of TPTP %s either" % index["release"]


def check_existing(dest, data):
    if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != data:
        raise Fail("%s already exists with other content. Choose another --dir." % dest)


def save_new(root, dest, data):
    """Publish a complete file without replacing a concurrent writer's file."""
    tmp = None
    try:
        if not dest.parent.resolve().is_relative_to(root):
            raise Fail("%s points outside %s. Choose another --dir." % (dest.parent, root))
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dest.parent, prefix="." + dest.name + ".", delete=False) as out:
            tmp = Path(out.name)
            out.write(data)
        try:
            os.link(tmp, dest)
        except FileExistsError:
            check_existing(dest, data)
            return False
        return True
    except OSError as e:
        raise Fail("could not save %s (%s)" % (dest, e)) from e
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def get(names, directory):
    if not names:
        raise Fail("give one or more problem names, such as: tptp.py get PUZ001+1 --dir tptp-files")
    if len(names) > MAX_GET:
        raise Fail("at most %d problems per call (the TPTP viewer is a shared service)" % MAX_GET)
    if not directory or not directory.strip():
        raise Fail("--dir names the directory to save the files under")
    root = Path(directory)
    if root.exists() and not root.is_dir():
        raise Fail("%s exists and is not a directory" % directory)
    resolved_root = root.resolve()
    queue = [target(n) for n in names]
    if any(not p.endswith(".p") for p in queue):
        raise Fail("get takes problem names; it saves the axiom files they include")
    files, release = {}, None
    while queue:
        path = queue.pop(0)
        if path in files:
            continue
        if len(files) >= MAX_FILES:
            raise Fail("more than %d files are included; nothing was saved" % MAX_FILES)
        try:
            text = file_text(path)
        except Fail as e:
            raise Fail("%s; nothing was saved" % e)
        files[path] = text
        release = release or release_of(text)
        try:
            paths = includes(text)
        except Fail as e:
            raise Fail("%s in %s. Nothing was saved." % (e, path)) from e
        for inc in paths:
            if not AXIOM.fullmatch(inc):
                raise Fail("%s includes %r, which is not a TPTP axiom file name; nothing was saved"
                           % (path.rsplit("/", 1)[-1], inc))
            queue.append("TPTP/" + inc)
    plan = []
    for path, text in files.items():
        dest = root.joinpath(*path.split("/")[1:])
        data = text.encode("utf-8")
        if not dest.parent.resolve().is_relative_to(resolved_root):
            raise Fail("%s points outside %s. Choose another --dir." % (dest.parent, root))
        if dest.exists() or dest.is_symlink():
            check_existing(dest, data)
            plan.append((dest, None))
        else:
            plan.append((dest, data))
    # Install each problem only after its axiom files are in place.
    axiom_first = sorted(plan, key=lambda item: item[0].suffix == ".p")
    saved = {dest: data is not None and save_new(resolved_root, dest, data) for dest, data in axiom_first}
    new = sum(saved.values())
    print("Saved %d files under %s (%d already there), verbatim from TPTP %s:" % (
        new, directory, len(plan) - new, release or "(release not stated)"))
    for dest, _ in plan:
        print("  %s%s" % (dest, "" if saved[dest] else "  (already there)"))
    first = shlex.quote(str(plan[0][0]))
    d = shlex.quote(directory)
    print("Run a local prover, for example as below; TPTP=%s lets include() find the axiom files:" % d)
    print("  TPTP=%s eprover --auto --tptp3-format --proof-object --cpu-limit=60 %s" % (d, first))
    print("  TPTP=%s vampire --mode casc -t 60 %s" % (d, first))
    print("The files are the TPTP's, unmodified; distributing a modified version needs the TPTP's permission.")


# ---------------------------------------------------------------- TSTP solutions

SOLUTION = re.compile(r"(?P<system>.+?)---(?P<version>.+)\.(?P<result>[A-Za-z]{3})-(?P<output>[A-Za-z]{3})\.s")


def folder_url(name):
    """The viewer's page listing the TSTP solution files of problem NAME."""
    return "%s/?folder=%s" % (SEE, urllib.parse.quote("TPTPWorld/TSTP/Solutions/%s/%s/" % (name[:3], name), safe="/"))


def solution_files(name):
    """[(file, system, version, result, output)] the TSTP holds for problem NAME ([] if none)."""
    code, page = fetch(folder_url(name), ok=(200, 404))
    text = html.unescape(page)
    if code == 404:
        if "There are no solutions for %s." % name in text:
            return []
        raise Fail("the TSTP has no folder for %s (the viewer answered %r)%s" % (
            name, "This folder doesn't exist." if "This folder doesn't exist" in text else "HTTP 404", close(name)))
    h1 = re.search(r"<h1>(.*?)</h1>", page, re.S)
    if not h1 or html.unescape(h1.group(1)).strip() != name:
        raise Fail("the TSTP viewer did not return the solutions of %s (maintenance?); try again later" % name)
    prefix = "TSTP/Solutions/%s/%s/" % (name[:3], name)
    out = []
    for href in re.findall(r'href="/file/TPTPWorld/([^"]+)"', page):
        path = urllib.parse.unquote(html.unescape(href))
        if not path.startswith(prefix):
            continue
        m = SOLUTION.fullmatch(path[len(prefix):])
        if not m or "/" in path[len(prefix):]:
            raise Fail("unexpected TSTP solution file name %r" % path[len(prefix):])
        out.append((path[len(prefix):],) + m.group("system", "version", "result", "output"))
    if not out:
        raise Fail("the TSTP folder of %s lists no solution files in the expected form" % name)
    return sorted(set(out), key=lambda s: (s[1].lower(), s[2]))


def solutions(name):
    name = problem_name(name)
    files = solution_files(name)
    if not files:
        print("The TSTP holds no solution files for %s. That does not mean no system can solve it: see its "
              "rating with tptp.py search, or run a prover locally." % name)
        return
    counts = {}
    for f in files:
        counts[f[3]] = counts.get(f[3], 0) + 1
    print("TSTP solution files for %s: %d (%s)" % (name, len(files), ", ".join(
        "%s %s %d" % (r, RESULTS.get(r, "?"), n) for r, n in sorted(counts.items()))))
    for file, system, version, result, output in files:
        print("  %-22s %-16s %s %-20s %s %s" % (system, version, result, RESULTS.get(result, "(unknown code)"),
                                                output, OUTPUTS.get(output, "(unknown code)")))
    print("(SZS result and output as in the file names; each file is one system version's run, possibly on an "
          "earlier TPTP release of the problem; a system that is not listed is not shown to fail)")
    print("(the files: %s)" % folder_url(name))


# ---------------------------------------------------------------- command line

def option(rest, flag):
    if rest.count(flag) > 1:
        raise Fail("%s is given twice" % flag)
    if flag not in rest:
        return None
    i = rest.index(flag)
    if i + 1 >= len(rest) or rest[i + 1].startswith("--"):
        raise Fail("%s takes a value" % flag)
    value = rest[i + 1]
    del rest[i:i + 2]
    return value


COMMANDS = ("search", "show", "get", "solutions", "domains")


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    cmd, rest = argv[0], list(argv[1:])
    flags = {}
    for f in ("--all", "--header", "--formulae"):
        if rest.count(f) > 1:
            raise Fail("%s is given twice" % f)
        flags[f] = f in rest
        if flags[f]:
            rest.remove(f)
    opts = {}
    for key in ("domain", "form", "status", "rating", "spc", "dir"):
        value = option(rest, "--" + key)
        if value is not None:
            opts[key] = value
    unknown = [a for a in rest if a.startswith("--")]
    if unknown:
        raise Fail("unknown option %s" % unknown[0])
    search_opts = {k: v for k, v in opts.items() if k != "dir"}
    if search_opts and cmd != "search" or "dir" in opts and cmd != "get":
        raise Fail("--domain, --form, --status, --rating and --spc go with search, --dir with get")
    if (flags["--header"] or flags["--formulae"]) and cmd != "show" or flags["--all"] and cmd not in (
            "search", "show"):
        raise Fail("--header and --formulae go with show; --all with search and show")
    if flags["--header"] and flags["--formulae"]:
        raise Fail("--header and --formulae exclude each other")
    if cmd == "search":
        if not rest and not search_opts:
            raise Fail("give words or filters, such as: tptp.py search --domain PUZ --status Theorem")
        search(rest, search_opts, flags["--all"])
    elif cmd == "get":
        get(rest, opts.get("dir"))
    elif cmd == "domains":
        if rest:
            raise Fail("domains takes no arguments")
        domains_cmd()
    else:
        if len(rest) != 1:
            raise Fail("%s takes one name, such as PUZ001+1" % cmd)
        if cmd == "show":
            part = "header" if flags["--header"] else "formulae" if flags["--formulae"] else None
            show(rest[0], part, flags["--all"])
        else:
            solutions(rest[0])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("tptp.py: %s" % e, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
