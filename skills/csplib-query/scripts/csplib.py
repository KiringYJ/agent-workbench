#!/usr/bin/env python3
# Modified for Agent Workbench: use native file locking on Windows as well as POSIX.
"""Find and read the problems of CSPLib, the library of constraint satisfaction and optimisation
problems: specifications, models in many languages, data files, results and references. Standard
library only.

    csplib.py list [--category WORDS] [--language TYPE] [--all]
                                        every problem, one line each (first 60 unless --all)
    csplib.py search WORD ... [--category WORDS] [--language TYPE] [--all]
                                        problems whose title, proposer, category or specification
                                        contains every WORD; titles first; first 20 unless --all
    csplib.py show N [--all]            the specification (rendered as text, math kept as written),
                                        the files, the link and the BibTeX the site gives to cite
                                        it; first 100 lines unless --all
    csplib.py files N [KIND ...] [--language TYPE]
                                        a problem's files with type, size and title; KIND is models,
                                        data, results, references, assets or all (default: all but
                                        assets); notes shown inline
    csplib.py get N FILE [--out DIR] [--all] [--large]
                                        one file, checked against its GitHub blob id: printed (text,
                                        first 200 lines unless --all) or saved in DIR; FILE is a path
                                        such as models/car.mzn, references/references.bib or a
                                        unique file name

N is a problem number: 6, 006, prob006 or https://www.csplib.org/Problems/prob006/. A WORD matches
at the start of a word (golomb finds Golomb's), without regard to case or accents; quote a phrase.
--category matches words in the same way. --language matches a model's type as a whole word
(prolog finds SICStus Prolog and SWI-Prolog) or the language of a file extension (mzn).

The data come from the CSPLib repository on GitHub (github.com/csplib/csplib, branch main), from
which the website www.csplib.org is built. To build an index, the script asks github.com for
main's commit, lists its files with one GitHub API request and downloads specifications and
file descriptions from raw.githubusercontent.com at that commit. With a usable index, it checks
main weekly, or a day after a failed check. Every downloaded file is checked against its git
blob id. Search runs on the cache: the words are not sent anywhere.
"""
import concurrent.futures
import hashlib
import html
import http.client
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    import msvcrt

    fcntl = None

REPO = "csplib/csplib"
REFS = "https://github.com/csplib/csplib.git/info/refs?service=git-upload-pack"
TREE = "https://api.github.com/repos/csplib/csplib/git/trees/%s?recursive=1"
RAW = "https://raw.githubusercontent.com/csplib/csplib/%s/%s"
BLOB = "https://github.com/csplib/csplib/blob/%s/%s"
SITE = "https://www.csplib.org"
AGENT = "open-math-skills/1.0 (csplib-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "open-math-skills" / "csplib"
WEEK = 7 * 86400
INDEX_VERSION = 1
LIST_SHOWN, SEARCH_SHOWN, SHOW_LINES, GET_LINES = 60, 20, 100, 200
PRINT_LIMIT = 2 * 10 ** 6       # largest file printed rather than saved
LARGE = 25 * 10 ** 6            # larger downloads need --large
MIN_PROBLEMS = 50               # an index with fewer specifications is taken to be broken
WORKERS = 6
KINDS = ("models", "data", "results", "references", "assets")
EDITORS = "Jefferson, Christopher and Miguel, Ian and Hnich, Brahim and Walsh, Toby and Gent, Ian P."
# Formats the website offers as downloads rather than showing them (internal/scripts/framework/util.py).
BINARY = {"ps", "pdf", "zip", "tar", "tgz", "rar", "7z", "xz", "sit", "sitx", "iso", "bz2", "lz", "gz",
          "lzma", "lzo", "z", "ace", "jar", "pea", "tarz", "tbz2", "tlz", "xar", "zipx", "zz", "zpaq",
          "png", "jpg", "jpeg", "gif", "svg", "bmp", "ico"}


class Fail(Exception):
    pass


# ---------------------------------------------------------------- network

def retry_after(headers):
    try:
        return max(0, int((headers or {}).get("Retry-After", "")))
    except ValueError:
        return None


def open_url(url, tries=3, timeout=60, api=False):
    """The response to a GET of URL, after bounded retries of transient failures."""
    headers = {"User-Agent": AGENT}
    if api:
        headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    for i in range(tries):
        wait = 2 * (i + 1)
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)
        except urllib.error.HTTPError as e:
            try:
                body = e.read(2000).decode("utf-8", "replace")
            except Exception:
                body = ""
            h = e.headers or {}
            if e.code == 404:
                raise Fail("not found: %s" % url)
            if e.code in (403, 429) and h.get("X-RateLimit-Remaining") == "0":
                try:
                    when = time.strftime("%H:%M UTC", time.gmtime(int(h.get("X-RateLimit-Reset"))))
                except (TypeError, ValueError):
                    when = "within the hour"
                raise Fail("GitHub's limit of 60 API requests an hour from one address is used up until %s; "
                           "try again then" % when)
            ask = retry_after(h)
            if e.code in (403, 429) and ask is not None and (ask > 60 or e.code == 403):
                raise Fail("%s asks to wait %d seconds before trying again (HTTP %s)" % (url.split("/")[2], ask, e.code))
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                msg = ""
                try:
                    msg = json.loads(body).get("message", "")
                except (ValueError, AttributeError):
                    pass
                raise Fail("HTTP %s from %s%s" % (e.code, url, ": " + msg if msg else ""))
            if ask is not None:
                wait = ask
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise Fail("cannot reach %s: %s" % (url, getattr(e, "reason", e)))
        time.sleep(wait)


