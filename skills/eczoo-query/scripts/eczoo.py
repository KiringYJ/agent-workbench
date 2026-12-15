#!/usr/bin/env python3
# Modified for Agent Workbench: use native file locking on Windows as well as POSIX.
"""Find error-correcting codes in the Error Correction Zoo (errorcorrectionzoo.org), read a code's
entry and walk the hierarchy of codes. Standard library only.

    eczoo.py search WORD ... [--kingdom K] [--domain D] [--in ID] [--all]
                                       codes whose name (or alternative name) contains every
                                       WORD, then codes whose text does; first 20 unless --all
    eczoo.py show ID [SECTION ...] [--all]
                                       one code: names, hierarchy, description, protection,
                                       rate, encoding, gates, decoding, fault tolerance,
                                       realizations, notes, parents, children, cousins, code
                                       lists, references, page link and citation; about
                                       16,000 characters unless --all; SECTION prints only
                                       those parts, in full
    eczoo.py ancestors ID [--all]      the codes ID descends from (its generalizations), nearest
                                       first
    eczoo.py descendants ID [--depth N] [--kingdom K] [--domain D] [--all]
                                       the codes descending from ID (its special cases)
    eczoo.py version                   data date, counts, cache, licence and citation
    eczoo.py refresh                   check for a newer export now

ID is a zoo code id (qubit_css, surface, reed_muller) or its page URL
(https://errorcorrectionzoo.org/c/qubit_css); an exact name or alternative name works too.
A WORD matches at the start of a word (stabil finds stabilizer); quote a phrase. K is a kingdom
id or name (qubit, bosonic, binary, "Galois-field"; a word shared by several kingdoms selects
all of them), D a domain (classical, quantum, classical-quantum). --in ID keeps a family and
its descendants. SECTION is one of description protection rate magic encoding transversal gates
decoding fault-tolerance code-capacity-threshold threshold realizations notes parents children
cousins lists references, or features (rate to threshold) or relations (parents to lists).

The script downloads the zoo's official JSON export (https://errorcorrectionzoo.org/dat/
eczoodata.json, about 1.6 MB compressed, 8 MB of JSON), checks its shape and counts, and caches
it under $XDG_CACHE_HOME/open-math-skills/eczoo/. It checks for a newer export once a week.
The zoo's text is CC BY-SA 4.0: keep the attribution and the licence when quoting it.
"""
import difflib
import gzip
import hashlib
import http.client
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from email.utils import parsedate_to_datetime
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    import msvcrt

    fcntl = None

SITE = "https://errorcorrectionzoo.org"
URL = SITE + "/dat/eczoodata.json"
AGENT = "open-math-skills/1.0 (eczoo-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "open-math-skills" / "eczoo"
WEEK, DAY = 7 * 86400, 86400
MAX_BYTES = 64 << 20          # the export is about 8 MB; refuse anything far larger
MAX_WAIT = 30                 # seconds of Retry-After the script waits; longer waits are reported
LICENCE = "CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/)"
EPRINT = "2606.11484"         # the zoo's arXiv record, which its pages cite
MIN_COUNTS = {"code": 800, "kingdom": 10, "domain": 2, "codelist": 20}
SEARCH_SHOWN, LIST_SHOWN, SHOW_CHARS, RELATIONS_SHOWN, DETAIL_CHARS = 20, 50, 16000, 15, 160


class Fail(Exception):
    pass


# ---------------------------------------------------------------- download and cache

def retry_after(headers):
    """Seconds the server asks us to wait, or None."""
    value = (headers or {}).get("Retry-After")
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return int(value)
    try:
        return max(0, int(parsedate_to_datetime(value).timestamp() - time.time()))
    except (TypeError, ValueError, OverflowError):
        return None


def read_capped(stream):
    data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise Fail("the download is larger than %d MB; not the zoo's export" % (MAX_BYTES >> 20))
    return data


def download(etag=None, modified=None, tries=3):
    """(status, body, etag, last-modified): status 200 with the JSON bytes, or 304 when the cached
    copy is current."""
    headers = {"User-Agent": AGENT, "Accept": "application/json", "Accept-Encoding": "gzip"}
    if etag:
        headers["If-None-Match"] = etag
    if modified:
        headers["If-Modified-Since"] = modified
    for i in range(tries):
        wait = 2 * (i + 1)
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, headers=headers), timeout=120) as r:
                body = read_capped(r)
                encoding = (r.headers.get("Content-Encoding") or "identity").strip().lower()
                if encoding == "gzip":
                    with gzip.GzipFile(fileobj=io.BytesIO(body)) as z:
                        body = read_capped(z)
                elif encoding != "identity":
                    raise Fail("unexpected Content-Encoding %r from %s" % (encoding, URL))
                return 200, body, r.headers.get("ETag"), r.headers.get("Last-Modified")
        except urllib.error.HTTPError as e:
            try:
                e.read(2000)   # read the error body inside this handling, then close it
            except (OSError, http.client.HTTPException):
                pass
            finally:
                e.close()
            if e.code == 304:
                return 304, None, e.headers.get("ETag") or etag, e.headers.get("Last-Modified") or modified
            asked = retry_after(e.headers)
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise Fail("HTTP %s from %s" % (e.code, URL))
            if asked is not None:
                if asked > MAX_WAIT:
                    raise Fail("HTTP %s from %s; the server asks to wait %d s before retrying" % (e.code, URL, asked))
                wait = max(wait, asked)
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, EOFError, zlib.error) as e:
            if i == tries - 1:
                raise Fail("cannot download %s: %s" % (URL, e))
        time.sleep(wait)


def valid_list_rule(name, args):
    if name == "property":
        return isinstance(args, dict) and isinstance(args.get("name"), str)
    match = re.fullmatch(r"(?:not_)?(?:(all|any)_)?(?:property_set|domain|descendant_of|cousin_of)", name)
    if not match and name not in ("manual_code_list", "exclude"):
        return True  # Unknown rules are reported by show.
    if match and match.group(1) is None:
        return isinstance(args, str)
    return isinstance(args, list) and all(isinstance(value, str) for value in args)


