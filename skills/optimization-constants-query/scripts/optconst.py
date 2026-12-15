#!/usr/bin/env python3
# Modified for Agent Workbench: refer to the Erdős problems skill without assuming its location.
# Modified for Agent Workbench: use native file locking on Windows as well as POSIX.
"""Look up the best known upper and lower bounds on optimization constants in mathematics, as
recorded in the curated repository "Optimization Constants in Mathematics"
(github.com/teorth/optimizationproblems). Standard library only.

    optconst.py list [--all]              every constant: id, name, and the best lower and upper
                                          bounds in the README table; first 60 unless --all
    optconst.py search WORD ... [--all]   constants whose name, definition or page contains
                                          every WORD, names first; first 20 unless --all
    optconst.py show ID [--all]           one constant: definition, the tables of upper and lower
                                          bounds (bound, reference, comments), the references
                                          they cite, its Recent progress entries and the Erdos
                                          problems its page mentions; long parts are cut
                                          unless --all
    optconst.py propose ID                how to propose a better bound for ID: the
                                          repository's rules; submits nothing
    optconst.py cite [ID]                 the BibTeX entry the repository asks for
    optconst.py refresh                   check GitHub for a newer commit now

ID: 9a, 9 (a family number alone means its letter a), C_9, C_{9a}, C9a, constants/9a.md or
https://teorth.github.io/optimizationproblems/constants/9a.html. A WORD matches at the start of a
word, ignoring case, accents and LaTeX backslashes (erdos finds Erdős, pi finds $\\pi$); quote a
phrase.

Text is printed as Markdown with LaTeX math, without the Markdown escapes \\_ \\* \\| \\\\ that the
pages need in inline math (C\\_{9} on the page is printed C_{9}).

Data: one request to GitHub's API (api.github.com) for the newest commit of main, then the
archive of that commit from codeload.github.com (about 0.3 MB), checked (gzip checksum, the
commit id git records in the archive, the README table and the constant pages) and cached under
$XDG_CACHE_HOME/open-math-skills/optimization-constants/. A newer commit is looked for at most
once a day; after a failed check, the cached copy is used for an hour before the next attempt.
"""
import contextlib
import datetime
import email.utils
import gzip
import http.client
import io
import json
import math
import os
import re
import sys
import tarfile
import time
import unicodedata
import urllib.error
import urllib.request
import zlib
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    import msvcrt

    fcntl = None

API = "https://api.github.com/repos/teorth/optimizationproblems/commits/main"
ARCHIVE = "https://codeload.github.com/teorth/optimizationproblems/tar.gz/%s"
SITE = "https://teorth.github.io/optimizationproblems"
GITHUB = "https://github.com/teorth/optimizationproblems"
AGENT = "open-math-skills/1.0 (optimization-constants-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "open-math-skills" / "optimization-constants"
ERDOS = "python -X utf8 scripts/erdos.py show %s"
SNAPSHOT_VERSION = 1
CHECK_EVERY = 86400          # look for a newer commit once a day
RETRY_AFTER_FAILURE = 3600   # after a failed check, use the cached copy for an hour
MAX_ARCHIVE = 50 * 2 ** 20   # the archive is about 0.3 MB; refuse anything this large
MAX_FILE = 5 * 2 ** 20
MIN_CONSTANTS = 60           # fewer README rows or pages means the archive is not what we expect
LIST_SHOWN, SEARCH_SHOWN = 60, 20
COMMENT_CHARS, DESCRIPTION_LINES, COMMENT_LINES, NOTE_LINES = 240, 40, 15, 6
HEX40 = re.compile(r"[0-9a-f]{40}")


class Fail(Exception):
    pass


def warn(message):
    print("optconst.py: %s" % message, file=sys.stderr)


# ---------------------------------------------------------------- network

def retry_after(value):
    value = (value or "").strip()
    if value.isdigit():
        return int(value)
    try:
        return max(0, email.utils.parsedate_to_datetime(value).timestamp() - time.time())
    except (ValueError, TypeError, OverflowError, OSError):
        return 0


def github_message(body):
    try:
        d = json.loads(body.decode("utf-8"))
        return str(d.get("message", ""))[:200] if isinstance(d, dict) else ""
    except (ValueError, UnicodeError):
        return ""