def get(url, tries=3, timeout=60, api=False, limit=None):
    """The body of URL as bytes; LIMIT (bytes) stops reading early: a longer body fails its check."""
    r = open_url(url, tries=tries, timeout=timeout, api=api)
    try:
        with r:
            return r.read() if limit is None else r.read(limit + 1)
    except (http.client.HTTPException, TimeoutError, OSError) as e:
        raise Fail("the transfer from %s was interrupted (%s); run the command again" % (url, e))


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def parse_refs(raw):
    """{ref name: commit} from git's smart-HTTP advertisement (pkt-lines: four hex digits of length)."""
    refs, i, first = {}, 0, None
    while i < len(raw):
        head = raw[i:i + 4]
        if not re.fullmatch(rb"[0-9a-f]{4}", head):
            raise Fail("GitHub's list of branches has an unexpected form")
        n = int(head, 16)
        if n == 0:
            i += 4
            continue
        if n < 4 or i + n > len(raw):
            raise Fail("GitHub's list of branches is cut off")
        line = raw[i + 4:i + n].rstrip(b"\n").split(b"\0")[0].decode("ascii", "replace")
        i += n
        if first is None:
            first = line
            continue
        sha, _, name = line.partition(" ")
        if re.fullmatch(r"[0-9a-f]{40}", sha) and name:
            refs[name] = sha
    if first != "# service=git-upload-pack":
        raise Fail("GitHub did not answer with the repository's list of branches")
    return refs


def main_commit():
    sha = parse_refs(get(REFS, tries=2)).get("refs/heads/main")
    if not sha:
        raise Fail("GitHub lists no main branch for %s" % REPO)
    return sha


# ---------------------------------------------------------------- the index

def hidden(path):
    return any(p.startswith(".") for p in path.split("/"))


def is_spec(path):
    return bool(re.fullmatch(r"Problems/prob\d{3}/specification\.md|Languages/[^/]+/specification\.md", path))


def wanted(tree):
    """The paths cached with the index: specifications, language pages and file descriptions."""
    out = []
    for path in tree:
        if is_spec(path):
            out.append(path)
        elif (path.startswith("Problems/") and path.endswith(".metadata") and path.count("/") == 3
              and path.split("/")[2] in KINDS and path[:-len(".metadata")] in tree):
            out.append(path)
    return out


def tree_files(listing):
    """{path: [blob id, size]} of the problem and language files in GitHub's tree listing."""
    if not isinstance(listing, dict) or listing.get("truncated") is not False or not isinstance(listing.get("tree"), list):
        raise Fail("GitHub did not list the repository's whole file tree")
    tree = {}
    for e in listing["tree"]:
        if not isinstance(e, dict) or e.get("type") != "blob":
            continue
        path, sha, size = e.get("path"), e.get("sha"), e.get("size")
        if (isinstance(path, str) and path.startswith(("Problems/", "Languages/")) and not hidden(path)
                and isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha) and type(size) is int and size >= 0):
            tree[path] = [sha, size]
    if sum(1 for p in tree if p.startswith("Problems/") and is_spec(p)) < MIN_PROBLEMS:
        raise Fail("GitHub's file tree lists fewer than %d problem specifications; its form has changed" % MIN_PROBLEMS)
    return tree


def fetch_texts(commit, tree, paths, known):
    """{blob id: text} for PATHS, reusing KNOWN texts; each download is checked against its blob id."""
    texts = {}
    todo = {}
    for p in paths:
        sha = tree[p][0]
        if sha in known:
            texts[sha] = known[sha]
        else:
            todo.setdefault(sha, p)

    def one(item):
        sha, path = item
        data = get(RAW % (commit, urllib.parse.quote(path)), limit=tree[path][1])
        if len(data) != tree[path][1] or blob_id(data) != sha:
            raise Fail("%s from raw.githubusercontent.com does not match GitHub's blob id (a cut-off or "
                       "changed transfer); run the command again" % path)
        return sha, data.decode("utf-8", "replace")

    if todo:
        with concurrent.futures.ThreadPoolExecutor(min(WORKERS, len(todo))) as pool:
            texts.update(pool.map(one, sorted(todo.items())))
    return texts


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    tmp.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    os.replace(tmp, path)       # another process never reads a half-written file


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None


def valid_index(index):
    """INDEX when it has the shape this version writes and every cached text it needs, else None."""
    try:
        ok = (index["version"] == INDEX_VERSION and re.fullmatch(r"[0-9a-f]{40}", index["commit"])
              and re.fullmatch(r"\d{4}-\d\d-\d\d", index["seen"])
              and isinstance(index["tree"], dict) and isinstance(index["texts"], dict)
              and all(isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and type(v[1]) is int
                      for v in index["tree"].values())
              and all(isinstance(v, str) for v in index["texts"].values())
              and all(index["tree"][p][0] in index["texts"] for p in wanted(index["tree"])))
    except (KeyError, TypeError):
        return None
    return index if ok else None