def check_export(data):
    """DATA if it has the shape of the zoo's export and plausible counts, else Fail."""
    try:
        objects, flm = data["db"]["objects"], data["zooflm"]
        tables = {k: objects[k] for k in ("code", "kingdom", "domain", "codelist")}
        cites, snippets, index = flm["citations"], flm["snippets"], flm["index"]["default"]
    except (KeyError, TypeError):
        raise Fail("the download is not the zoo's JSON export (db.objects or zooflm missing)")
    if not (all(isinstance(t, dict) for t in tables.values())
            and all(isinstance(x, list) for x in (cites, snippets, index))):
        raise Fail("the zoo's export has an unexpected shape")
    for kind, least in MIN_COUNTS.items():
        if len(tables[kind]) < least:
            raise Fail("the zoo's export has only %d %s objects (expected at least %d); not using it"
                       % (len(tables[kind]), kind, least))
    codes = tables["code"]

    def known_code_ref(ref):
        return isinstance(ref, dict) and isinstance(ref.get("code_id"), str) and ref["code_id"] in codes

    for cid, c in codes.items():
        if not (isinstance(c, dict) and c.get("code_id") == cid and isinstance(c.get("name"), str)
                and isinstance(c.get("description", ""), str) and isinstance(c.get("relations", {}), dict)
                and all(c.get(k) is None or isinstance(c[k], dict) for k in ("features", "_zoodb", "_meta"))
                and all(c.get(k) is None or isinstance(c[k], list) for k in ("alternative_names", "realizations", "notes"))
                and (c.get("introduced") is None or isinstance(c["introduced"], str))):
            raise Fail("code %r in the zoo's export has an unexpected form" % cid)
        for kind in ("parents", "cousins"):
            rel = c.get("relations", {}).get(kind) or []
            if not isinstance(rel, list) or not all(
                    known_code_ref(r) and (r.get("detail") is None or isinstance(r["detail"], str))
                    for r in rel):
                raise Fail("the %s of code %r in the zoo's export are malformed or unknown" % (kind, cid))
    for kind, key in (("kingdom", "kingdom_id"), ("domain", "domain_id")):
        for oid, o in tables[kind].items():
            roots = o.get("root_codes") if isinstance(o, dict) else None
            if not (isinstance(roots, list) and roots and o.get(key) == oid and isinstance(o.get("name"), str)
                    and all(known_code_ref(r) for r in roots)):
                raise Fail("%s %r in the zoo's export has an unexpected form" % (kind, oid))
    for oid, k in tables["kingdom"].items():
        parent = k.get("parent_domain")
        if (not isinstance(parent, dict) or not isinstance(parent.get("domain_id"), str)
                or parent["domain_id"] not in tables["domain"]):
            raise Fail("kingdom %r in the zoo's export has no known domain" % oid)
    for lid, cl in tables["codelist"].items():
        sel = cl.get("codes") if isinstance(cl, dict) else None
        sel = sel.get("select") if isinstance(sel, dict) else None
        if not (isinstance(sel, list) and cl.get("list_id") == lid and isinstance(cl.get("title"), str)
                and all(isinstance(p, dict) for p in sel)):
            raise Fail("code list %r in the zoo's export has an unexpected form" % lid)
        for case in sel:
            for name, args in case.items():
                if not valid_list_rule(name, args):
                    raise Fail("code list %r has malformed arguments for %r" % (lid, name))
    for kind, entries, fields in (("citations", cites, ("key", "text")),
                                  ("snippets", snippets, ("label", "text")),
                                  ("reference index", index, ("label", "href", "display"))):
        if not all(isinstance(entry, dict) and all(isinstance(entry.get(k), str) for k in fields)
                   for entry in entries):
            raise Fail("the %s in the zoo's export have an unexpected form" % kind)
    return data


def parse_export(raw):
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise Fail("%s did not answer with JSON (perhaps a maintenance page)" % URL)
    return check_export(data)


def write_atomic(path, data):
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)   # a reader sees the old file or the new one, never half of one
    finally:
        if tmp.exists():
            tmp.unlink()


def read_state():
    try:
        state = json.loads((CACHE / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return {}
    return state if isinstance(state, dict) else {}


def cache_path(state):
    # State files from before the second slot select the original filename.
    return CACHE / ("eczoodata-alt.json" if state.get("slot") == 1 else "eczoodata.json")


def read_cache(state):
    """The cached export if it matches the hash the state recorded and has the right shape."""
    try:
        raw = cache_path(state).read_bytes()
    except OSError:
        return None
    if not isinstance(state.get("sha256"), str) or hashlib.sha256(raw).hexdigest() != state["sha256"]:
        return None
    try:
        return parse_export(raw)
    except Fail:
        return None


def stamp(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t)) if type(t) in (int, float) and 0 < t < 4e9 else "?"


def recent(t, span, now):
    return type(t) in (int, float) and now - span < t <= now


def zoo_data(force=False):
    """(export, state): the cached export, refreshed when a week old (or FORCE). A failed refresh
    keeps the previous copy and is retried after a day."""
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise Fail("cannot create the cache directory %s: %s" % (CACHE, e))
    lock = None
    try:
        try:
            lock = (CACHE / "refresh.lock").open("a+b")
        except OSError:
            pass   # a read-only cache can still be read
        if lock is not None:
            if fcntl is not None:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            else:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        return refresh(force)
    finally:
        if lock is not None:
            lock.close()


def refresh(force):
    state = read_state()
    data = read_cache(state)
    now = time.time()
    if data is not None and not force and (recent(state.get("checked"), WEEK, now)
                                           or recent(state.get("failed"), DAY, now)):
        if recent(state.get("failed"), DAY, now) and not recent(state.get("checked"), WEEK, now):
            print("eczoo.py: using the cached export of %s (downloaded %s); the last update check failed: %s"
                  % (state.get("date", "?"), stamp(state.get("fetched")), state.get("error", "?")), file=sys.stderr)
        return data, state
    try:
        status, raw, etag, modified = download(state.get("etag") if data else None,
                                               state.get("modified") if data else None)
        if status == 304:
            if data is None:
                raise Fail("%s answered 304 Not Modified to an unconditional request" % URL)
            state.update(checked=now, etag=etag, modified=modified)
            state.pop("failed", None)
            state.pop("error", None)
        else:
            # The active slot stays readable until the state's atomic switch.
            slot = 1 - int(state.get("slot") == 1) if data is not None else 0
            data = parse_export(raw)
            state = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "etag": etag,
                     "modified": modified, "date": export_date(modified, data), "fetched": now, "checked": now,
                     "slot": slot}
        try:
            if status == 200:
                write_atomic(cache_path(state), raw)
            write_atomic(CACHE / "state.json", json.dumps(state).encode("utf-8"))
        except OSError as e:
            print("eczoo.py: cannot write the cache in %s (%s); using the download without caching it"
                  % (CACHE, e), file=sys.stderr)
        return data, state
    except Fail as e:
        if data is None:
            raise Fail("%s, and there is no usable cached copy" % e)
        state.update(failed=now, error=str(e))
        try:
            write_atomic(CACHE / "state.json", json.dumps(state).encode("utf-8"))
        except OSError:
            pass
        print("eczoo.py: %s; using the cached export of %s (downloaded %s)"
              % (e, state.get("date", "?"), stamp(state.get("fetched"))), file=sys.stderr)
        return data, state


def export_date(modified, data):
    """The export's date: its Last-Modified header, else the newest page change in it."""
    try:
        return parsedate_to_datetime(modified).strftime("%Y-%m-%d")
    except (TypeError, ValueError, AttributeError):
        dates = [str((c.get("_zoodb") or {}).get("git_last_modified_date", ""))[:10]
                 for c in data["db"]["objects"]["code"].values()]
        return max(dates) if any(dates) else "?"


# ---------------------------------------------------------------- the zoo's markup as text

MATH_ENVS = {"align", "align*", "equation", "equation*", "gather", "gather*", "multline", "multline*",
             "split", "array", "pmatrix", "smallmatrix", "cases", "eqnarray"}
TEXT_CMDS = {"textit", "emph", "textbf", "textnormal", "term", "textsc", "texttt", "verbcode", "text",
             "textrm", "textsf", "mbox", "lines", "attributed"}
ESCAPES = {" ": " ", ",": " ", ";": " ", "%": "%", "&": "&", "#": "#", "_": "_", "$": "$", "{": "{",
           "}": "}", "-": "", "/": "", "@": ""}
CMD = re.compile(r"\\([A-Za-z]+)\*?")
PLAIN = re.compile(r"[^\\{}~\n`'-]+")
BLANK = re.compile(r"\n[ \t]*\n\s*")   # a blank line ends a paragraph