def get(url, tries=3, timeout=60, limit=MAX_ARCHIVE):
    """The body of URL. Retries timeouts, 429 and 5xx a bounded number of times; reports a
    Retry-After over 30 seconds and GitHub's spent API allowance instead of waiting."""
    host = url.split("/")[2]
    for i in range(tries):
        delay = 2 * (i + 1)
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": AGENT, "Accept": "application/vnd.github+json" if host == "api.github.com" else "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read(limit + 1)
            if len(data) > limit:
                raise Fail("%s sent more than %d MB, far more than expected; not used" % (url, limit // 2 ** 20))
            return data
        except urllib.error.HTTPError as e:
            try:
                body = e.read(4096)
            except (OSError, http.client.HTTPException, AttributeError):   # AttributeError: no body at all
                body = b""
            headers = e.headers or {}
            detail = github_message(body)
            detail = ": " + detail if detail else ""
            if e.code == 404:
                raise Fail("not found: %s%s" % (url, detail))
            if e.code in (403, 429) and headers.get("X-RateLimit-Remaining") == "0":
                reset = headers.get("X-RateLimit-Reset", "")
                when = time.strftime(" at %H:%M UTC", time.gmtime(int(reset))) if reset.isdigit() else ""
                raise Fail("GitHub's API allowance for this address is used up (60 requests an hour without a "
                           "token); it renews%s" % when)
            wait = retry_after(headers.get("Retry-After"))
            if wait > 30 or (wait and i == tries - 1):
                raise Fail("HTTP %s from %s; retry after at least %d seconds" % (e.code, host, math.ceil(wait)))
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise Fail("HTTP %s from %s%s" % (e.code, url, detail))
            delay = max(delay, wait)
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise Fail("cannot reach %s: %s" % (host, getattr(e, "reason", e)))
        time.sleep(delay)


def head_commit():
    """(sha, committer date) of the newest commit of main: one request to GitHub's API."""
    try:
        d = json.loads(get(API, tries=1, timeout=30, limit=MAX_FILE).decode("utf-8"))
        sha, date = d["sha"], d["commit"]["committer"]["date"]
    except (ValueError, UnicodeError, KeyError, TypeError) as e:
        raise Fail("unexpected answer from GitHub's API about the newest commit (%s)" % type(e).__name__)
    if not (isinstance(sha, str) and HEX40.fullmatch(sha)) or not (
            isinstance(date, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", date, re.A)):
        raise Fail("unexpected commit id or date from GitHub's API")
    return sha, date


def check_shape(files):
    """Raise Fail unless FILES look like the repository: the README table and enough pages."""
    if "README.md" not in files:
        raise Fail("the archive has no README.md")
    rows = readme_rows(files["README.md"])
    pages = [p for p in files if p.startswith("constants/")]
    with_tables = [p for p in pages if re.search(r"^## *Known (upper|lower) bounds", files[p], re.M)]
    if len(rows) < MIN_CONSTANTS or len(with_tables) < MIN_CONSTANTS:
        raise Fail("the archive has %d README rows and %d constant pages with bound tables, fewer than the %d "
                   "expected: the repository's form has changed" % (len(rows), len(with_tables), MIN_CONSTANTS))


def read_archive(raw, top, sha=None):
    """The README, CONTRIBUTING and constants/*.md from a codeload archive whose files sit under
    TOP/. A cut or damaged transfer fails the gzip checksum; the commit is the one git archive
    records in the tar header, and must be SHA when SHA is given."""
    if raw[:2] != b"\x1f\x8b":
        raise Fail("GitHub did not send a gzip archive (%r...)" % raw[:40])
    files, mtime = {}, None
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:
            with tarfile.open(fileobj=z, mode="r|") as tf:
                for m in tf:
                    head, _, path = m.name.partition("/")
                    if head != top:
                        raise Fail("the archive holds %s, not %s" % (head, top))
                    wanted = path in ("README.md", "CONTRIBUTING.md") or re.fullmatch(
                        r"constants/[0-9]+[a-z]\.md", path, re.A)
                    if not m.isfile() or not wanted:
                        continue
                    if m.size > MAX_FILE:
                        raise Fail("%s in the archive is unexpectedly large (%d bytes)" % (path, m.size))
                    files[path] = tf.extractfile(m).read().decode("utf-8")
                    mtime = m.mtime
                commit = tf.pax_headers.get("comment", "")
            while z.read(65536):   # tarfile stops at the end-of-archive block; gzip checks its trailer at EOF
                pass
    except (tarfile.TarError, EOFError, zlib.error, OSError, UnicodeDecodeError) as e:
        raise Fail("the archive from GitHub is damaged or incomplete (%s)" % e)
    if not HEX40.fullmatch(commit):
        raise Fail("the archive does not record its commit")
    if sha and commit != sha:
        raise Fail("the archive is of commit %s, not %s" % (commit[:7], sha[:7]))
    check_shape(files)
    date = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(mtime)) if mtime else ""
    return {"version": SNAPSHOT_VERSION, "commit": commit, "date": date, "files": files}


def fetch(snap):
    """The newest snapshot, or SNAP itself when its commit is still the newest. One API request;
    when the API gives no answer, the commit is read from the archive of the branch instead."""
    try:
        sha, date = head_commit()
        why = None
    except Fail as e:
        sha, date, why = None, None, e
    if sha and snap and sha == snap["commit"]:
        return snap
    try:
        raw = get(ARCHIVE % (sha or "refs/heads/main"), tries=2, timeout=120)
    except Fail as e:
        raise Fail("%s; and the archive: %s" % (why, e) if why else str(e))
    new = read_archive(raw, "optimizationproblems-" + (sha or "main"), sha)
    if why:
        warn("GitHub's API gave no commit (%s); read the newest commit of main from its archive" % why)
    else:
        new["date"] = date
    if snap and new["commit"] == snap["commit"]:
        return snap
    return new


# ---------------------------------------------------------------- cache

def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None


def read_snapshot():
    d = read_json(CACHE / "snapshot.json")
    if not (isinstance(d, dict) and d.get("version") == SNAPSHOT_VERSION and isinstance(d.get("commit"), str)
            and HEX40.fullmatch(d["commit"]) and isinstance(d.get("date"), str) and isinstance(d.get("files"), dict)
            and all(isinstance(k, str) and isinstance(v, str) for k, v in d["files"].items())):
        return None
    try:
        check_shape(d["files"])
    except Fail:
        return None
    return d


def write_atomic(path, text):
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)   # never leave a half-written file for another process to read


def moment(t, now):
    """T when it is a usable past timestamp, else None."""
    return t if type(t) in (int, float) and 0 < t <= now + 60 else None


def day(snap):
    return snap["date"][:10] or "?"


@contextlib.contextmanager
def locked():
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "refresh.lock").open("a+b") as f:
        if fcntl is not None:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        else:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        yield


def snapshot(force=False):
    """The cached snapshot, refreshed when a day has passed since the last check, or now with FORCE.
    A failed refresh keeps the previous copy."""
    try:
        with locked():
            return refreshed(force)
    except OSError as e:
        snap = read_snapshot()
        if snap:
            if force:
                raise Fail("cannot check GitHub through the cache directory %s (%s). The cached copy "
                           "at commit %s of %s stays in use." % (CACHE, e, snap["commit"][:7], day(snap))) from e
            warn("cannot use the cache directory %s (%s); using its copy at commit %s of %s"
                 % (CACHE, e, snap["commit"][:7], day(snap)))
            return snap
        warn("cannot write the cache directory %s (%s); downloading for this run only" % (CACHE, e))
        return fetch(None)


def refreshed(force):
    snap = read_snapshot()
    state = read_json(CACHE / "state.json")
    state = state if isinstance(state, dict) else {}
    now = time.time()
    checked, failed = moment(state.get("checked"), now), moment(state.get("failed"), now)
    if snap and not force:
        if checked and now - checked < CHECK_EVERY and state.get("commit") == snap["commit"]:
            return snap
        if failed and now - failed < RETRY_AFTER_FAILURE:
            warn("the last check of GitHub failed %s ago (%s); using the cached copy at commit %s of %s "
                 "(optconst.py refresh tries again now)" % (plural(int((now - failed) // 60), "minute"),
                                                             state.get("error", "?"), snap["commit"][:7], day(snap)))
            return snap
    try:
        new = fetch(snap)
    except Fail as e:
        save(CACHE / "state.json", dict(state, failed=now, error=str(e)))
        if snap:
            if force:
                raise Fail("the check failed (%s). The cached copy at commit %s of %s stays in use."
                           % (e, snap["commit"][:7], day(snap))) from e
            last = time.strftime("%Y-%m-%d", time.gmtime(checked)) if checked else "?"
            warn("could not check GitHub for a newer commit (%s); using the cached copy at commit %s of %s, "
                 "last checked %s" % (e, snap["commit"][:7], day(snap), last))
            return snap
        raise Fail("could not download the repository from GitHub: %s" % e)
    if new is not snap:
        save(CACHE / "snapshot.json", new)
    save(CACHE / "state.json", {"checked": now, "commit": new["commit"]})
    return new


def save(path, value):
    """Write VALUE as JSON to PATH atomically; a cache that cannot be written only costs a warning."""
    try:
        write_atomic(path, json.dumps(value, ensure_ascii=False))
    except OSError as e:
        warn("could not write %s (%s); the next run downloads again" % (path, e))


# ---------------------------------------------------------------- Markdown

ESCAPE = re.compile(r"\\([\\_*|])")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")   # terminal control characters in fetched text
SEPARATOR = re.compile(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?")


def unescape(text):
    """TEXT with the Markdown escapes the pages put in inline math removed outside $$...$$ and
    `code`: \\_ \\* \\| and \\\\ (C\\_{9} becomes C_{9}, \\\\{ becomes \\{). Other backslashes are
    kept, since in LaTeX they mean something (\\{ stays \\{, though the site would drop it)."""
    parts = re.split(r"(\$\$.*?\$\$|`[^`\n]*`)", CONTROL.sub("", text), flags=re.S)
    return "".join(p if i % 2 else ESCAPE.sub(r"\1", p) for i, p in enumerate(parts))


def cells(line):
    """The cells of a Markdown table row, split at unescaped |."""
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    out, cur, i = [], "", 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            cur += s[i:i + 2]
            i += 2
            continue
        if s[i] == "|":
            out.append(cur.strip())
            cur = ""
        else:
            cur += s[i]
        i += 1
    out.append(cur.strip())
    return out


def one_line(text):
    return re.sub(r"\s+", " ", text).strip()


def short(text, width):
    text = one_line(text)
    return text if len(text) <= width else text[:width - 1] + "…"


def fold(text):
    """Lowercase words without accents, LaTeX backslashes or link targets, for searching."""
    s = re.sub(r"\]\([^)\s]*\)", "] ", unescape(text))
    s = re.sub(r"https?://\S+", " ", s).replace("\\", " ")
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()
    return " " + re.sub(r"[\W_]+", " ", s).strip() + " "


def page_order(pid):
    m = re.match(r"([0-9]+)([a-z]*)", pid)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 9, pid)


def page_id(text):
    """The page id (9a) of an ID as the user writes it: 9a, 9, C_9, C_{9a}, C\\_{9a}, $C_{9a}$,
    constants/9a.md or the page's URL."""
    s = text.strip()
    if "/" in s:
        if "optimizationproblems" not in s and not s.startswith("constants/"):
            raise Fail("not a page of the optimization constants repository: %r" % text)
        s = s.rstrip("/").rsplit("/", 1)[-1]
        s = re.sub(r"\.(html|md)$", "", s)
    s = re.sub(r"^\$?\s*[Cc]\s*(\\?_)?\s*\{?", "", s)
    s = re.sub(r"\}?\s*\$?$", "", s)
    m = re.fullmatch(r"([0-9]{1,4})([A-Za-z]?)", s, re.A)
    if not m or int(m.group(1)) == 0:
        raise Fail("not a constant id: %r (a number with an optional letter, such as 9a, 1b or C_{17b})" % text)
    return "%d%s" % (int(m.group(1)), m.group(2).lower() or "a")


def readme_rows(text):
    """The README's table of constants: [{label, page, name, lower, upper}] in table order."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip().startswith("|") and [c.lower() for c in cells(line)][:4] == [
                "number", "description", "best lower bound", "best upper bound"]:
            break
    else:
        raise Fail("the README has no table of constants (Number | Description | Best lower bound | Best upper bound)")
    rows = []
    for line in lines[i + 1:]:
        if not line.strip().startswith("|"):
            break
        if SEPARATOR.fullmatch(line.strip()):
            continue
        c = cells(line) + ["", "", ""]
        m = re.match(r"\[([^\]]+)\]\(([^)]*)\)", c[0])
        label = (m.group(1) if m else c[0]).strip()
        p = re.search(r"constants/([0-9]+[a-z])\.(?:html|md)", c[0])
        try:
            page = p.group(1) if p else page_id(label)
        except Fail:
            continue
        rows.append({"label": label, "page": page, "name": c[1], "lower": c[2], "upper": " | ".join(x for x in c[3:] if x)})
    return rows


def heading_sections(text, level=2):
    """[(title, [lines])] for the headings of TEXT at LEVEL or above, outside fenced code."""
    out, fence = [("", [])], False
    for line in text.splitlines():
        if re.match(r"\s*(```|~~~)", line):
            fence = not fence
        m = None if fence else re.match(r"(#{1,%d})\s+(.*?)\s*#*\s*$" % level, line)
        if m:
            out.append((m.group(2).strip(), []))
        else:
            out[-1][1].append(line)
    return out


MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
DATE = re.compile(r"\b([0-9]{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? ([0-9]{4})\b", re.A)


def recent_entries(text):
    """The README's Recent progress list: [{n, ids, kind, date, text}], date being the latest
    "D Mon YYYY" written in the entry outside link targets ("" when none)."""
    body = next((b for t, b in heading_sections(text) if t.lower() == "recent progress"), [])
    items, cur = [], None
    for line in body:
        if re.match(r"\s*[-*] ", line):
            cur = [line.strip()[2:]]
            items.append(cur)
        elif line.strip() and cur is not None:
            cur.append(line.strip())
    out = []
    for n, parts in enumerate(items):
        t = " ".join(parts)
        ids = []
        for pid in re.findall(r"constants/([0-9]+[a-z])\.(?:html|md)", t):
            if pid not in ids:
                ids.append(pid)
        kind = re.search(r"\*\*(.+?)\*\*", t)
        body = t[kind.end():].strip() if kind else t
        dates = []
        for d, mon, y in DATE.findall(re.sub(r"\]\([^)]*\)", "]", t)):
            try:
                dates.append(datetime.date(int(y), MONTHS[mon.lower()], int(d)).isoformat())
            except ValueError:
                pass
        out.append({"n": n, "ids": ids, "kind": kind.group(1).strip().rstrip(":") if kind else "",
                    "date": max(dates) if dates else "", "text": body})
    return out


BOUNDS = {"known upper bounds": "upper", "known lower bounds": "lower"}
COMMENTS = ("additional comments and links", "additional comments", "further remarks")


def bound_table(lines):
    """(rows, notes): the rows of a bound table as {bound, ref, comment}, and the prose around it."""
    rows, notes, table = [], [], []
    for line in lines:
        s = line.strip()
        if s.startswith("|"):
            table.append(s)
        elif s and not re.fullmatch(r"-{3,}|\*{3,}|_{3,}", s):
            notes.append(s)
    if len(table) > 1 and SEPARATOR.fullmatch(table[1]):
        table = table[2:]   # the header and its separator
    for s in table:
        if SEPARATOR.fullmatch(s):
            continue
        c = cells(s) + ["", ""]
        rows.append({"bound": c[0], "ref": c[1], "comment": " | ".join(x for x in c[2:] if x)})
    return rows, notes


def references(lines):
    """[(key, text)] from a References list: "- [KEY] ...", "- **[KEY]** ..." or
    '- <a id="KEY"></a>**[KEY]** ...', with their continuation lines."""
    refs = []
    for line in lines:
        s = line.strip()
        if re.match(r"[-*] ", s):
            item = s[2:].strip()
            m = re.match(r'(?:<a id="[^"]*"></a>\s*)?(?:\*\*)?\[([^\]]+)\](?:\*\*)?(?!\()', item)
            refs.append([m.group(1).strip() if m else "", item])
        elif s and refs:
            refs[-1][1] += " " + s
    return [tuple(r) for r in refs]


def trim(lines):
    lines = [l.rstrip() for l in lines]
    while lines and (not lines[0].strip() or re.fullmatch(r"-{3,}", lines[0].strip())):
        lines.pop(0)
    while lines and (not lines[-1].strip() or re.fullmatch(r"-{3,}", lines[-1].strip())):
        lines.pop()
    return lines


def parse_page(text):
    """A constant page as {title, description, upper, lower, comments, references, notes, other}."""
    page = {"title": "", "description": [], "upper": ([], []), "lower": ([], []), "comments": [],
            "references": [], "notes": [], "other": []}
    sections = heading_sections(text)
    for i, (title, lines) in enumerate(sections):
        key = title.lower()
        if i == 0:
            continue
        if i == 1 and key not in BOUNDS and key != "description of constant" and key not in COMMENTS:
            page["title"] = title   # the page's heading (a few pages use ## for it)
            continue
        if key == "description of constant":
            page["description"] = trim(lines)
        elif key in BOUNDS:
            page[BOUNDS[key]] = bound_table(lines)
        elif key in COMMENTS:
            page["comments"] += trim(lines)
        elif key == "references":
            page["references"] = references(lines)
        elif key == "contribution notes":
            page["notes"] = trim(lines)
        else:
            page["other"].append((title, trim(lines)))
    return page


ERDOS_REF = re.compile(r"erdosproblems\.com/(?:forum/thread/)?([0-9]{1,5})\b"
                       r"|Erd(?:ő|o|\\H\{o\}|\\H o)s [Pp]roblems? (?:#|\\#|No\.? ?|number )?([0-9]{1,5})\b")


def erdos_numbers(text):
    return sorted({int(a or b) for a, b in ERDOS_REF.findall(text)})


# ---------------------------------------------------------------- the data

class Data:
    def __init__(self, snap):
        self.snap, self.files = snap, snap["files"]
        self.rows = readme_rows(self.files["README.md"])
        self.row = {}
        for r in self.rows:
            self.row.setdefault(r["page"], r)
        pages = {p[len("constants/"):-len(".md")] for p in self.files if p.startswith("constants/")}
        self.ids = sorted(pages | set(self.row), key=page_order)
        self.recent = recent_entries(self.files["README.md"])
        self._pages = {}

    def text(self, pid):
        return self.files.get("constants/%s.md" % pid)

    def page(self, pid):
        if pid not in self._pages:
            t = self.text(pid)
            self._pages[pid] = parse_page(t) if t is not None else None
        return self._pages[pid]

    def label(self, pid):
        r = self.row.get(pid)
        return "C_" + (r["label"] if r else pid)

    def name(self, pid):
        r, p = self.row.get(pid), self.page(pid)
        return unescape(r["name"] if r and r["name"] else (p["title"] if p else "")) or "?"

    def bounds(self, pid):
        r = self.row.get(pid)
        if not r:
            return "not in the README table"
        return "lower %s; upper %s" % (unescape(r["lower"]) or "?", unescape(r["upper"]) or "?")

    def known(self, pid):
        if pid in self.ids:
            return pid
        family = [i for i in self.ids if page_order(i)[0] == page_order(pid)[0]]
        raise Fail("no constant %s at commit %s (%d constants, %s to %s)%s; find one by words: optconst.py search WORD"
                   % (pid, self.snap["commit"][:7], len(self.ids), self.ids[0], self.ids[-1],
                      "; family %d has %s" % (page_order(pid)[0], ", ".join(family)) if family else ""))

    def footer(self):
        return ("(data: %s at commit %s of %s; the site does not certify these bounds)"
                % (GITHUB, self.snap["commit"][:7], day(self.snap)))


def plural(n, one):
    return "%d %s%s" % (n, one, "" if n == 1 else "s")


def line_of(data, pid):
    return "%-4s %-7s %s  [%s]" % (pid, data.label(pid), data.name(pid), data.bounds(pid))


def cmd_list(data, every):
    shown = data.ids if every else data.ids[:LIST_SHOWN]
    print("%d constants (%d rows in the README table); best bounds from that table:" % (len(data.ids), len(data.rows)))
    for pid in shown:
        print(line_of(data, pid) + ("" if data.text(pid) is not None else "  (no page at this commit)"))
    if len(shown) < len(data.ids):
        print("(first %d of %d shown; --all lists them, or optconst.py search WORD)" % (len(shown), len(data.ids)))
    print(data.footer())


def cmd_search(data, words, every):
    queries = [fold(w).strip() for w in words]
    queries = [q for q in queries if q]
    if not queries:
        raise Fail("give at least one word, such as: optconst.py search sidon")
    tiers = ([], [], [])
    for pid in data.ids:
        p = data.page(pid)
        r = data.row.get(pid, {})
        name = fold(" ".join((r.get("name", ""), p["title"] if p else "")))
        desc = name + fold("\n".join(p["description"])) if p else name
        whole = desc + fold(data.text(pid) or "")
        for tier, text in enumerate((name, desc, whole)):
            if all(" " + q in text for q in queries):
                tiers[tier].append(pid)
                break
    hits = tiers[0] + tiers[1] + tiers[2]
    what = " ".join(words)
    if not hits:
        print("No constant has every word of %r on its page. Try fewer or other words (a word matches at the "
              "start of a word), or optconst.py list --all." % what)
        print(data.footer())
        return
    print("%s %r: %d by name, %d by definition, %d elsewhere on the page (bounds, comments, references)." % (
        "1 constant matches" if len(hits) == 1 else "%d constants match" % len(hits), what,
        len(tiers[0]), len(tiers[1]), len(tiers[2])))
    for pid in hits if every else hits[:SEARCH_SHOWN]:
        print(line_of(data, pid) + ("" if pid in tiers[0] else "  (%s)" % ("definition" if pid in tiers[1] else "page")))
    if len(hits) > SEARCH_SHOWN and not every:
        print("(first %d of %d shown; --all lists them, or add words)" % (SEARCH_SHOWN, len(hits)))
    print(data.footer())


def cited_keys(page):
    text = " ".join(r["ref"] + " " + r["comment"] for side in ("upper", "lower") for r in page[side][0])
    text += " " + " ".join(page["description"] + page["comments"])
    keys = set()
    for inside in re.findall(r"\[([^\[\]]+)\]", text):
        keys.update(k.strip().strip("*").strip() for k in re.split(r"[,;]", inside))
    return keys


def entry_line(e):
    return "%-10s %s  %s\n    %s" % (e["date"] or "undated", ",".join(e["ids"]) or "-", unescape(e["kind"]),
                                     unescape(e["text"]))


def cmd_show(data, pid, every):
    page, r = data.page(pid), data.row.get(pid)
    cut = []
    print("%s (%s): %s" % (data.label(pid), pid, data.name(pid)))
    print("page:    %s/constants/%s.html" % (SITE, pid))
    print("source:  %s/blob/%s/constants/%s.md" % (GITHUB, data.snap["commit"], pid))
    print("history: %s/commits/main/constants/%s.md" % (GITHUB, pid))
    print("best bounds in the README table: %s" % data.bounds(pid))
    if r and "*" in r["lower"] + r["upper"]:
        print("  (* marks a bound whose verification is currently minimal; in \"a (b*)\", b is the better bound "
              "with that mark and a the best without it)")
    if page is None:
        print("\nThe README lists %s but the repository has no page constants/%s.md at this commit." % (pid, pid))
        print(data.footer())
        return
    if page["title"] and one_line(unescape(page["title"])) != data.name(pid):
        print("page title: %s" % unescape(page["title"]))
    desc = unescape("\n".join(page["description"])).splitlines()
    print("\nDefinition (from the page; Markdown with LaTeX):")
    for line in desc if every else desc[:DESCRIPTION_LINES]:
        print("  " + line if line.strip() else "")
    if len(desc) > DESCRIPTION_LINES and not every:
        cut.append("%d lines of the definition" % (len(desc) - DESCRIPTION_LINES))
    for side in ("upper", "lower"):
        rows, notes = page[side]
        print("\nKnown %s bounds (%s, in the page's order: oldest first, superseded rows kept):" % (side, plural(len(rows), "row")))
        long_comments = 0
        for row in rows:
            comment = unescape(row["comment"])
            if not every and len(one_line(comment)) > COMMENT_CHARS:
                long_comments += 1
                comment = short(comment, COMMENT_CHARS)
            print("  %s | %s | %s" % (unescape(row["bound"]), unescape(row["ref"]), one_line(comment)))
        for note in notes:
            print("  note: %s" % unescape(note))
        if long_comments:
            cut.append("the end of %s" % plural(long_comments, "long %s-bound comment" % side))
    mine = [e for e in data.recent if pid in e["ids"]]
    if mine:
        print("\nRecent progress entries in the README for %s (%d):" % (pid, len(mine)))
        for e in sorted(mine, key=lambda e: e["date"], reverse=True):
            print("  " + entry_line(e).replace("\n", "\n  "))
    nums = erdos_numbers((data.text(pid) or "") + " " + (r["name"] if r else ""))
    if nums:
        print("\nErdős problems this page mentions: %s. For the statement, status and prize, run "
              "%s from the installed erdos-problems-query skill directory."
              % (", ".join("#%d" % n for n in nums), ERDOS % nums[0]))
    comments = unescape("\n".join(page["comments"])).splitlines()
    if comments:
        print("\nAdditional comments:")
        for line in comments if every else comments[:COMMENT_LINES]:
            print("  " + line if line.strip() else "")
        if len(comments) > COMMENT_LINES and not every:
            cut.append("%d lines of additional comments" % (len(comments) - COMMENT_LINES))
    refs = page["references"]
    keys = cited_keys(page)
    chosen = refs if every or not any(k for k, _ in refs) else [ref for ref in refs if ref[0] in keys]
    print("\nReferences%s (%d of %d):" % ("" if chosen is refs else " cited in the bounds, definition or comments",
                                         len(chosen), len(refs)))
    for _, text in chosen:
        print("  - " + one_line(unescape(text)))
    if len(chosen) < len(refs):
        cut.append(plural(len(refs) - len(chosen), "other reference"))
    for title, lines in page["other"]:
        if every:
            print("\n%s:" % unescape(title))
            for line in unescape("\n".join(lines)).splitlines():
                print("  " + line if line.strip() else "")
        else:
            cut.append("the section %r (%d lines)" % (unescape(title), len(lines)))
    notes = unescape("\n".join(page["notes"])).splitlines()
    if notes:
        print("\nContribution notes (how the page was prepared, including AI use):")
        for line in notes if every else notes[:NOTE_LINES]:
            print("  " + line if line.strip() else "")
        if len(notes) > NOTE_LINES and not every:
            cut.append("%d lines of contribution notes" % (len(notes) - NOTE_LINES))
    if cut:
        print("\n(cut: %s; --all expands these sections. Use the pinned source URL for the original page.)"
              % "; ".join(cut))
    print("\n" + data.footer() + " Cite: optconst.py cite %s" % pid)


def contributing_section(text, title):
    """The section of CONTRIBUTING.md under the heading TITLE, up to the next heading of its level or
    above, or None."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"(#+)\s+(.*?)\s*$", line)
        if m and m.group(2).lower().startswith(title.lower()):
            out = []
            for nxt in lines[i + 1:]:
                n = re.match(r"(#+)\s", nxt)
                if n and len(n.group(1)) <= len(m.group(1)):
                    break
                out.append(nxt)
            return "\n".join(trim(out))
    return None


def cmd_propose(data, pid):
    """How to propose a better bound for PID."""
    contributing = data.files.get("CONTRIBUTING.md", "")
    url = "%s/blob/%s/CONTRIBUTING.md" % (GITHUB, data.snap["commit"])
    r = data.row.get(pid)
    print("To propose a better bound for %s (%s):" % (data.label(pid), data.name(pid)))
    print("- edit constants/%s.md: append a row, in chronological order, to its Known upper or lower bounds "
          "table, with a reference (%s/blob/main/constants/%s.md)" % (pid, GITHUB, pid))
    if r:
        print("- update its README table cell (now: lower %s; upper %s) and add a line to the README's Recent "
              "progress section" % (unescape(r["lower"]) or "?", unescape(r["upper"]) or "?"))
    page = data.page(pid)
    for side in ("upper", "lower"):
        rows = page[side][0] if page else []
        if rows:
            print("- last %s-bound row on the page: %s | %s" % (side, unescape(rows[-1]["bound"]),
                                                               short(unescape(rows[-1]["ref"]), 80)))
    sections = ("Updating Existing Bounds", "Recording bounds", "AI use policy")
    print("- first look at the open pull requests (%s/pulls): someone may have submitted the same constant; "
          "pull requests are merged in the chronological order of their claims" % GITHUB)
    print("- math inside tables needs the escapes in CONTRIBUTING.md, section Rendering (%s#rendering)" % url)
    for title in sections:
        text = contributing_section(contributing, title) if contributing else None
        print("\n--- CONTRIBUTING.md: %s (commit %s) ---" % (title, data.snap["commit"][:7]))
        print(CONTROL.sub("", text) if text else "(not found at this commit; read %s)" % url)
    print("\nThis script submits nothing. Drafting is fine; the person forks the repository and opens the pull "
          "request from their own GitHub account, after checking every bound and reference themselves.")
    print(data.footer())


def cmd_cite(data, pid):
    readme = data.files["README.md"]
    m = re.search(r"How to cite[^\n]*\n.*?```[a-z]*\n(.*?)```", readme, re.S | re.I)
    if m:
        print(CONTROL.sub("", m.group(1)).rstrip())
    else:
        print("(the README at this commit has no BibTeX entry; cite %s with the commit)" % GITHUB)
    print("(the README's entry, at commit %s of %s)" % (data.snap["commit"][:7], day(data.snap)))
    if pid:
        print("page: %s/constants/%s.html (%s, %s)" % (SITE, pid, data.label(pid), data.name(pid)))
    print("Cite the papers behind a bound too: the references on the constant's page.")


COMMANDS = ("list", "search", "show", "propose", "cite", "refresh")


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    cmd, rest = argv[0], list(argv[1:])
    if rest.count("--all") > 1:
        raise Fail("--all given twice")
    every = "--all" in rest
    rest = [a for a in rest if a != "--all"]
    unknown = [a for a in rest if a.startswith("--")]
    if unknown:
        raise Fail("unknown option %s; see optconst.py --help" % unknown[0])
    if every and cmd not in ("list", "search", "show"):
        raise Fail("--all goes with list, search and show")
    if cmd in ("list", "refresh") and rest:
        raise Fail("%s takes no argument" % cmd)
    if cmd == "search" and not rest:
        raise Fail("give at least one word, such as: optconst.py search sidon")
    if cmd in ("show", "propose") and len(rest) != 1:
        raise Fail("%s takes one constant id, such as 9a" % cmd)
    if cmd == "cite" and len(rest) > 1:
        raise Fail("cite takes at most one constant id")
    pid = page_id(rest[0]) if cmd in ("show", "propose", "cite") and rest else None
    if cmd == "refresh":
        before = read_snapshot()
        snap = snapshot(force=True)
        print("commit %s of %s%s" % (snap["commit"], day(snap), (
            " (unchanged)" if before and before["commit"] == snap["commit"] else
            " (was %s)" % before["commit"][:7] if before else " (downloaded)")))
        return 0
    data = Data(snapshot())
    if pid:
        data.known(pid)
    if cmd == "list":
        cmd_list(data, every)
    elif cmd == "search":
        cmd_search(data, rest, every)
    elif cmd == "show":
        cmd_show(data, pid, every)
    elif cmd == "propose":
        cmd_propose(data, pid)
    elif cmd == "cite":
        cmd_cite(data, pid)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("optconst.py: %s" % e, file=sys.stderr)
        sys.exit(1)