def refresh(index):
    commit = main_commit()
    today = time.strftime("%Y-%m-%d", time.gmtime())
    if index and index["commit"] == commit:
        if index["seen"] != today:
            index["seen"] = today
            write_atomic(CACHE / "index.json", json.dumps(index, ensure_ascii=False))
        return index
    tree = tree_files(json_of(get(TREE % commit, tries=1, api=True), "GitHub's file tree"))
    known = index["texts"] if index else {}
    texts = fetch_texts(commit, tree, wanted(tree), known)
    new = {"version": INDEX_VERSION, "commit": commit, "seen": today, "tree": tree, "texts": texts}
    if not valid_index(new) or len(problems(new)) < MIN_PROBLEMS:
        raise Fail("the specifications from GitHub have an unexpected form")
    write_atomic(CACHE / "index.json", json.dumps(new, ensure_ascii=False))
    return new


def json_of(data, what):
    try:
        return json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise Fail("%s is not JSON" % what)


def load(refresh_after=WEEK):
    """The cached index, checking GitHub for a newer commit at most once per REFRESH_AFTER seconds."""
    index = None
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        with (CACHE / "refresh.lock").open("a+b") as lock:
            if fcntl is not None:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            else:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            index = valid_index(read_json(CACHE / "index.json"))
            state = read_json(CACHE / "state.json")
            state = state if isinstance(state, dict) else {}
            checked, now = state.get("checked"), time.time()
            # With a usable index, GitHub is asked at most once a week, or once a day after a failed
            # attempt; without one, every run tries.
            period = min(refresh_after, 86400) if state.get("error") else refresh_after
            if index and type(checked) in (int, float) and now - period < checked <= now:
                if index and state.get("commit") == index["commit"]:
                    return index
                raise Fail("the next attempt is after %s (%s)" % (
                    time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(checked + period)),
                    state.get("error") or "the last attempt left no complete index"))
            write_atomic(CACHE / "state.json", json.dumps({"checked": now}))
            try:
                index = refresh(index)
            except Fail as e:
                write_atomic(CACHE / "state.json", json.dumps({"checked": now, "error": str(e)}))
                raise
            write_atomic(CACHE / "state.json", json.dumps({"checked": now, "commit": index["commit"]}))
            return index
    except (OSError, Fail) as e:
        if isinstance(e, OSError):
            e = "cannot use the cache directory %s: %s" % (CACHE, e)
        index = valid_index(read_json(CACHE / "index.json")) or index
        if index:
            print("csplib.py: could not check GitHub for a newer CSPLib commit (%s); using the cached copy "
                  "of commit %s (the main branch as of %s)" % (e, index["commit"][:7], index["seen"]), file=sys.stderr)
            return index
        raise Fail("could not get CSPLib from GitHub: %s. The first run needs internet access to github.com, "
                   "api.github.com and raw.githubusercontent.com" % e)


# ---------------------------------------------------------------- reading the files

def unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1]
    return s.strip()


def front_matter(text):
    """({key: [values]}, body) for a file starting with CSPLib's YAML header (Key: value, or Key:
    followed by '- item' lines); keys are lowercased as the website does."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    fields, key = {}, None
    for i, line in enumerate(lines[1:], 1):
        s = line.strip()
        if s in ("---", "..."):
            return fields, "\n".join(lines[i + 1:])
        m = re.match(r"\s*-\s+(.*)$|\s*-$", line)
        if m and key:
            v = unquote(m.group(1) or "")
            if v:
                fields[key].append(v)
            continue
        m = re.match(r"([A-Za-z][\w -]*?)\s*:(.*)$", line)
        if m:
            key = m.group(1).strip().lower()
            v = m.group(2).strip()
            if v.startswith("[") and v.endswith("]"):
                fields[key] = [unquote(x) for x in v[1:-1].split(",") if unquote(x)]
            else:
                fields[key] = [unquote(v)] if unquote(v) else []
        elif s and key and fields.get(key):
            fields[key][-1] += " " + s
    return {}, text


def problems(index):
    """{probNNN: {number, title, proposers, categories, body}} from the cached specifications."""
    out = {}
    for path in sorted(index["tree"]):
        m = re.fullmatch(r"Problems/(prob(\d{3}))/specification\.md", path)
        if not m:
            continue
        fields, body = front_matter(index["texts"][index["tree"][path][0]])
        title = " ".join(fields.get("title", [])).strip()
        if not title:
            continue
        cats = [c for c in fields.get("category", []) if c] or ["Unclassified"]   # as the website does
        plain = re.sub(r"\s+", " ", re.sub(r"\\([*_])", r"\1", html.unescape(re.sub(r"<[^<>]*>", " ", body))))
        out[m.group(1)] = {"number": int(m.group(2)), "title": title, "proposers": fields.get("proposer", []),
                           "categories": cats, "body": body, "plain": plain}
    return out


def languages(index):
    """{title: [extensions]} from the Languages pages."""
    out = {}
    for path in sorted(index["tree"]):
        if path.startswith("Languages/") and path.endswith("/specification.md"):
            fields, _ = front_matter(index["texts"][index["tree"][path][0]])
            title = " ".join(fields.get("title", [])) or path.split("/")[1]
            out[title] = [e.lower().lstrip(".") for e in fields.get("extensions", []) if e]
    return out


def ext_of(name):
    return name.rsplit(".", 1)[1].lower() if "." in name.lstrip(".") else ""


def describe(index, path, langs=None):
    """(type, title) of a file: the Type and Title of its .metadata file, else the language whose
    page claims its extension, else the extension. Untyped .py files are not taken to be PyCSP3
    (whose page claims .py): CSPLib also holds plain Python generators."""
    langs = languages(index) if langs is None else langs
    meta = {}
    entry = index["tree"].get(path + ".metadata")
    if entry and entry[0] in index["texts"]:
        meta, _ = front_matter(index["texts"][entry[0]])
    kind = " ".join(meta.get("type", [])).strip()
    if not kind:
        ext = ext_of(path.rsplit("/", 1)[-1])
        kind = next((t for t, exts in langs.items() if ext in exts and ext != "py"), ext or "(no extension)")
    return kind, " ".join(meta.get("title", [])).strip()


def type_matcher(query, langs):
    """A test of a file type against --language QUERY: QUERY as a whole word of the type, or the type
    belongs to the language whose title or extension QUERY is."""
    q = query.strip().lower()
    if not q:
        raise Fail("--language needs a value, such as minizinc, essence, pycsp3 or prolog")
    pat = re.compile(r"(?<![a-z0-9#+])" + re.escape(q) + r"(?![a-z0-9#+])")
    same = {t.lower() for t, exts in langs.items() if q == t.lower() or q in exts}
    return lambda kind: bool(pat.search(kind.lower())) or kind.lower() in same


def problem_files(index, pid):
    """{kind: [path]} of a problem's files (not .metadata, not notes), and its notes and other files."""
    base = "Problems/%s/" % pid
    out = {k: [] for k in KINDS}
    notes = {k: [] for k in KINDS}
    other = []
    for path in sorted(index["tree"], key=str.lower):
        if not path.startswith(base) or path.endswith(".metadata"):
            continue
        rest = path[len(base):].split("/")
        if len(rest) == 1:
            if rest[0] != "specification.md":
                other.append(path)
        elif rest[0] in KINDS:
            (notes if rest[-1].endswith((".inline.md", ".inline.html")) else out)[rest[0]].append(path)
    return out, notes, other