OPEN, CLOSE = "\ue000", "\ue001"   # private-use marks around a citation while a paragraph is built
CITED = re.compile("\ue000\\[([^;\\]\ue001]*)")


def collapse(s):
    return re.sub(r"\s+", " ", s).strip()


def unmark(s):
    return s.replace(OPEN, "").replace(CLOSE, "")


def cite_key(key):
    """A citation key as the zoo stores it: arXiv:1234.5678 is arxiv:1234.5678."""
    key = collapse(key)
    kind, sep, rest = key.partition(":")
    return kind.lower() + sep + rest if sep and re.fullmatch(r"[A-Za-z]+", kind) else key


class Text:
    """The zoo's LaTeX-like markup (FLM) as plain text. Paragraphs become blocks; inline math is
    written $...$ and display math is kept as written on its own line; citations are numbered
    [n] in order of first use; a link to a code is followed by its id in brackets [qubit_css]."""

    def __init__(self, zoo, numbers=None, marks=True):
        self.zoo = zoo
        self.marks = marks             # False leaves citations out (for one-line summaries)
        self.numbers = numbers or {}   # eq:/figure:/table: label -> its number on the page
        self.cites = {}                # citation key -> number
        self.used = set()              # numbers cited since the last take()

    def take(self):
        used, self.used = self.used, set()
        return used

    # -- argument parsing
    @staticmethod
    def group(s, i, open_="{", close="}"):
        """(content, index after) of the group starting at or after S[I] (whitespace skipped),
        or (None, I) when there is none."""
        j = i
        while j < len(s) and s[j] in " \t\n":
            j += 1
        if j >= len(s) or s[j] != open_:
            return None, i
        depth, k = 0, j
        while k < len(s):
            c = s[k]
            if c == "\\":
                k += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            if depth == 0 and c == close:
                return s[j + 1:k], k + 1
            k += 1
        return s[j + 1:], len(s)

    def arg(self, s, i):
        content, j = self.group(s, i)
        return ("" if content is None else content), j

    def opt(self, s, i):
        return self.group(s, i, "[", "]")

    @staticmethod
    def split_top(s, sep):
        """S split at SEP outside braces and inline math."""
        parts, depth, start, k, math = [], 0, 0, 0, False
        while k < len(s):
            if s.startswith("\\(", k):
                math, k = True, k + 2
                continue
            if s.startswith("\\)", k):
                math, k = False, k + 2
                continue
            if depth == 0 and not math and s.startswith(sep, k):
                parts.append(s[start:k])
                start = k = k + len(sep)
                continue
            if s[k] == "\\":
                k += 2
                continue
            if s[k] == "{":
                depth += 1
            elif s[k] == "}":
                depth -= 1
            k += 1
        parts.append(s[start:])
        return parts

    @staticmethod
    def env_body(s, i, env):
        """(body, index after \\end{ENV}) for an environment whose \\begin{ENV} ends at I."""
        pat = re.compile(r"\\(begin|end)\{%s\}" % re.escape(env))
        depth = 1
        for m in pat.finditer(s, i):
            depth += 1 if m.group(1) == "begin" else -1
            if depth == 0:
                return s[i:m.start()], m.end()
        return s[i:], len(s)

    # -- pieces
    def math(self, body):
        def tag(m):
            n = self.numbers.get(m.group(1))
            return "\\tag{%s}" % n if n else ""
        return collapse(re.sub(r"\\label\{([^}]*)\}", tag, body))

    def cite(self, keys, note):
        if not self.marks:
            return ""
        nums = []
        for key in self.split_top(keys, ","):
            key = cite_key(key)
            if not key:
                continue
            if key not in self.cites:
                self.cites[key] = len(self.cites) + 1
            nums.append(self.cites[key])
            self.used.add(self.cites[key])
        return "%s[%s%s]%s" % (OPEN, ", ".join(map(str, nums)), "; " + self._inline(note) if note else "", CLOSE)

    def link(self, label, text):
        shown = self._inline(text)
        kind, _, target = label.partition(":")
        if kind == "code" and target in self.zoo.codes:
            return "%s [%s]" % (shown, target)
        if kind == "codelist" and target in self.zoo.lists:
            return "%s [list %s]" % (shown, target)
        return shown

    def ref(self, label):
        kind, _, target = label.partition(":")
        if label in self.numbers:
            n = self.numbers[label]
            return "(%s)" % n if kind == "eq" else "%s %s" % (kind.capitalize(), n)
        if kind == "code" and target in self.zoo.codes:
            return "%s [%s]" % (self.zoo.name(target), target)
        info = self.zoo.index.get(label)
        if info:
            page = re.match(r"/c/([^#/]+)", info.get("href", ""))
            where = " [%s]" % page.group(1) if page and page.group(1) in self.zoo.codes else ""
            if kind in ("eq", "figure", "table"):
                return "(%s on the page of %s%s)" % ({"eq": "an equation"}.get(kind, "a " + kind),
                                                     collapse(info.get("display", "")), where)
            return collapse(info.get("display", "")) or label
        return label

    def href(self, url, text):
        url = collapse(url)
        shown = self._inline(text) if text else ""
        if "doi.org/" in url:
            url = urllib.parse.unquote(url)
        if shown in ("", "URL", "DOI", "link", "Link", url):
            return url
        if shown.startswith("arXiv:") and "arxiv.org" in url:
            return shown
        return "%s (%s)" % (shown, url)

    def figure(self, env, body):
        label = re.search(r"\\label\{([^}]*)\}", body)
        n = self.numbers.get(label.group(1)) if label else None
        cap_at = body.find("\\caption")
        caption = self._inline(self.arg(body, cap_at + len("\\caption"))[0]) if cap_at >= 0 else ""
        toks = [("par",), ("text", "[%s%s%s]" % (env.capitalize(), " %s" % n if n else "",
                                                ": " + caption if caption else ""))]
        rows = 0
        for m in re.finditer(r"\\celldata\s*(?:<[^>]*>)?", body):
            content, _ = self.arg(body, m.end())
            for row in self.split_top(content, "\\\\"):
                cells = [self._inline(c) for c in self.split_top(row, "&")]
                if any(cells):
                    toks += [("par",), ("text", "| " + " | ".join(cells) + " |")]
                    rows += 1
        if "\\includegraphics" in body and not rows:
            toks += [("par",), ("text", "(an image; see the zoo page)")]
        return toks + [("par",)]

    # -- the parser
    def tokens(self, s):
        """[("text", str) | ("par",) | ("display", str)]"""
        toks, buf, i, n = [], [], 0, len(s)

        def flush():
            if buf:
                toks.append(("text", "".join(buf)))
                buf.clear()

        while i < n:
            m = PLAIN.match(s, i)
            if m:
                buf.append(m.group(0))
                i = m.end()
                continue
            c = s[i]
            if c == "\n":
                m = BLANK.match(s, i)
                if m:
                    flush()
                    toks.append(("par",))
                    i = m.end()
                else:
                    buf.append(" ")
                    i += 1
                continue
            if c == "~":
                buf.append(" ")
                i += 1
                continue
            if c in "`'-":
                for a, b in (("``", "\u201c"), ("''", "\u201d"), ("---", "\u2014"), ("--", "\u2013")):
                    if s.startswith(a, i):
                        buf.append(b)
                        i += len(a)
                        break
                else:
                    buf.append(c)
                    i += 1
                continue
            if c == "{":
                inner, i = self.arg(s, i)
                flush()
                toks += self.tokens(inner)
                continue
            if c == "}":
                i += 1
                continue
            # a backslash
            if s.startswith("\\(", i):
                j = s.find("\\)", i + 2)
                j = n if j < 0 else j
                buf.append("$%s$" % collapse(s[i + 2:j]))
                i = j + 2
                continue
            if s.startswith("\\[", i):
                j = s.find("\\]", i + 2)
                j = n if j < 0 else j
                flush()
                toks.append(("display", "\\[ %s \\]" % self.math(s[i + 2:j])))
                i = j + 2
                continue
            m = CMD.match(s, i)
            if not m:
                nxt = s[i + 1:i + 2]
                if nxt == "\\":
                    flush()
                    toks.append(("par",))
                else:
                    buf.append(ESCAPES.get(nxt, nxt))
                i += 2
                continue
            name, i = m.group(1), m.end()
            if name == "begin":
                env, i = self.arg(s, i)
                body, i = self.env_body(s, i, env)
                flush()
                toks += self.environment(env, body)
            elif name == "cite":
                note, i = self.opt(s, i)
                keys, i = self.arg(s, i)
                buf.append(self.cite(keys, note))
            elif name == "hyperref":
                label, i = self.opt(s, i)
                text, i = self.arg(s, i)
                buf.append(self.link(label or "", text))
            elif name in ("ref", "eqref"):
                label, i = self.arg(s, i)
                buf.append(self.ref(collapse(label)))
            elif name == "href":
                url, i = self.arg(s, i)
                text, i = self.arg(s, i)
                buf.append(self.href(url, text))
            elif name == "url":
                url, i = self.arg(s, i)
                buf.append(collapse(url))
            elif name in TEXT_CMDS:
                inner, i = self.arg(s, i)
                buf.append(self._inline(inner))
            elif name in ("section", "subsection", "subsubsection", "paragraph"):
                title, i = self.arg(s, i)
                flush()
                toks += [("par",), ("text", "-- %s --" % self._inline(title)), ("par",)]
            elif name in ("label", "includegraphics", "caption"):
                _, i = self.opt(s, i)
                _, i = self.arg(s, i)
            elif name == "item":
                _, i = self.opt(s, i)
                flush()
                toks += [("par",), ("text", "- ")]
            elif name in ("indent", "noindent", "par", "newline", "linebreak"):
                buf.append(" ")
            elif name == "textbackslash":
                buf.append("\\")
            else:
                buf.append("\\" + name)   # a command this script does not know: kept as written
        flush()
        return toks

    def environment(self, env, body):
        if env in MATH_ENVS:
            return [("display", "\\begin{%s} %s \\end{%s}" % (env, self.math(body), env))]
        if env == "defterm":
            title, j = self.arg(body, 0)
            return [("par",), ("text", "%s (definition): " % self._inline(title))] + self.tokens(body[j:]) + [("par",)]
        if env in ("enumerate", "itemize"):
            style, j = self.opt(body, 0)
            items = re.split(r"\\item\b", body[j:])[1:]
            out = []
            for k, item in enumerate(items):
                mark = "-"
                if env == "enumerate":
                    mark = "%d." % (k + 1)
                    if style and re.fullmatch(r"\((1|a|i)\)", style.strip()):
                        mark = "(%s)" % ({"1": str(k + 1), "a": "abcdefghijklmnopqrstuvwxyz"[k % 26],
                                          "i": ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"][k % 10]}
                                         [style.strip()[1]])
                out += [("par",), ("text", mark + " ")] + self.tokens(item) + [("par",)]
            return out
        if env in ("figure", "table"):
            return self.figure(env, body)
        return [("par",)] + self.tokens(body) + [("par",)]

    def _blocks(self, s):
        """S as a list of paragraphs (display math on its own), citations still marked."""
        out, cur = [], []

        def end():
            text = collapse("".join(cur))
            if text and text not in ("-",):
                out.append(text)
            cur.clear()

        for t in self.tokens(s or ""):
            if t[0] == "text":
                cur.append(t[1])
            elif t[0] == "par":
                end()
            else:
                end()
                out.append(t[1])
        end()
        return out

    def _inline(self, s):
        return " ".join(self._blocks(s))

    def blocks(self, s):
        return [unmark(b) for b in self._blocks(s)]

    def cited_blocks(self, s):
        """[(paragraph, the citation numbers in it)]"""
        return [(unmark(b), {int(n) for m in CITED.finditer(b) for n in re.findall(r"\d+", m.group(1))})
                for b in self._blocks(s)]

    def inline(self, s):
        return unmark(self._inline(s))


def fold(s):
    """Lowercase S without accents, curly quotes or dash variants, for matching."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return s.translate({0x2010: "-", 0x2011: "-", 0x2012: "-", 0x2013: "-", 0x2014: "-", 0x2018: "'",
                        0x2019: "'", 0x201c: '"', 0x201d: '"', 0x00a0: " "})


# ---------------------------------------------------------------- the zoo

class Zoo:
    def __init__(self, data, state):
        objects, flm = data["db"]["objects"], data["zooflm"]
        self.codes, self.kingdoms = objects["code"], objects["kingdom"]
        self.domains, self.lists = objects["domain"], objects["codelist"]
        self.users = objects.get("user") if isinstance(objects.get("user"), dict) else {}
        self.state = state
        self.date = state.get("date", "?")
        self.refs, self.ncites = {}, len(flm["citations"])
        for c in flm["citations"]:
            self.refs[c["key"]] = c["text"]
            self.refs.setdefault(cite_key(c["key"]), c["text"])
        self.snippets = {s.get("label"): s.get("text") for s in flm["snippets"] if isinstance(s, dict)}
        self.index = {e.get("label"): e for e in flm["index"]["default"] if isinstance(e, dict)}
        self.children, self.cousin_of = {}, {}
        for cid, c in self.codes.items():
            for r in self.rel(cid, "parents"):
                self.children.setdefault(r["code_id"], []).append({"code_id": cid, "detail": r.get("detail", "")})
            for r in self.rel(cid, "cousins"):
                self.cousin_of.setdefault(r["code_id"], []).append({"code_id": cid, "detail": r.get("detail", "")})
        self.root_kingdom = {r["code_id"]: kid for kid, k in self.kingdoms.items() for r in k["root_codes"]}
        self.root_domain = {r["code_id"]: did for did, d in self.domains.items() for r in d["root_codes"]}
        self._chains, self._ancestors = {}, {}
        self.plain, self.quiet = Text(self), Text(self, marks=False)

    def rel(self, cid, kind):
        if kind == "children":
            return self.children.get(cid, [])
        if kind == "cousin_of":
            return self.cousin_of.get(cid, [])
        return [r for r in (self.codes[cid].get("relations") or {}).get(kind) or [] if isinstance(r, dict)]

    def snippet(self, obj, field, raw):
        path = (obj.get("_zoodb") or {}).get("source_file_path")
        text = self.snippets.get("%s#%s" % (path, field)) if path else None
        return self.plain.inline(text if isinstance(text, str) else raw)

    def name(self, cid):
        c = self.codes[cid]
        return self.snippet(c, "name", c["name"])

    def list_title(self, lid):
        cl = self.lists[lid]
        return self.snippet(cl, "title", cl["title"])

    # -- the primary hierarchy, as each code page shows it
    def chain(self, cid):
        """[cid, primary parent, ...] up to a kingdom or domain root code: a code's primary parent
        is its first parent, and a root code has none."""
        if cid not in self._chains:
            out = [cid]
            while out[-1] not in self.root_kingdom and out[-1] not in self.root_domain:
                parents = self.rel(out[-1], "parents")
                if not parents or parents[0]["code_id"] in out:
                    break
                out.append(parents[0]["code_id"])
            self._chains[cid] = out
        return self._chains[cid]

    def kingdom_of(self, cid):
        return self.root_kingdom.get(self.chain(cid)[-1])

    def domain_of(self, cid):
        top = self.chain(cid)[-1]
        if top in self.root_domain:
            return self.root_domain[top]
        k = self.root_kingdom.get(top)
        return self.kingdoms[k]["parent_domain"]["domain_id"] if k else None

    def where(self, cid):
        k = self.kingdom_of(cid)
        if k:
            return self.kingdoms[k]["name"]
        d = self.domain_of(cid)
        return "%s, no kingdom" % self.domains[d]["name"] if d else "no domain"

    def ancestors(self, cid):
        """{code: distance} for every code CID descends from through its parents, CID included (0)."""
        if cid not in self._ancestors:
            seen, todo = {cid: 0}, [cid]
            for x in todo:
                for r in self.rel(x, "parents"):
                    if r["code_id"] not in seen:
                        seen[r["code_id"]] = seen[x] + 1
                        todo.append(r["code_id"])
            self._ancestors[cid] = seen
        return self._ancestors[cid]

    def descendants(self, cid):
        """{code: (distance, the parent it was reached from)}, CID excluded."""
        seen, todo = {cid: (0, None)}, [cid]
        for x in todo:
            for r in sorted(self.rel(x, "children"), key=lambda r: self.sort_key(r["code_id"])):
                if r["code_id"] not in seen:
                    seen[r["code_id"]] = (seen[x][0] + 1, x)
                    todo.append(r["code_id"])
        del seen[cid]
        return seen

    def sort_key(self, cid):
        """The site sorts code lists by the text of the names, case-sensitively."""
        c = self.codes[cid]
        path = (c.get("_zoodb") or {}).get("source_file_path")
        text = self.snippets.get("%s#name" % path)
        return text if isinstance(text, str) else c["name"]

    # -- resolving what the user typed
    def code_id(self, text):
        raw = text.strip()
        m = re.fullmatch(r"(?:(?:https?://)?(?:www\.)?errorcorrectionzoo\.org)?/?c/([^/?#\s]+)/?(?:[?#].*)?", raw)
        key = urllib.parse.unquote(m.group(1)) if m else raw
        if not key:
            raise Fail("give a code id, such as qubit_css")
        if key in self.codes or key.lower() in self.codes:
            return key if key in self.codes else key.lower()
        wanted = fold(collapse(key)).replace("$", "")
        named = [cid for cid in self.codes
                 if wanted in {fold(self.plain.inline(n)).replace("$", "") for n in self.names(cid)}]
        if len(named) == 1:
            return named[0]
        if len(named) > 1:
            raise Fail("%r names several codes: %s; give the id" % (key, ", ".join(sorted(named))))
        words = [w for w in re.split(r"[\s_]+", wanted) if w]
        pats = [re.compile((r"(?<![a-z0-9])" if w[0].isalnum() else "") + re.escape(w)) for w in words]
        like = sorted((cid for cid in self.codes if pats and all(p.search(" | ".join(
            fold(self.plain.inline(n)) for n in self.names(cid))) for p in pats)), key=lambda x: len(self.name(x)))
        near = like[:5] or difflib.get_close_matches(key.lower(), list(self.codes), n=5, cutoff=0.6)
        raise Fail("no code with id or name %r in the zoo (export of %s)%s. Find codes by words with: "
                   "eczoo.py search WORD ..." % (key, self.date, "; %s: %s" % (
                       "codes with those words in a name" if like else "close ids",
                       ", ".join("%s (%s)" % (x, self.name(x)) for x in near)) if near else ""))

    def names(self, cid):
        c = self.codes[cid]
        out = [c["name"]] + ([c["short_name"]] if isinstance(c.get("short_name"), str) else [])
        return out + [a for a in c.get("alternative_names") or [] if isinstance(a, str)]

    def kingdom_ids(self, text):
        """The kingdoms TEXT names: an id, a name, a root code, or a word shared by several names."""
        raw = collapse(text)
        m = re.fullmatch(r"(?:(?:https?://)?(?:www\.)?errorcorrectionzoo\.org)?/?kingdom/([^/?#\s]+)/?", raw)
        key = fold(m.group(1) if m else raw)
        if not key:
            raise Fail("give a kingdom, such as qubit or bosonic")
        for kid, k in self.kingdoms.items():
            short = re.sub(r"\s*kingdom$", "", fold(k["name"]))
            if key in (kid, fold(k["name"]), short) or key in [r["code_id"] for r in k["root_codes"]]:
                return [kid]
        try:
            did = self.domain_id(key)
        except Fail:
            did = None
        if did:
            raise Fail("%r is a domain, not a kingdom: use --domain %s" % (text, did.replace("_domain", "")))
        pat = re.compile(r"(?<![a-z0-9])" + re.escape(key))
        hits = [kid for kid, k in self.kingdoms.items() if pat.search(fold(k["name"]))]
        if not hits:
            raise Fail("no kingdom %r; the kingdoms are: %s" % (text, "; ".join(
                "%s (%s)" % (k["name"], kid) for kid, k in self.kingdoms.items())))
        return hits

    def domain_id(self, text):
        raw = collapse(text)
        m = re.fullmatch(r"(?:(?:https?://)?(?:www\.)?errorcorrectionzoo\.org)?/?domain/([^/?#\s]+)/?", raw)
        key = fold(m.group(1) if m else raw)
        aliases = {"c-q": "classical_into_quantum_domain", "cq": "classical_into_quantum_domain",
                   "classical-into-quantum": "classical_into_quantum_domain"}
        if key in aliases and aliases[key] in self.domains:
            return aliases[key]
        for did, d in self.domains.items():
            short = re.sub(r"\s*domain$", "", fold(d["name"]))
            if key in (did, fold(d["name"]), short, did.replace("_domain", "")):
                return did
        raise Fail("no domain %r; the domains are: %s" % (text, "; ".join(
            "%s (%s)" % (d["name"], did.replace("_domain", "")) for did, d in self.domains.items())))

    # -- code lists, selected as the site's compile_codelist.js selects them
    def predicate(self, name, args, cid):
        c = self.codes[cid]
        if name == "property":
            return isinstance(args, dict) and field(c, args.get("name")) == args.get("value")
        if name == "manual_code_list":
            return cid in args
        if name == "exclude":
            return cid not in args
        negate = name.startswith("not_")
        base = name[4:] if negate else name
        mode = "all" if base.startswith("all_") else "any" if base.startswith("any_") else "one"
        base = base[4:] if mode != "one" else base
        values = list(args) if mode != "one" else [args]
        if base == "property_set":
            tests = [field(c, v) is not None for v in values]
        elif base == "domain":
            tests = [self.domain_of(cid) == v for v in values]
        elif base == "descendant_of":
            tests = [v in self.ancestors(cid) for v in values]
        elif base == "cousin_of":
            near = {r["code_id"] for r in self.rel(cid, "cousins") + self.rel(cid, "cousin_of")}
            tests = [v in near for v in values]
        else:
            raise Fail("code list rule %r is not one this script knows; read the list on the zoo's site" % name)
        result = all(tests) if mode == "all" else any(tests)
        return not result if negate else result

    def in_list(self, lid, cid):
        # the predicates of one select entry combine with AND, the entries with OR
        return any(all(self.predicate(k, v, cid) for k, v in sel.items())
                   for sel in self.lists[lid]["codes"]["select"])

    def lists_of(self, cid):
        """(the code lists holding CID, how many lists could not be checked), "all" left out."""
        member, unknown = [], 0
        for lid in self.lists:
            try:
                if lid != "all" and self.in_list(lid, cid):
                    member.append(lid)
            except Fail:
                unknown += 1
        return member, unknown


def field(obj, path):
    for part in (path or "").split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(part)
    return obj


def code_url(cid):
    return "%s/c/%s" % (SITE, urllib.parse.quote(cid))


def cut(text, width):
    """TEXT shortened to WIDTH characters, never inside inline math."""
    if len(text) <= width:
        return text
    out = text[:width - 1]
    if out.count("$") % 2:
        out = out[:out.rfind("$")]
    return out.rstrip() + "\u2026"


def footer(zoo, what="each code's page is https://errorcorrectionzoo.org/c/ID"):
    return "(Error Correction Zoo export of %s, text %s; %s)" % (zoo.date, LICENCE, what)


def plural(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else many or one + "s")


# ---------------------------------------------------------------- search

def matcher(words):
    terms = [fold(collapse(w)) for w in words if collapse(w)]
    if not terms:
        raise Fail("give at least one word")
    return [re.compile((r"(?<![a-z0-9])" if t[0].isalnum() else "") + re.escape(t)) for t in terms]


MARKUP = re.compile(r"\\cite(?:\[[^\]]*\])?\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"
                    r"|\\(?:label|ref|eqref|href|includegraphics)\{[^{}]*\}|\\hyperref\[[^\]]*\]")


def code_texts(c):
    """The searchable text of an entry, without citation keys, labels and link targets."""
    out = [c.get("description"), c.get("protection")]
    for v in (c.get("features") or {}).values():
        out += v if isinstance(v, list) else [v]
    out += list(c.get("realizations") or []) + list(c.get("notes") or [])
    return [MARKUP.sub(" ", t) for t in out if isinstance(t, str)]


def scope(zoo, kingdom=None, domain=None, inside=None):
    """(test, words): a filter on codes for --kingdom, --domain and --in, and its description."""
    kids = zoo.kingdom_ids(kingdom) if kingdom else None
    did = zoo.domain_id(domain) if domain else None
    root = zoo.code_id(inside) if inside else None
    if kids and did and not any(zoo.kingdoms[k]["parent_domain"]["domain_id"] == did for k in kids):
        raise Fail("the %s is not in the %s" % (" or ".join(zoo.kingdoms[k]["name"] for k in kids), zoo.domains[did]["name"]))
    said = []
    if kids:
        said.append("in the " + " or ".join(zoo.kingdoms[k]["name"] for k in kids))
    if did:
        said.append("in the " + zoo.domains[did]["name"])
    if root:
        said.append("descending from %s [%s]" % (zoo.name(root), root))

    def test(cid):
        return ((not kids or zoo.kingdom_of(cid) in kids) and (not did or zoo.domain_of(cid) == did)
                and (not root or root in zoo.ancestors(cid)))
    return test, " and ".join(said)


def summary(zoo, cid, pats=(), width=150):
    first = zoo.quiet.blocks(zoo.codes[cid].get("description", ""))
    flat = re.sub(r" +([.,;:])", r"\1", first[0]) if first else ""
    at = 0
    folded = fold(flat)
    for p in pats:
        m = p.search(folded)
        if m and m.start() > width - 40:
            at = m.start() - 40
            if flat[:at].count("$") % 2:   # start before the inline math, not inside it
                at = flat.rfind("$", 0, at)
            break
    return ("\u2026" if at else "") + cut(flat[at:], width)


def cmd_search(zoo, words, opts):
    pats = matcher(words)
    test, said = scope(zoo, opts.get("--kingdom"), opts.get("--domain"), opts.get("--in"))
    phrase = fold(collapse(" ".join(words))).replace("$", "")
    named, other, also = {}, {}, {}
    for cid, c in zoo.codes.items():
        if not test(cid):
            continue
        names = [fold(zoo.plain.inline(n)).replace("$", "") for n in zoo.names(cid)]
        joined = " | ".join(names + [cid.replace("_", " ")])
        if all(p.search(joined) for p in pats):
            # an exact name or id first, then names holding the words as a phrase, then the rest;
            # within each, codes with more descendants (broader families) first
            rank = 0 if phrase in names or phrase.replace(" ", "_") == cid else 1 if any(phrase in n for n in names) else 2
            named[cid] = (rank, -len(zoo.descendants(cid)), zoo.sort_key(cid))
            if not all(p.search(names[0]) for p in pats):
                hit = next((n for n in zoo.names(cid)[1:] if all(p.search(fold(zoo.plain.inline(n))) for p in pats)), None)
                if hit:
                    also[cid] = zoo.plain.inline(hit)
        else:
            text = fold(" ".join(code_texts(c)))
            if all(p.search(joined + " " + text) for p in pats):
                other[cid] = (-sum(len(p.findall(text)) for p in pats), zoo.sort_key(cid))
    hits = sorted(named, key=named.get) + sorted(other, key=other.get)
    what = " ".join(words) + (" (%s)" % said if said else "")
    if not hits:
        print("No code has every word of %r in its name or text. Try fewer or other words; a word matches "
              "at the start of a word (stabil finds stabilizer), a quoted phrase as written." % what)
        print(footer(zoo))
        return
    print("%s match %r: %d by name, broader families first, then %d by text, most mentions first."
          % (plural(len(hits), "code"), what, len(named), len(other)))
    shown = hits if opts.get("--all") else hits[:SEARCH_SHOWN]
    for cid in shown:
        print("%s  %s%s  (%s)" % (cid, zoo.name(cid), "  [also: %s]" % also[cid] if cid in also else "", zoo.where(cid)))
        text = summary(zoo, cid, () if cid in named else pats)   # a text match: show where the words are
        if text:
            print("      " + text)
    if len(hits) > len(shown):
        print("(first %d of %d shown; --all lists them, or narrow with more words, --kingdom, --domain or --in ID)"
              % (len(shown), len(hits)))
    print(footer(zoo))


# ---------------------------------------------------------------- show

def hierarchy(zoo, cid):
    """'Quantum Domain > Qubit Kingdom > Qubit code [qubits_into_qubits] > ... > CID's name', as the
    code's page shows its primary hierarchy."""
    d, k = zoo.domain_of(cid), zoo.kingdom_of(cid)
    top = ([zoo.domains[d]["name"]] if d else []) + ([zoo.kingdoms[k]["name"]] if k else [])
    return " > ".join(top + ["%s [%s]" % (zoo.name(x), x) for x in reversed(zoo.chain(cid)[1:])] + [zoo.name(cid)])


FEATURES = [("rate", "features.rate", "Rate"), ("magic", "features.magic_scaling_exponent", "Magic"),
            ("encoding", "features.encoders", "Encoding"),
            ("transversal", "features.transversal_gates", "Transversal and Permutation-Based Gates"),
            ("gates", "features.general_gates", "Gates"), ("decoding", "features.decoders", "Decoding"),
            ("fault-tolerance", "features.fault_tolerance", "Fault Tolerance"),
            ("code-capacity-threshold", "features.code_capacity_threshold", "Code Capacity Threshold"),
            ("threshold", "features.threshold", "Threshold")]
TEXT_SECTIONS = ([("description", "description", "Description"), ("protection", "protection", "Protection")]
                 + FEATURES + [("realizations", "realizations", "Realizations"), ("notes", "notes", "Notes")])
RELATIONS = ["parents", "children", "cousins", "lists"]
SECTIONS = [s for s, _, _ in TEXT_SECTIONS] + RELATIONS + ["references"]
ALIASES = {"features": [s for s, _, _ in FEATURES], "relations": RELATIONS, "encoders": ["encoding"],
           "decoders": ["decoding"], "cousin": ["cousins"], "child": ["children"], "parent": ["parents"],
           "reference": ["references"], "refs": ["references"], "lists": ["lists"], "codelists": ["lists"]}


def numbering(sources):
    """Equation, figure and table numbers of a code page, in the order they appear."""
    numbers, counts = {}, {}
    for src in sources:
        for m in re.finditer(r"\\label\{((eq|figure|table):[^}]*)\}", src):
            if m.group(1) not in numbers:
                counts[m.group(2)] = counts.get(m.group(2), 0) + 1
                numbers[m.group(1)] = counts[m.group(2)]
    return numbers


def page(zoo, cid):
    """The code's page as {section: [(line, citation numbers)]} plus the Text that numbered it.
    Sections come in the site's order, so the citation numbers are the page's."""
    c = zoo.codes[cid]
    texts = [(key, path, title, field(c, path)) for key, path, title in TEXT_SECTIONS]
    parents = zoo.rel(cid, "parents")
    children = zoo.rel(cid, "children")   # in the order of the export, as the page lists them
    cousins = zoo.rel(cid, "cousins") + zoo.rel(cid, "cousin_of")
    sources = [c.get("introduced") or ""]
    for *_, v in texts:
        sources += v if isinstance(v, list) else [v or ""]
    sources += [r.get("detail") or "" for r in cousins + parents + children]
    text = Text(zoo, numbering([s for s in sources if isinstance(s, str)]))
    out = {"introduced": text.inline(c.get("introduced") or "")}
    out["introduced_refs"] = text.take()
    for key, path, title, value in texts:
        lines = []
        for item in (value if isinstance(value, list) else [value] if value else []):
            if not isinstance(item, str):
                continue
            for k, (b, cites) in enumerate(text.cited_blocks(item)):
                lead = ("- " if k == 0 else "  ") if isinstance(value, list) else ""
                lines.append(("  " + lead + b, cites))
            text.take()
        out[key] = (title, lines)

    def relation(r):
        detail = text.inline(r.get("detail") or "")
        return (r["code_id"], detail, text.take())

    out["cousins"] = ("Cousins", [relation(r) for r in cousins])
    out["parents"] = ("Parents", [relation(r) for r in parents])
    out["children"] = ("Children", [relation(r) for r in children])
    return out, text


def cmd_show(zoo, args, opts):
    if not args:
        raise Fail("give a code id, such as qubit_css")
    cid = zoo.code_id(args[0])
    wanted = []
    for s in args[1:]:
        key = s.lower()
        if key not in SECTIONS and key not in ALIASES:
            raise Fail("unknown section %r; one of: %s, or features, relations" % (s, " ".join(SECTIONS)))
        wanted += [x for x in ALIASES.get(key, [key]) if x not in wanted]
    full = bool(opts.get("--all") or wanted)
    c = zoo.codes[cid]
    parts, text = page(zoo, cid)
    print("%s  [%s]" % (zoo.name(cid), cid))
    print(code_url(cid))
    if isinstance(c.get("short_name"), str):
        print("Short name: %s" % zoo.plain.inline(c["short_name"]))
    alt = [zoo.plain.inline(a) for a in c.get("alternative_names") or [] if isinstance(a, str)]
    if alt:
        print("Alternative names: %s" % "; ".join(alt))
    print("Primary hierarchy: %s" % hierarchy(zoo, cid))
    if c.get("physical") or c.get("logical"):
        print("Physical space: %s; logical space: %s" % (c.get("physical") or "-", c.get("logical") or "-"))
    used = set()
    if parts["introduced"]:
        print("Introduced in: %s" % parts["introduced"])
        used |= parts["introduced_refs"]

    sections = []   # (section, heading, lines, size)
    for key, _, _ in TEXT_SECTIONS:
        title, lines = parts[key]
        if key in wanted and not lines:
            lines = [("  (not recorded in this export)", set())]
        if lines and (not wanted or key in wanted):
            items = sum(1 for line, _ in lines if line.startswith("  - "))
            sections.append((key, title, lines, plural(items, "item") if items else plural(len(lines), "paragraph")))
    for key in ("parents", "children", "cousins"):
        if wanted and key not in wanted:
            continue
        title, rels = parts[key]
        if key == "cousins":
            own = len(zoo.rel(cid, "cousins"))
            head = "Cousins (%d listed on this page%s)" % (
                own, ", %d more that list it" % (len(rels) - own) if len(rels) > own else "")
        else:
            head = "%s (%d)" % (title, len(rels))
        shown = rels if full else rels[:RELATIONS_SHOWN]
        lines = []
        for other, detail, cites in shown:
            note = (detail if full else cut(detail, DETAIL_CHARS)) if detail else ""
            lines.append(("  - %s [%s]%s" % (zoo.name(other), other, ": " + note if note else ""), cites))
        if len(rels) > len(shown):
            lines.append(("  (%d more: eczoo.py show %s %s)" % (len(rels) - len(shown), cid, key), set()))
        sections.append((key, head, lines or [("  (none)", set())], str(len(rels))))
    if not wanted or "lists" in wanted:
        member, unknown = zoo.lists_of(cid)
        head = "Member of code lists (%d%s)" % (len(member), "; %d lists use rules this script cannot check, see the "
                                                "page" % unknown if unknown else "")
        lines = [("  - %s [list %s]" % (zoo.list_title(lid), lid), set()) for lid in member]
        sections.append(("lists", head, lines or [("  (none)", set())], str(len(member))))
    refs = {}
    for key, n in text.cites.items():
        ref = zoo.refs.get(key)
        refs[n] = "  [%d] %s" % (n, zoo.quiet.inline(ref) if ref else key)
    # the budget counts the text and the references it brings in
    budget = None if full else SHOW_CHARS - sum(len(refs[n]) + 1 for n in used)
    left = []
    for key, head, lines, size in sections:
        if budget is not None and budget <= 0:
            left.append((key, "%s (%s)" % (head.split(" (")[0], size)))
            continue
        print()
        print(head)
        for k, (line, cites) in enumerate(lines):
            if budget is not None and budget <= 0:
                left.append((key, "the rest of %s (%d of %d lines)" % (head.split(" (")[0], len(lines) - k, len(lines))))
                break
            print(line)
            if budget is not None:
                budget -= len(line) + 1 + sum(len(refs[n]) + 1 for n in cites - used)
            used |= cites
    if left:
        print()
        print("(Left out to keep this short: %s. Print them with: eczoo.py show %s %s; --all prints everything.)"
              % ("; ".join(what for _, what in left), cid, " ".join(key for key, _ in left)))
    if "references" in wanted:
        used = set(text.cites.values())
    if used:
        print()
        every = used == set(text.cites.values())
        print("References" + ("" if every else " (those cited above: %d of the page's %d)" % (len(used), len(text.cites))))
        for n in sorted(used):
            print(refs[n])
    log = [e for e in (c.get("_meta") or {}).get("changelog") or [] if isinstance(e, dict)]
    people = []
    for entry in log:
        u = zoo.users.get(entry.get("user_id"))
        who = u["name"] if isinstance(u, dict) and isinstance(u.get("name"), str) else entry.get("user_id")
        if isinstance(who, str) and who not in people:
            people.append(who)
    print()
    if people:
        print("Page contributors (edit log): %s; last edit %s" % (", ".join(people), log[0].get("date", "?")))
    year = str(log[0].get("date", ""))[:4] if log else zoo.date[:4]
    print("Cite as: “%s”, The Error Correction Zoo (V. V. Albert & P. Faist, eds.), %s. %s, arXiv:%s"
          % (zoo.name(cid), year, code_url(cid), EPRINT))
    print("Text from the Error Correction Zoo, %s, licensed %s; keep this attribution and the licence when "
          "quoting, and share adaptations under the same licence. (export of %s)" % (code_url(cid), LICENCE, zoo.date))


# ---------------------------------------------------------------- hierarchy

def cmd_ancestors(zoo, args, opts):
    if len(args) != 1:
        raise Fail("ancestors takes one code id, such as qubit_css")
    cid = zoo.code_id(args[0])
    found = zoo.ancestors(cid)
    rows = sorted((x for x in found if x != cid), key=lambda x: (found[x], zoo.sort_key(x)))
    print("%s [%s]: %s" % (zoo.name(cid), cid, "descends from %s, its generalizations, nearest first"
                           % plural(len(rows), "code") if rows else "has no parent code"))
    print("Primary hierarchy: %s" % hierarchy(zoo, cid))
    shown = rows if opts.get("--all") else rows[:LIST_SHOWN]
    last = None
    for x in shown:
        if found[x] != last:
            last = found[x]
            print("Parents:" if last == 1 else "%d levels up:" % last)
        via = sorted(r["code_id"] for r in zoo.rel(x, "children") if found.get(r["code_id"]) == last - 1)
        print("  %s  %s  (%s)%s" % (x, zoo.name(x), zoo.where(x), "  parent of %s" % ", ".join(via[:3])
                                   + (" and %d more" % (len(via) - 3) if len(via) > 3 else "") if last > 1 else ""))
    if len(rows) > len(shown):
        print("(first %d of %d shown; --all lists them)" % (len(shown), len(rows)))
    print(footer(zoo))


def cmd_descendants(zoo, args, opts):
    if len(args) != 1:
        raise Fail("descendants takes one code id, such as qldpc")
    cid = zoo.code_id(args[0])
    depth = opts.get("--depth")
    if depth is not None:
        if not re.fullmatch(r"[0-9]+", depth) or int(depth) < 1:
            raise Fail("--depth takes a whole number of levels, 1 or more")
        depth = int(depth)
    test, said = scope(zoo, opts.get("--kingdom"), opts.get("--domain"))
    found = zoo.descendants(cid)
    rows = sorted((x for x, (d, _) in found.items() if (depth is None or d <= depth) and test(x)),
                  key=lambda x: (found[x][0], zoo.sort_key(x)))
    limits = [w for w in ("at most %s down" % plural(depth, "level") if depth else "", said) if w]
    print("%s [%s]: %s descend from it (its special cases)%s." % (
        zoo.name(cid), cid, plural(len(found), "code"),
        "; %d of them %s" % (len(rows), " and ".join(limits)) if limits else ""))
    shown = rows if opts.get("--all") else rows[:LIST_SHOWN]
    last = None
    for x in shown:
        d, via = found[x]
        if d != last:
            last = d
            print("Children:" if d == 1 else "%d levels down:" % d)
        print("  %s  %s  (%s)%s" % (x, zoo.name(x), zoo.where(x), "  child of %s" % via if d > 1 else ""))
    if len(rows) > len(shown):
        print("(first %d of %d shown; --all lists them, or use --depth N, --kingdom or --domain)" % (len(shown), len(rows)))
    print(footer(zoo))


# ---------------------------------------------------------------- version

def cmd_version(zoo):
    s = zoo.state
    print("Error Correction Zoo export of %s (%s), downloaded %s, last checked %s" % (
        zoo.date, s.get("modified") or "no Last-Modified header", stamp(s.get("fetched")), stamp(s.get("checked"))))
    print("%d codes, %d kingdoms, %d domains, %d code lists, %d references" % (
        len(zoo.codes), len(zoo.kingdoms), len(zoo.domains), len(zoo.lists), zoo.ncites))
    print("source: %s (%s bytes of JSON); cache: %s" % (URL, s.get("bytes", "?"), cache_path(s)))
    print("editors: Victor V. Albert and Philippe Faist, with many contributors; text licensed %s" % LICENCE)
    print("cite the zoo: @book{ErrorCorrectionZoo, title={The Error Correction Zoo}, year={%s}, "
          "editor={Victor V. Albert and Philippe Faist}, eprint={%s}, doi={10.48550/arXiv.%s}, "
          "url={https://errorcorrectionzoo.org/}}" % (zoo.date[:4], EPRINT, EPRINT))


# ---------------------------------------------------------------- command line

COMMANDS = ("search", "show", "ancestors", "descendants", "version", "refresh")
VALUED = {"--kingdom": ("search", "descendants"), "--domain": ("search", "descendants"), "--in": ("search",),
          "--depth": ("descendants",)}


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    cmd, rest, opts = argv[0], list(argv[1:]), {}
    if "--all" in rest:
        opts["--all"] = True
        rest = [a for a in rest if a != "--all"]
    for flag, where in VALUED.items():
        if rest.count(flag) > 1:
            raise Fail("give %s once" % flag)
        if flag in rest:
            if cmd not in where:
                raise Fail("%s goes with %s" % (flag, " and ".join(where)))
            i = rest.index(flag)
            if i + 1 >= len(rest) or rest[i + 1].startswith("--") or not rest[i + 1].strip():
                raise Fail("%s takes a value" % flag)
            opts[flag] = rest[i + 1]
            del rest[i:i + 2]
    unknown = [a for a in rest if a.startswith("--")]
    if unknown:
        raise Fail("unknown option %s" % unknown[0])
    if cmd in ("version", "refresh") and rest:
        raise Fail("%s takes no arguments" % cmd)
    if opts.get("--all") and cmd in ("version", "refresh"):
        raise Fail("--all does not go with %s" % cmd)
    data, state = zoo_data(force=(cmd == "refresh"))
    zoo = Zoo(data, state)
    if cmd in ("version", "refresh"):
        cmd_version(zoo)
    elif cmd == "search":
        cmd_search(zoo, rest, opts)
    elif cmd == "show":
        cmd_show(zoo, rest, opts)
    elif cmd == "ancestors":
        cmd_ancestors(zoo, rest, opts)
    else:
        cmd_descendants(zoo, rest, opts)
    return 0


if __name__ == "__main__":
    try:
        status = main(sys.argv[1:])
        sys.stdout.flush()
    except Fail as e:
        print("eczoo.py: %s" % e, file=sys.stderr)
        status = 1
    except BrokenPipeError:   # the reader (such as head) stopped early
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        status = 0
    sys.exit(status)