# ---------------------------------------------------------------- problem ids and words

def pid_of(s):
    m = re.fullmatch(r"\s*(?:(?:https?://)?(?:www\.)?csplib\.org/(?:Problems|prob)/)?(?:csplib:)?"
                     r"(?:prob)?0*([0-9]{1,3})/?\s*", s, re.I | re.A)
    if not m or int(m.group(1)) == 0:
        raise Fail("not a CSPLib problem number: %r (such as 6, 006 or prob006)" % s)
    return "prob%03d" % int(m.group(1))


def known(index, pid):
    probs = problems(index)
    if pid not in probs:
        nums = sorted(p["number"] for p in probs.values())
        raise Fail("CSPLib has no problem %s at %s; its %d problems are numbered from %d to %d with gaps. "
                   "Find one with: csplib.py search WORD" % (pid, footer(index), len(probs), nums[0], nums[-1]))
    return probs, probs[pid]


def fold(s):
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def word_pattern(words):
    terms = [re.sub(r"\s+", " ", fold(w)).strip() for w in words]
    if not all(terms):
        raise Fail("empty search word")
    return [re.compile((r"(?<![a-z0-9])" if t[0].isalnum() else "") + re.escape(t)) for t in terms]


def footer(index):
    return "commit %s of %s, the main branch as of %s" % (index["commit"][:7], REPO, index["seen"])


def site_url(pid, rest=""):
    return "%s/Problems/%s/%s" % (SITE, pid, rest)


# ---------------------------------------------------------------- Markdown and HTML as text

BLOCK = re.compile(r"^```[^\n]*\n(.*?)^```[ \t]*$|<pre\b[^>]*>(.*?)</pre>", re.S | re.M | re.I)
TAGNAMES = ("table|thead|tbody|tfoot|tr|td|th|p|br|div|center|figure|figcaption|img|sub|sup|i|em|b|strong|u|"
            "ul|ol|li|a|span|font|it|h[1-6]|hr|blockquote|small|big|tt|code|caption|dl|dt|dd|section|article")
TAG = re.compile(r"<(/?)(%s)((?:\s[^<>]*)?)/?>" % TAGNAMES, re.I)
BREAK = {"p", "br", "div", "center", "figure", "ul", "ol", "dl", "dt", "dd", "hr", "blockquote", "caption",
         "section", "article", "table", "thead", "tbody", "tfoot", "h1", "h2", "h3", "h4", "h5", "h6"}
CITE = re.compile(r" ?cite\{([,\ \w:/-]+?)\}")


def attr(attrs, name):
    m = re.search(r"\b%s\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)" % name, attrs or "", re.I)
    return m.group(1).strip("\"'") if m else ""


def absolute(url, base):
    if re.match(r"[a-z][a-z0-9+.-]*:|#", url, re.I):
        return url
    return urllib.parse.urljoin(base, url)


def prose(text, base, titles):
    """Markdown prose with its HTML turned into text; math and Markdown structure are kept."""
    def table(m):
        rows = []
        for row in re.split(r"<tr\b[^>]*>", re.sub(r"\s+", " ", m.group(0)), flags=re.I)[1:]:
            cells = re.split(r"<t[dh]\b[^>]*>", row, flags=re.I)[1:]
            cells = [re.sub(r"</t[dhr]>|</table>|</tbody>", "", c, flags=re.I).strip() for c in cells]
            rows.append(" | ".join(cells))
        return "\n" + "\n".join(rows) + "\n"

    def image(alt, src):
        return "[image%s: %s]" % (": " + alt.strip() if alt.strip() else "", absolute(src, base))

    def tag(m):
        close, name, attrs = m.group(1), m.group(2).lower(), m.group(3)
        if name == "img":
            return image(attr(attrs, "alt"), attr(attrs, "src"))
        if name == "li":
            return "" if close else "\n- "
        if name == "figcaption":
            return "\n" if close else "\nCaption: "
        if name in BREAK or name in ("tr", "td", "th"):
            return "\n"
        return ""

    text = re.sub(r"(?m)^[ \t]+(?=</?(?:%s)\b)" % TAGNAMES, "", text)    # HTML indentation is not Markdown's
    text = re.sub(r"<table\b.*?</table>", table, text, flags=re.S | re.I)
    text = re.sub(r"!\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+\"[^\"]*\")?\s*\)", lambda m: image(m.group(1), m.group(2)), text)
    for t, mark in (("sub", "_"), ("sup", "^")):
        text = re.sub(r"<%s>(.*?)</%s>" % (t, t), lambda m: mark + (m.group(1) if len(m.group(1)) == 1 else
                                                                   "{%s}" % m.group(1)), text, flags=re.S | re.I)

    def link(m):
        label, href = re.sub(r"<[^<>]*>", "", m.group(2)).strip(), attr(m.group(1), "href")
        href = absolute(href, base) if href else ""
        return label if not href or href == label else "%s (%s)" % (label, href)

    text = re.sub(r"<a\b([^<>]*)>(.*?)</a>", link, text, flags=re.S | re.I)
    text = TAG.sub(tag, text)
    text = html.unescape(text)
    text = re.sub(r"(?<!!)\[([^\]\n]*)\]\(\s*([^)\s]+)\s*\)",
                  lambda m: "[%s](%s)" % (m.group(1), absolute(m.group(2), base)), text)
    text = CITE.sub(lambda m: " [%s]" % ", ".join(k.strip() for k in m.group(1).split(",")), text)
    text = re.sub(r"\{(prob\d{3})\}", lambda m: "%s (%s)" % (m.group(1), titles[m.group(1)]) if m.group(1) in titles
                  else m.group(0), text)
    text = re.sub(r"\\([*_])", r"\1", text)      # Markdown escapes; other backslashes are LaTeX
    return text


def render(md, base, titles):
    """Lines of a Markdown text with its HTML turned into text: code and <pre> blocks indented as
    written, math ($...$) kept, relative links made absolute, cite{key} as [key]."""
    out, at = [], 0
    for m in BLOCK.finditer(md):
        out.append(prose(md[at:m.start()], base, titles))
        code = m.group(1)
        if code is None:     # HTML: the browser shows its tags' effect and decodes its entities
            code = m.group(2)
            for t, mark in (("sub", "_"), ("sup", "^")):
                code = re.sub(r"<%s>(.*?)</%s>" % (t, t), lambda c: mark + (c.group(1) if len(c.group(1)) == 1 else
                                                                           "{%s}" % c.group(1)), code, flags=re.S | re.I)
            code = html.unescape(TAG.sub("", code))
        code = code.strip("\n").expandtabs(8)
        out.append("\n" + "\n".join("    " + line.rstrip() for line in code.splitlines()) + "\n")
        at = m.end()
    out.append(prose(md[at:], base, titles))
    lines = [line.rstrip() for line in "".join(out).splitlines()]
    tidy = []
    for line in lines:
        if line or (tidy and tidy[-1]):
            tidy.append(line)
    while tidy and not tidy[-1]:
        tidy.pop()
    return tidy


# ---------------------------------------------------------------- lazily fetched files

def cached_blob(index, path):
    """Return a locally available copy of PATH when it still matches the Git blob."""
    sha, size = index["tree"][path]
    text = index["texts"].get(sha)
    cached = text.encode("utf-8") if text is not None else None
    if cached is not None and len(cached) == size and blob_id(cached) == sha:
        return cached
    try:
        data = (CACHE / "files" / sha).read_bytes()
        if len(data) == size and blob_id(data) == sha:
            return data
    except OSError:
        pass
    return None


def fetch(index, path, keep=PRINT_LIMIT):
    """The bytes of PATH at the indexed commit. Cache verified files up to KEEP bytes."""
    data = cached_blob(index, path)
    if data is not None:
        return data
    sha, size = index["tree"][path]
    data = get(RAW % (index["commit"], urllib.parse.quote(path)), limit=size)
    if len(data) != size or blob_id(data) != sha:
        raise Fail("%s from raw.githubusercontent.com does not match GitHub's blob id (a cut-off or changed "
                   "transfer); run the command again" % path)
    if size <= keep:
        try:
            write_atomic(CACHE / "files" / sha, data)
        except OSError:
            pass
    return data


def text_of(data):
    return data.decode("utf-8", "replace")


# ---------------------------------------------------------------- commands

def matching(index, words=(), category=None, language=None):
    """[(pid, how, matched model files)] of problems passing every filter, titles first."""
    probs = problems(index)
    langs = languages(index)
    pats = word_pattern(words) if words else []
    cat_pats = word_pattern(category.split()) if category is not None else None
    if category is not None:
        cats = {c for p in probs.values() for c in p["categories"]}
        if not any(all(q.search(fold(c)) for q in cat_pats) for c in cats):
            raise Fail("no category matches %r; the categories are: %s" % (category, "; ".join(sorted(cats, key=str.lower))))
    test = type_matcher(language, langs) if language is not None else None
    if test:
        kinds = {describe(index, p, langs)[0] for p in index["tree"] if "/models/" in p and not p.endswith(".metadata")}
        if not any(test(k) for k in kinds):
            raise Fail("no model has a type matching %r; csplib.py files N shows the types of a problem's "
                       "models" % language)
    first, then = [], []
    for pid, p in probs.items():
        if cat_pats and not any(all(q.search(fold(c)) for q in cat_pats) for c in p["categories"]):
            continue
        models = []
        if test:
            models = [f for f in problem_files(index, pid)[0]["models"] if test(describe(index, f, langs)[0])]
            if not models:
                continue
        if not pats or all(q.search(fold(p["title"])) for q in pats):
            first.append((pid, "title", models))
        elif all(q.search(fold(" ".join([p["title"]] + p["proposers"] + p["categories"] + [p["plain"]]))) for q in pats):
            then.append((pid, "text", models))
    return first + then, probs


def line_of(pid, p, models):
    who = ", ".join(p["proposers"]) or "proposer not given"
    s = "%s  %s  (%s; %s)" % (pid, p["title"], "; ".join(p["categories"]), who)
    if models:
        s += "  [%s]" % ", ".join(m.rsplit("/", 1)[-1] for m in models)
    return s


def snippet(text, pats, width=150):
    flat = re.sub(r"\s+", " ", text).strip()
    low, at = fold(flat), 0
    for q in pats:
        m = q.search(low)
        if m:
            at = max(0, m.start() - 40)
            break
    return ("\u2026" if at else "") + flat[at:at + width] + ("\u2026" if len(flat) > at + width else "")


def describe_filters(words, category, language):
    bits = ["%r" % " ".join(words)] if words else []
    bits += ["category %r" % category] if category is not None else []
    bits += ["a model of type %r" % language] if language is not None else []
    return ", ".join(bits)


def cmd_list(words, category, language, every, search):
    index = load()
    hits, probs = matching(index, words, category, language)
    what = describe_filters(words, category, language)
    if not hits:
        print("No CSPLib problem matches %s (%s). Try fewer or other words; a word matches at the start of a "
              "word, and a quoted phrase as written." % (what, footer(index)))
        return
    shown = SEARCH_SHOWN if search else LIST_SHOWN
    if search:
        n_title = sum(1 for h in hits if h[1] == "title")
        print("%d of CSPLib's %d problems match %s: %d by title, then %d by proposer, category or specification."
              % (len(hits), len(probs), what, n_title, len(hits) - n_title))
    else:
        print("%d of CSPLib's %d problems%s:" % (len(hits), len(probs), " with " + what if what else ""))
    pats = word_pattern(words) if words else []
    for pid, how, models in hits if every else hits[:shown]:
        print(line_of(pid, probs[pid], models))
        if search and how == "text":
            print("      " + snippet(probs[pid]["plain"], pats))
    if len(hits) > shown and not every:
        print("(first %d of %d shown; --all lists them, or narrow the search)" % (shown, len(hits)))
    print("(%s; csplib.py show N prints one)" % footer(index))


def counts(index, paths, langs):
    tally = {}
    for p in paths:
        k = describe(index, p, langs)[0]
        tally[k] = tally.get(k, 0) + 1
    return ", ".join("%s %d" % (k, n) for k, n in sorted(tally.items(), key=lambda kv: kv[0].lower()))


def bibtex(pid, p):
    return ("@misc{csplib:%s,\ntitle = {{CSPLib} Problem %s: %s},\nauthor = {%s},\neditor = {%s},\n"
            "booktitle = {{CSPLib}: A problem library for constraints},\n"
            "howpublished = {\\url{http://www.csplib.org/Problems/%s}}\n}"
            % (pid, pid[4:], p["title"], " and ".join(p["proposers"]), EDITORS, pid))


def cmd_show(pid, every):
    index = load()
    probs, p = known(index, pid)
    langs = languages(index)
    print("%s  %s" % (pid, p["title"]))
    print("Proposed by %s" % (", ".join(p["proposers"]) or "(not given)"))
    print("Category: %s" % "; ".join(p["categories"]))
    print(site_url(pid))
    print()
    lines = render(p["body"], site_url(pid), {k: v["title"] for k, v in probs.items()})
    for line in lines if every else lines[:SHOW_LINES]:
        print(line)
    if len(lines) > SHOW_LINES and not every:
        print("(%d more lines: --all prints them)" % (len(lines) - SHOW_LINES))
    files, notes, other = problem_files(index, pid)
    print()
    summary = ["%d model file%s (%s)" % (len(files["models"]), "" if len(files["models"]) == 1 else "s",
                                         counts(index, files["models"], langs)) if files["models"] else "no model files"]
    for kind in ("data", "results"):
        n = len(files[kind])
        summary.append("%d %s file%s" % (n, kind, "" if n == 1 else "s"))
    refs = "Problems/%s/references/references.bib" % pid
    summary.append("references.bib" if refs in index["tree"] else "no references.bib")
    print("Files: %s. csplib.py files %d lists them." % ("; ".join(summary), p["number"]))
    for path in other:
        name = path.rsplit("/", 1)[-1]
        if re.match(r"(LICEN[CS]E|COPYING)", name, re.I):
            try:
                first = next((l.strip() for l in text_of(fetch(index, path)).splitlines() if l.strip()), "")
            except Fail as e:
                first = "could not be read: %s" % e
            print("This problem's directory has its own %s file (%s); read which files it covers with: "
                  "csplib.py get %d %s" % (name, first, p["number"], name))
    print()
    print("Cite (BibTeX given by the website, %s):" % site_url(pid, "cite/"))
    print(bibtex(pid, p))
    print("(%s; CSPLib is licensed under CC BY 4.0: http://creativecommons.org/licenses/by/4.0/)" % footer(index))


def human(n):
    return "%d B" % n if n < 1000 else "%.1f kB" % (n / 1000) if n < 10 ** 6 else "%.1f MB" % (n / 10 ** 6)


def cmd_files(pid, kinds, language):
    index = load()
    probs, p = known(index, pid)
    langs = languages(index)
    test = type_matcher(language, langs) if language is not None else None
    files, notes, other = problem_files(index, pid)
    print("%s  %s: files at %s" % (pid, p["title"], footer(index)))
    titles = {k: v["title"] for k, v in probs.items()}
    for kind in kinds:
        paths = files[kind]
        rows = []
        for path in paths:
            t, title = describe(index, path, langs)
            if test and not test(t):
                continue
            if not title and path.endswith(".md") and index["tree"][path][1] <= 200000:
                try:
                    title = " ".join(front_matter(text_of(fetch(index, path)))[0].get("title", []))
                except Fail:
                    pass
            rows.append((t, path, title))
        if kind == "models":
            rows.sort(key=lambda r: (r[0].lower(), r[1].lower()))
        print()
        total = len(paths)
        label = "%s: %d file%s" % (kind, total, "" if total == 1 else "s")
        if test:
            label += ", %d of type %r" % (len(rows), language)
        print(label)
        for t, path, title in rows:
            title = " ".join(render(title, site_url(pid, kind + "/"), titles)) if title else ""
            print("  %-40s %-18s %9s%s" % (path.split("/", 2)[2], t, human(index["tree"][path][1]),
                                         "  " + title if title else ""))
        for path in notes[kind] if not test else []:
            try:
                text = text_of(fetch(index, path))
            except Fail as e:
                print("  note %s could not be read: %s" % (path.rsplit("/", 1)[-1], e))
                continue
            lines = render(text, site_url(pid, kind + "/"), titles)
            if lines:
                print("  note (%s):" % path.rsplit("/", 1)[-1])
                for line in lines[:15]:
                    print(("    " + line) if line else "")
                if len(lines) > 15:
                    print("    (%d more lines: csplib.py get %d %s)"
                          % (len(lines) - 15, p["number"], path.split("/", 2)[2]))
    if other and not test:
        print()
        print("other: %s" % ", ".join("%s (%s)" % (o.rsplit("/", 1)[-1], human(index["tree"][o][1])) for o in other))
    print()
    print("(csplib.py get %d FILE prints a text file or saves any file with --out DIR; type from the file's "
          ".metadata or else its extension; website: %s)" % (p["number"], site_url(pid, "models/")))


def resolve(index, pid, name):
    base = "Problems/%s/" % pid
    want = name.strip().lstrip("/")
    want = re.sub(r"^(?:Problems/)?%s/" % pid, "", want)
    if not want or ".." in want.split("/") or hidden(want):
        raise Fail("not a file of %s: %r" % (pid, name))
    if base + want in index["tree"]:
        return base + want
    hits = [p for p in index["tree"] if p.startswith(base) and p.rsplit("/", 1)[-1] == want]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise Fail("%s has several files named %s: %s; give the directory too" % (
            pid, want, ", ".join(h[len(base):] for h in sorted(hits))))
    raise Fail("%s has no file %r at %s; csplib.py files %d lists its files" % (pid, name, footer(index), int(pid[4:])))


def cmd_get(pid, name, out, every, large):
    index = load()
    known(index, pid)
    path = resolve(index, pid, name)
    size = index["tree"][path][1]
    t, title = describe(index, path, languages(index))
    rel = path.split("/", 2)[2]
    where = "%s/%s at %s, %s, type %s%s" % (pid, rel, footer(index), human(size), t, "; " + title if title else "")
    if out is None:
        if ext_of(path) in BINARY:
            raise Fail("%s is a binary file (%s); save it with --out DIR" % (rel, human(size)))
        if size > PRINT_LIMIT:
            raise Fail("%s has %s; save it with --out DIR" % (rel, human(size)))
        data = fetch(index, path)
        if b"\0" in data[:8192]:
            raise Fail("%s is not text; save it with --out DIR" % rel)
        lines = text_of(data).splitlines()
        print("%s (checked against its blob id)" % where)
        print(BLOB % (index["commit"], urllib.parse.quote(path)))
        print()
        for line in lines if every else lines[:GET_LINES]:
            print(line)
        if len(lines) > GET_LINES and not every:
            print("(%d more lines: --all prints them, or --out DIR saves the file)" % (len(lines) - GET_LINES))
        return
    if size > LARGE and not large:
        raise Fail("%s has %s; add --large to download it" % (rel, human(size)))
    dest = Path(out).expanduser() / path.rsplit("/", 1)[-1]
    if dest.exists() or dest.is_symlink():
        raise Fail("%s exists already; choose another --out directory or move it away" % dest)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise Fail("cannot use %s as the --out directory: %s" % (out, e))
    download(index, path, dest)
    print("saved %s (%s, checked against its blob id)" % (dest, human(size)))
    print("%s\n%s" % (where, BLOB % (index["commit"], urllib.parse.quote(path))))


def download(index, path, dest):
    sha, size = index["tree"][path]
    url = RAW % (index["commit"], urllib.parse.quote(path))
    cached = cached_blob(index, path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent, prefix="." + dest.name + ".", delete=False) as f:
            tmp = Path(f.name)
            if cached is not None:
                f.write(cached)
            else:
                with open_url(url, timeout=120) as response:
                    stream_blob(response, f, sha, size, path)
        os.link(tmp, dest)
    except FileExistsError as e:
        raise Fail("%s exists already. Choose another --out directory." % dest) from e
    except (http.client.HTTPException, TimeoutError, OSError) as e:
        raise Fail("the transfer of %s was interrupted (%s); nothing was saved" % (path, e))
    else:
        if cached is None and size <= PRINT_LIMIT:
            try:
                write_atomic(CACHE / "files" / sha, tmp.read_bytes())
            except OSError:
                pass
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def stream_blob(response, output, sha, size, path):
    digest, total = hashlib.sha1(b"blob %d\0" % size), 0
    while True:
        chunk = response.read(1 << 16)
        if not chunk:
            break
        total += len(chunk)
        if total > size:
            break
        digest.update(chunk)
        output.write(chunk)
    if total != size or digest.hexdigest() != sha:
        raise Fail("%s does not match GitHub's blob id (a cut-off or changed transfer). Nothing was saved. "
                   "Run the command again." % path)


# ---------------------------------------------------------------- command line

def option(rest, flag):
    if rest.count(flag) > 1:
        raise Fail("%s given twice" % flag)
    if flag not in rest:
        return None
    i = rest.index(flag)
    if i + 1 >= len(rest) or rest[i + 1].startswith("--"):
        raise Fail("%s takes a value" % flag)
    value = rest[i + 1]
    del rest[i:i + 2]
    if not value.strip():
        raise Fail("%s needs a nonempty value" % flag)
    return value


COMMANDS = ("list", "search", "show", "files", "get")
FLAGS = {"--all": ("list", "search", "show", "get"), "--large": ("get",)}
VALUES = {"--category": ("list", "search"), "--language": ("list", "search", "files"), "--out": ("get",)}


def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    cmd, rest = argv[0], list(argv[1:])
    flags = {}
    for f, cmds in FLAGS.items():
        if rest.count(f) > 1:
            raise Fail("%s given twice" % f)
        flags[f] = f in rest
        if flags[f] and cmd not in cmds:
            raise Fail("%s goes with %s" % (f, " and ".join(cmds)))
    rest = [a for a in rest if a not in FLAGS]
    values = {}
    for f, cmds in VALUES.items():
        values[f] = option(rest, f)
        if values[f] is not None and cmd not in cmds:
            raise Fail("%s goes with %s" % (f, ", ".join(cmds)))
    unknown = [a for a in rest if a.startswith("--")]
    if unknown:
        raise Fail("unknown option %s; csplib.py --help lists the options" % unknown[0])
    if cmd in ("list", "search"):
        if cmd == "list" and rest:
            raise Fail("list takes no words (use search WORD ...) but --category and --language")
        if cmd == "search" and not rest:
            raise Fail("search needs at least one word")
        cmd_list(rest, values["--category"], values["--language"], flags["--all"], cmd == "search")
    elif cmd == "files":
        if not rest:
            raise Fail("files takes a problem number, such as 6")
        kinds = [k.lower() for k in rest[1:]] or ["models", "data", "results", "references"]
        bad = [k for k in kinds if k not in KINDS + ("all",)]
        if bad:
            raise Fail("unknown kind %r; one of %s or all" % (bad[0], ", ".join(KINDS)))
        if "all" in kinds:
            kinds = list(KINDS)
        if len(set(kinds)) != len(kinds):
            raise Fail("a kind is given twice")
        cmd_files(pid_of(rest[0]), kinds, values["--language"])
    elif cmd == "get":
        if len(rest) != 2:
            raise Fail("get takes a problem number and a file, such as: get 6 models/golomb.mzn")
        cmd_get(pid_of(rest[0]), rest[1], values["--out"], flags["--all"], flags["--large"])
    else:
        if len(rest) != 1:
            raise Fail("show takes one problem number, such as 6")
        cmd_show(pid_of(rest[0]), flags["--all"])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("csplib.py: %s" % e, file=sys.stderr)
        sys.exit(1)
