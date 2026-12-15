#!/usr/bin/env python3
# Modified for Agent Workbench: use native file locking on Windows as well as POSIX.
"""Query DaRT, the Database of Ring Theory: rings, the ring-theoretic properties they have or lack
on the left and on the right, and the reasons and citations DaRT gives. Standard library only.

    dart.py rings [WORD ...] [--all]         rings whose name, description, notes or keywords
                                             contain every WORD (all rings without a WORD)
    dart.py ring RING                        a ring: description, references, dimensions,
                                             subsets, and every property it has, lacks or is not
                                             known to have, on the left and on the right
    dart.py why RING PROP                    the value DaRT records on each side, with its reason
                                             and citations
    dart.py properties [WORD ...] [--all]    ring properties whose name or definition contains
                                             every WORD
    dart.py property PROP [--all]            a property's definition, references and
                                             metaproperties, and the rings with it, without it
                                             and unknown (first 20 of each unless --all)
    dart.py find TERM [TERM ...] [--unknown] [--all]
                                             rings meeting every TERM (first 40 unless --all);
                                             --unknown lists the rings DaRT cannot decide
    dart.py logic PROP [--all]               DaRT's logic entries (implications) that mention PROP
    dart.py version                          the data commit in use, its licence and counts

RING is an id (RING_000019, 19, or the ring's DaRT link) or words of its name; PROP is an id
(PROP_000064, 64, or its link) or its name. A TERM is a property, optionally preceded by "not"
and, for a property with a left and a right version, by "left" or "right": "right Noetherian",
"not left Noetherian", "Noetherian on the right". Unknown is not false: a property neither
recorded nor deduced is unknown.

The data is the dart_data repository on GitHub (CC BY 4.0). The script asks GitHub's API for the
newest commit at most once a day, downloads that commit's archive (about 2 MB) from
codeload.github.com, checks every file it reads against GitHub's blob ids, reads the YAML with
a strict reader for the subset the data uses, and caches an index under
$XDG_CACHE_HOME/open-math-skills/dart/. --data DIR reads a local copy of dart_data instead.
"""
import gzip
import hashlib
import http.client
import io
import json
import os
import re
import sys
import tarfile
import textwrap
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

REPO = "rschwiebert/dart_data"
API = "https://api.github.com/repos/" + REPO
ARCHIVE = "https://codeload.github.com/" + REPO + "/tar.gz/%s"
GITHUB = "https://github.com/" + REPO
SITE = "https://ringtheory.herokuapp.com"
AGENT = "open-math-skills/1.0 (dart-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "open-math-skills" / "dart"
INDEX_VERSION = 1
MAX_ARCHIVE = 64 * 2 ** 20
SHOWN_FIND, SHOWN_PROPERTY, SHOWN_LIST = 40, 20, 60
WIDTH = 100


class Fail(Exception):
    pass


# ---------------------------------------------------------------- network

def get(url, tries=3, timeout=60, limit=None):
    """The body of URL; bounded retries on 429 and 5xx, honouring a short Retry-After."""
    for i in range(tries):
        wait = 2 * (i + 1)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read(limit + 1) if limit else r.read()
                if limit and len(body) > limit:
                    raise Fail("%s is larger than %d MB; refusing to read it" % (url, limit // 2 ** 20))
                return body
        except urllib.error.HTTPError as e:
            remaining = e.headers.get("X-RateLimit-Remaining") if e.headers else None
            if e.code in (403, 429) and remaining == "0":
                reset = e.headers.get("X-RateLimit-Reset", "")
                when = (time.strftime("%H:%M UTC", time.gmtime(int(reset))) if reset.isdigit() else "later")
                raise Fail("GitHub's limit for requests without a token is used up until %s" % when)
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise Fail("HTTP %s from %s" % (e.code, url))
            after = e.headers.get("Retry-After", "") if e.headers else ""
            if after.isdigit():
                if int(after) > 30:
                    raise Fail("%s asks to wait %s seconds before retrying (HTTP %s)" % (url, after, e.code))
                wait = max(wait, int(after))
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise Fail("cannot reach %s: %s" % (url, e))
        time.sleep(wait)


def get_json(url):
    try:
        return json.loads(get(url).decode("utf-8"))
    except (ValueError, UnicodeError):
        raise Fail("%s did not answer with JSON" % url)


# ---------------------------------------------------------------- a strict YAML reader

class YamlError(Exception):
    pass


_NULL = {"~", "null", "Null", "NULL"}
_BOOL = {"true": True, "True": True, "TRUE": True, "false": False, "False": False, "FALSE": False}
_INT = re.compile(r"[-+]?(?:0|[1-9][0-9]*)")
# Plain values PyYAML would read as something this reader does not produce (YAML 1.1 booleans
# such as yes/off, floats, other integer forms, timestamps, merge and value keys): refuse them.
_OTHER = re.compile(
    r"yes|Yes|YES|no|No|NO|on|On|ON|off|Off|OFF|<<|="
    r"|[-+]?(?:[0-9][0-9_]*)\.[0-9_]*(?:[eE][-+][0-9]+)?|\.[0-9][0-9_]*(?:[eE][-+][0-9]+)?"
    r"|[-+]?[0-9][0-9_]*(?::[0-5]?[0-9])+\.[0-9_]*|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)"
    r"|[-+]?0b[0-1_]+|[-+]?0[0-7_]+|[-+]?(?:0|[1-9][0-9_]*)|[-+]?0x[0-9a-fA-F_]+"
    r"|[-+]?[1-9][0-9_]*(?::[0-5]?[0-9])+"
    r"|[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}(?:(?:[Tt]|[ \t]+)[0-9]{1,2}:[0-9]{2}:[0-9]{2}.*)?")
_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f",
            "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85",
            "_": "\xa0", "L": "\u2028", "P": "\u2029"}
_HEX = {"x": 2, "u": 4, "U": 8}
_KEY = re.compile(r"([A-Za-z_][A-Za-z0-9_]*):(?: (.*)|)$")


def parse_yaml(text):
    """Read the YAML that PyYAML's default dumper writes for dart_data: a block mapping of plain
    keys whose values are block mappings, block sequences of scalars, the empty [] or {}, and
    plain, single-quoted or double-quoted scalars (possibly over several lines). Anything else
    (tabs, comments, anchors, tags, block scalars, flow collections, YAML 1.1 values such as yes
    or 1.5) raises YamlError rather than being read in a way that might differ from PyYAML."""
    if any(c in text for c in "\t\r\x85\u2028\u2029\ufeff"):
        raise YamlError("tabs, carriage returns, byte order marks and Unicode line breaks are not supported")
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    if lines == ["{}"]:
        return {}
    if not lines:
        raise YamlError("empty document")
    reader = _Reader(lines)
    value = reader.mapping(0)
    if reader.i != len(lines):
        reader.fail("unexpected text")
    return value


class _Reader:
    def __init__(self, lines):
        self.lines, self.i = lines, 0

    def fail(self, msg):
        raise YamlError("line %d: %s" % (self.i + 1, msg))

    def indent(self, i):
        line = self.lines[i]
        return len(line) - len(line.lstrip(" "))

    def mapping(self, ind):
        out = {}
        while self.i < len(self.lines):
            line = self.lines[self.i]
            if not line.strip(" "):
                self.fail("unexpected blank line")
            n = self.indent(self.i)
            if n < ind:
                break
            if n > ind:
                self.fail("unexpected indentation")
            m = _KEY.match(line[ind:])
            if not m:
                self.fail("expected a plain key followed by ':'")
            key = m.group(1)
            if key in out:
                self.fail("duplicate key %s" % key)
            if m.group(2) is None:   # "key:" then a block collection on the next lines
                self.i += 1
                nxt = self.lines[self.i] if self.i < len(self.lines) else ""
                if nxt.strip(" ") and self.indent(self.i) == ind and nxt[ind:].startswith("- "):
                    out[key] = self.sequence(ind)
                elif nxt.strip(" ") and self.indent(self.i) == ind + 2:
                    out[key] = self.mapping(ind + 2)
                else:
                    self.fail("a key without a value")
            else:
                out[key] = self.scalar(m.group(2), ind)
        return out

    def sequence(self, ind):
        out = []
        while self.i < len(self.lines):
            line = self.lines[self.i]
            if not line.strip(" ") or self.indent(self.i) != ind or not line[ind:].startswith("- "):
                break
            value = self.scalar(line[ind + 2:], ind)
            if isinstance(value, (list, dict)):
                self.fail("nested collections in a sequence are not supported")
            out.append(value)
        return out

    def continuation(self, parent):
        """The next line belongs to the current scalar: blank or indented beyond the parent."""
        j = self.i + 1
        return j < len(self.lines) and (not self.lines[j].strip(" ") or self.indent(j) > parent)

    def scalar(self, rest, parent):
        if rest in ("[]", "{}"):
            self.i += 1
            return [] if rest == "[]" else {}
        if rest[:1] in ("'", '"'):
            return self.quoted(rest, parent)
        return self.plain(rest, parent)

    def quoted(self, rest, parent):
        q = rest[0]
        parts, s, j = [], rest[1:], 0
        while True:
            while j < len(s):
                if q == "'" and s[j] == "'":
                    if s[j + 1:j + 2] == "'":
                        j += 2
                        continue
                    break
                if q == '"' and s[j] == "\\":
                    j += 2
                    continue
                if q == '"' and s[j] == '"':
                    break
                j += 1
            if j < len(s):   # the closing quote
                parts.append(s[:j])
                if s[j + 1:].strip(" "):
                    self.fail("text after a quoted value")
                self.i += 1
                break
            parts.append(s)
            if not self.continuation(parent):
                self.fail("unterminated quoted value")
            self.i += 1
            s, j = self.lines[self.i], 0
        return _fold(parts, q, self)

    def plain(self, rest, parent):
        if not rest.strip(" ") or rest != rest.strip(" "):
            self.fail("an empty value or one with surrounding spaces")
        if rest[0] in ",[]{}#&*!|>%@`" or (rest[0] in "-?:" and rest[1:2] in ("", " ")):
            self.fail("a value starting with %r is not supported" % rest[0])
        parts = [rest]
        while self.continuation(parent):
            self.i += 1
            parts.append(self.lines[self.i])
        if not parts[-1].strip(" "):
            self.fail("blank lines after a value")
        for p in parts:
            if ": " in p or p.rstrip(" ").endswith(":") or " #" in p or p.strip(" ").startswith("#"):
                self.fail("a plain value containing ': ' or ' #' is not supported")
        text = _fold(parts, "", self)
        if _OTHER.fullmatch(text) and not _INT.fullmatch(text):
            self.i -= len(parts) - 1   # report the value's first line
            self.fail("the plain value %r has a YAML type this reader does not support" % text)
        self.i += 1
        if text in _NULL:
            return None
        if text in _BOOL:
            return _BOOL[text]
        return int(text) if _INT.fullmatch(text) else text


def _fold(parts, q, reader):
    """Join the lines of a flow scalar: a line break becomes a space, n empty lines become n
    newlines, and the spaces around each break are dropped (an escaped break joins directly)."""
    out, blank, escaped = [], 0, False
    for k, raw in enumerate(parts):
        last = k == len(parts) - 1
        s = raw if k == 0 else raw.lstrip(" ")
        if k > 0 and not last and not s.strip(" "):
            if escaped:
                reader.fail("an escaped line break followed by a blank line is not supported")
            blank += 1
            continue
        if k > 0 and not escaped:
            out.append("\n" * blank if blank else " ")
        blank = 0
        if q == '"':
            text, escaped = _unescape(s, last, reader)
        else:
            text, escaped = s.replace("''", "'") if q == "'" else s, False
            if not last:
                text = text.rstrip(" ")
        out.append(text)
    return "".join(out)


def _unescape(s, last, reader):
    """Decode a double-quoted line; strip unescaped trailing spaces unless it is the last line.
    Returns the text and whether the line ends with an escaped line break."""
    chars, j = [], 0   # (character, came from an escape)
    while j < len(s):
        c = s[j]
        if c != "\\":
            chars.append((c, False))
            j += 1
            continue
        if j + 1 == len(s):
            if last:
                reader.fail("a backslash before the closing quote")
            return "".join(c for c, _ in chars), True
        e = s[j + 1]
        if e in _ESCAPES:
            chars.append((_ESCAPES[e], True))
            j += 2
        elif e in _HEX:
            digits = s[j + 2:j + 2 + _HEX[e]]
            if not re.fullmatch(r"[0-9A-Fa-f]{%d}" % _HEX[e], digits):
                reader.fail("a malformed \\%s escape" % e)
            codepoint = int(digits, 16)
            if codepoint > 0x10FFFF or 0xD800 <= codepoint <= 0xDFFF:
                reader.fail("an escape outside the Unicode scalar range")
            chars.append((chr(codepoint), True))
            j += 2 + _HEX[e]
        else:
            reader.fail("an unknown escape \\%s" % e)
    if not last:
        while chars and chars[-1] == (" ", False):
            chars.pop()
    return "".join(c for c, _ in chars), False


# ---------------------------------------------------------------- the data repository

CITES = "(?:MOD)?CITE"   # module logic cites both kinds
WANTED = re.compile(
    r"LICENSE\.md|db/(?:ringapp/(?:ring/RING_[0-9]{6,}/(?:data|properties|dimensions|subsets)"
    r"|property/PROP_[0-9]{6,}/(?:data|metaproperties)"
    r"|(?:citation/CITE|keyword/KWD|logic/LOG|dimension/DIM|subset/SUBSET|metaproperty/METAPROP"
    r"|erratum/ERR)_[0-9]{6,})|publications/publication/PUB_[0-9]{6,}"
    r"|moduleapp/(?:citation/MODCITE_[0-9]{6,}|logic/MODLOG_[0-9]{6,}))\.yaml")
DETAILS = re.compile(r"db/ringapp/ring/(RING_[0-9]{6,})/\1_details\.html")


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def verified_files(raw, sha, tree):
    """The files the index needs, from the archive of commit SHA, each checked against the blob id
    GitHub's tree lists for it. Returns ({path: text}, [paths of expanded-details pages])."""
    if not isinstance(tree, dict) or tree.get("truncated") is not False or not isinstance(tree.get("tree"), list):
        raise Fail("GitHub did not list the whole file tree of dart_data")
    blobs = {e.get("path"): e.get("sha") for e in tree["tree"]
             if isinstance(e, dict) and e.get("type") == "blob" and isinstance(e.get("path"), str)}
    wanted = {p for p in blobs if WANTED.fullmatch(p)}
    if not any(p.startswith("db/ringapp/ring/") for p in wanted):
        raise Fail("the dart_data tree has no ring files; its layout has changed")
    files = {}
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
            with tarfile.open(fileobj=compressed, mode="r|") as tf:
                for m in tf:
                    top, _, path = m.name.partition("/")
                    if not m.isfile() or path not in wanted:
                        continue
                    if top != "dart_data-" + sha:
                        raise Fail("the archive is not of commit %s" % sha)
                    data = tf.extractfile(m).read()
                    if blob_id(data) != blobs[path]:
                        raise Fail("%s in the archive does not match GitHub's blob id" % path)
                    try:
                        files[path] = data.decode("utf-8")
                    except UnicodeError:
                        raise Fail("%s is not UTF-8" % path)
            while compressed.read(65536):   # let gzip check its trailer
                pass
    except (tarfile.TarError, EOFError, zlib.error, OSError) as e:
        raise Fail("the archive from GitHub is damaged or incomplete (%s)" % e)
    if set(files) != wanted:
        raise Fail("the archive lacks %d of the %d files GitHub lists" % (len(wanted - set(files)), len(wanted)))
    return files, sorted(p for p in blobs if DETAILS.fullmatch(p))


def read_dir(root):
    """The same files from a local copy of dart_data (a clone or an extracted archive)."""
    root = Path(root)
    if not (root / "db" / "ringapp" / "ring").is_dir():
        raise Fail("%s is not a copy of dart_data (it has no db/ringapp/ring)" % root)
    files, details = {}, []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and WANTED.fullmatch(rel):
            try:
                files[rel] = p.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as e:
                raise Fail("cannot read %s: %s" % (p, e))
        elif p.is_file() and DETAILS.fullmatch(rel):
            details.append(rel)
    return files, details


# ---------------------------------------------------------------- building the index

def kind(v):
    return ("null" if v is None else "bool" if isinstance(v, bool) else "int" if isinstance(v, int)
            else "str" if isinstance(v, str) else "list" if isinstance(v, list) else "map" if isinstance(v, dict)
            else "other")


class Data:
    """Checks fields while reading the parsed files; every failure names the file and field."""

    def __init__(self, files):
        self.files, self.parsed = files, {}

    def load(self, path):
        if path not in self.parsed:
            try:
                value = parse_yaml(self.files[path])
            except YamlError as e:
                raise Fail("cannot read %s: %s" % (path, e))
            if not isinstance(value, dict):
                raise Fail("%s is not a mapping" % path)
            self.parsed[path] = value
        return self.parsed[path]

    def field(self, d, key, spec, where):
        if key not in d:
            raise Fail("unexpected data in %s: no field %r" % (where, key))
        v = d[key]
        if kind(v) not in spec.split("|"):
            raise Fail("unexpected data in %s: %r is %s, expected %s" % (where, key, kind(v), spec))
        return v

    def ids(self, d, key, prefix, where, ints=None):
        """A list of ids; with INTS, plain numbers n are read as INTS_00000n (metaproperty files
        cite by number)."""
        v = self.field(d, key, "list", where)
        if ints:
            v = ["%s_%06d" % (ints, x) if kind(x) == "int" and x > 0 else x for x in v]
        if any(not isinstance(x, str) or not re.fullmatch(prefix + r"_[0-9]{6,}", x) for x in v):
            raise Fail("unexpected data in %s: %r is not a list of %s ids" % (where, key, prefix))
        return v

    def ref(self, d, key, prefix, where, null=False):
        v = self.field(d, key, "str|null" if null else "str", where)
        if v is not None and not re.fullmatch(prefix + r"_[0-9]{6,}", v):
            raise Fail("unexpected data in %s: %r is not a %s id" % (where, key, prefix))
        return v

    def objects(self, folder, prefix):
        """{id: (path, mapping)} of the files folder/PREFIX_n.yaml."""
        out = {}
        pat = re.compile(re.escape(folder) + r"/(%s_[0-9]{6,})\.yaml" % prefix)
        for path in sorted(self.files):
            m = pat.fullmatch(path)
            if m:
                out[m.group(1)] = (path, self.load(path))
        return out

    def dirs(self, folder, prefix):
        """{id: {file stem: path}} of the files folder/PREFIX_n/stem.yaml."""
        out = {}
        pat = re.compile(re.escape(folder) + r"/(%s_[0-9]{6,})/([a-z]+)\.yaml" % prefix)
        for path in sorted(self.files):
            m = pat.fullmatch(path)
            if m:
                out.setdefault(m.group(1), {})[m.group(2)] = path
        return out


def build(files, details):
    """The index the commands read, from the dart_data files."""
    d = Data(files)
    f, ids, ref = d.field, d.ids, d.ref
    lic = files.get("LICENSE.md", "").strip().splitlines()
    index = {"version": INDEX_VERSION, "license": lic[0].strip() if lic else "(no LICENSE.md)"}

    pubs = {}
    for pid, (w, x) in d.objects("db/publications/publication", "PUB").items():
        pubs[pid] = {k: f(x, k, "str|int|null", w) for k in
                     ("authors", "title", "year", "journal", "volume", "number", "pages", "publisher",
                      "book_title", "doi", "url")}
    index["pubs"] = pubs
    for key, folder, prefix in (("cites", "db/ringapp/citation", "CITE"), ("modcites", "db/moduleapp/citation", "MODCITE")):
        index[key] = {cid: [ref(x, "publication", "PUB", w), f(x, "location", "str|null", w) or ""]
                      for cid, (w, x) in d.objects(folder, prefix).items()}
    index["keywords"] = {k: {"name": f(x, "name", "str", w), "description": f(x, "description", "str|null", w)}
                         for k, (w, x) in d.objects("db/ringapp/keyword", "KWD").items()}
    index["dims"] = {k: {"name": f(x, "name", "str", w), "definition": f(x, "definition", "str", w),
                         "symmetric": f(x, "symmetric", "bool|null", w) is not False}
                     for k, (w, x) in d.objects("db/ringapp/dimension", "DIM").items()}
    index["subsets"] = {k: {"name": f(x, "name", "str", w), "definition": f(x, "definition", "str", w)}
                        for k, (w, x) in d.objects("db/ringapp/subset", "SUBSET").items()}
    index["metaprops"] = {k: {"name": f(x, "name", "str", w), "definition": f(x, "definition", "str", w)}
                          for k, (w, x) in d.objects("db/ringapp/metaproperty", "METAPROP").items()}
    index["errata"] = {k: {"at": ref(x, "error_location", "CITE", w), "description": f(x, "description", "str", w),
                           "corrected": ids(x, "corrected_location", "CITE", w),
                           "example": ref(x, "example", "RING", w, null=True)}
                       for k, (w, x) in d.objects("db/ringapp/erratum", "ERR").items()}

    def logic(folder, prefix, pred):
        out = {}
        for k, (w, x) in d.objects(folder, prefix).items():
            atoms = f(x, "hyps", "str", w) + " AND " + f(x, "concs", "str", w)
            out[k] = {"readable": f(x, "readable", "str", w), "active": f(x, "active", "bool", w),
                      "cites": ids(x, "citation", CITES, w),
                      "mirror": x.get("symmetric") is False,
                      "props": sorted(set(re.findall(pred, atoms)))}
        return out
    index["logic"] = logic("db/ringapp/logic", "LOG", r'ring_deduced\((?:"has"|"lacks"|[A-Z]),[0-4],([0-9]+)\)')
    index["modlogic"] = logic("db/moduleapp/logic", "MODLOG", r'module_deduced\((?:"has"|"lacks"|[A-Z]),([0-9]+)\)')

    props = {}
    for pid, paths in d.dirs("db/ringapp/property", "PROP").items():
        if "data" not in paths:
            raise Fail("%s has no data.yaml" % pid)
        w = paths["data"]
        x = d.load(w)
        p = {"name": f(x, "name", "str", w), "definition": f(x, "definition", "str", w),
             "symmetric": f(x, "symmetric", "bool", w), "commutative_only": f(x, "commutative_only", "bool", w),
             "cites": ids(x, "citation", "CITE", w), "meta": {}}
        if "metaproperties" in paths:
            w = paths["metaproperties"]
            for mid, y in d.load(w).items():
                where = "%s (%s)" % (w, mid)
                if not re.fullmatch(r"METAPROP_[0-9]{6,}", mid) or kind(y) != "map" or y.get("metaproperty") != mid:
                    raise Fail("unexpected data in %s" % where)
                p["meta"][mid] = [f(y, "has_metaproperty", "bool|null", where),
                                  ref(y, "example", "RING", where, null=True),
                                  ids(y, "citation", "CITE", where, ints="CITE")]
        props[pid] = p
    index["props"] = props

    has_details = {DETAILS.fullmatch(p).group(1) for p in details}
    rings = {}
    for rid, paths in d.dirs("db/ringapp/ring", "RING").items():
        if "data" not in paths or "properties" not in paths:
            raise Fail("%s lacks data.yaml or properties.yaml" % rid)
        w = paths["data"]
        x = d.load(w)
        r = {"name": f(x, "name", "str", w), "description": f(x, "description", "str|null", w) or "",
             "notes": f(x, "notes", "str|null", w), "commutative": f(x, "is_commutative", "bool|null", w),
             "keywords": ids(x, "keywords", "KWD", w), "cites": ids(x, "citation", "CITE", w),
             "details": rid in has_details, "props": {}, "dims": {}, "subsets": {}}
        w = paths["properties"]
        for pid, y in d.load(w).items():
            where = "%s (%s)" % (w, pid)
            if pid not in props or kind(y) != "map" or y.get("property") != pid or y.get("ring") != rid:
                raise Fail("unexpected data in %s: not a property of this ring known to DaRT" % where)
            r["props"][pid] = [f(y, "has_on_left", "bool|null", where), f(y, "has_on_right", "bool|null", where),
                               f(y, "reason_left", "str|null", where), f(y, "reason_right", "str|null", where),
                               ids(y, "citation_left", "CITE", where), ids(y, "citation_right", "CITE", where)]
        if "dimensions" in paths:
            w = paths["dimensions"]
            for did, y in d.load(w).items():
                where = "%s (%s)" % (w, did)
                if did not in index["dims"] or kind(y) != "map" or y.get("dimension_type") != did:
                    raise Fail("unexpected data in %s" % where)
                r["dims"][did] = [f(y, "left_dimension", "str|int|null", where),
                                  f(y, "right_dimension", "str|int|null", where),
                                  f(y, "reason_left", "str|null", where), f(y, "reason_right", "str|null", where),
                                  ids(y, "citation", "CITE", where)]
        if "subsets" in paths:
            w = paths["subsets"]
            for sid, y in d.load(w).items():
                where = "%s (%s)" % (w, sid)
                if sid not in index["subsets"] or kind(y) != "map" or y.get("subset_type") != sid:
                    raise Fail("unexpected data in %s" % where)
                r["subsets"][sid] = [f(y, "subset", "str|int|null", where), f(y, "reason", "str|null", where),
                                     ids(y, "citation", "CITE", where)]
        rings[rid] = r
    index["rings"] = rings
    if not rings or not props:
        raise Fail("no rings or no properties were found; the layout of dart_data has changed")
    try:
        check_index(index)
    except ValueError as e:
        raise Fail("the DaRT files could not produce a valid index (%s)" % e) from e
    return index


def check_index(index, cached=False):
    """Raise ValueError unless INDEX has every field the commands read, of the right type (a
    cache file can be damaged, or written by another version of this script)."""
    def need(ok):
        if not ok:
            raise ValueError("damaged index")

    def obj(x, **fields):   # a mapping whose FIELDS have the given types
        need(isinstance(x, dict))
        for k, t in fields.items():
            need(k in x and isinstance(x[k], t))

    def table(k, **fields):
        need(isinstance(index.get(k), dict))
        for x in index[k].values():
            obj(x, **fields)
        return index[k]

    def rows(d, n, keys):
        need(isinstance(d, dict))
        for k, v in d.items():
            need(k in keys and isinstance(v, list) and len(v) == n)

    S, N, B, L = str, type(None), bool, list
    obj(index, version=int, license=S)
    need(index["version"] == INDEX_VERSION)
    if cached:
        obj(index, commit=S, date=S)
    table("pubs")
    for k in ("cites", "modcites"):
        need(isinstance(index.get(k), dict) and all(isinstance(v, list) and len(v) == 2 and isinstance(v[1], S)
                                                    for v in index[k].values()))
    table("keywords", name=S)
    table("dims", name=S, symmetric=B)
    table("subsets", name=S)
    table("metaprops", name=S)
    table("errata", at=S, description=S, corrected=L)
    for k in ("logic", "modlogic"):
        table(k, readable=S, active=B, mirror=B, cites=L, props=L)
    props = table("props", name=S, definition=S, symmetric=B, commutative_only=B, cites=L, meta=dict)
    for p in props.values():
        rows(p["meta"], 3, index["metaprops"])
    rings = table("rings", name=S, description=S, notes=(S, N), commutative=(B, N), keywords=L, cites=L,
                  details=B, props=dict, dims=dict, subsets=dict)
    for r in rings.values():
        rows(r["props"], 6, props)
        need(all(x is None or isinstance(x, B) for v in r["props"].values() for x in v[:2]))
        need(all(isinstance(v[4], L) and isinstance(v[5], L) for v in r["props"].values()))
        rows(r["dims"], 5, index["dims"])
        rows(r["subsets"], 3, index["subsets"])


# ---------------------------------------------------------------- the cache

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


def read_index():
    index = read_json(CACHE / "index.json")
    try:
        check_index(index, cached=True)
    except (ValueError, TypeError, AttributeError):
        return None
    return index


def warn_stale(index, error):
    print("dart.py: could not check GitHub for newer DaRT data (%s); using the cached data at "
          "commit %s of %s" % (error, index["commit"][:7], index["date"]), file=sys.stderr)


def cached_data(refresh_after=86400):
    """The cached index, refreshed from GitHub when the last check is more than a day old. A
    failed refresh keeps the previous index (with a warning); without one it fails."""
    lock = None
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        lock = (CACHE / "refresh.lock").open("a+b")
        if fcntl is not None:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        else:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        index = read_index()
        state = read_json(CACHE / "state.json")
        state = state if isinstance(state, dict) else {}
        checked = state.get("checked")
        now = time.time()
        if index and type(checked) in (int, float) and now - refresh_after < checked <= now:
            if state.get("error"):
                warn_stale(index, state["error"])
            return index
        try:
            index = refresh(index)
        except Fail as e:
            write_atomic(CACHE / "state.json", json.dumps({"checked": now, "error": str(e)}))
            if not index:
                raise Fail("no DaRT data is cached yet and getting it from GitHub failed: %s" % e)
            warn_stale(index, e)
            return index
        write_atomic(CACHE / "state.json", json.dumps({"checked": now, "commit": index["commit"]}))
        return index
    except OSError as e:
        index = read_index()
        if index:
            print("dart.py: cannot use the cache directory %s (%s); using the cached data at commit %s of %s"
                  % (CACHE, e, index["commit"][:7], index["date"]), file=sys.stderr)
            return index
        raise Fail("cannot use the cache directory %s: %s" % (CACHE, e))
    finally:
        if lock:
            lock.close()


def refresh(index):
    head = get_json(API + "/commits/HEAD")
    try:
        sha, tree, date = head["sha"], head["commit"]["tree"]["sha"], head["commit"]["committer"]["date"]
    except (KeyError, TypeError):
        raise Fail("unexpected answer from GitHub about the newest dart_data commit")
    if not (isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha) and isinstance(tree, str)
            and re.fullmatch(r"[0-9a-f]{40}", tree) and isinstance(date, str)
            and re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date)):
        raise Fail("unexpected commit, tree or date from GitHub")
    if index and index["commit"] == sha:
        return index
    listing = get_json(API + "/git/trees/%s?recursive=1" % tree)
    raw = get(ARCHIVE % sha, timeout=180, limit=MAX_ARCHIVE)
    if raw[:2] != b"\x1f\x8b":
        raise Fail("codeload.github.com did not send a gzip archive")
    new = build(*verified_files(raw, sha, listing))
    new.update(commit=sha, date=date[:10])
    write_atomic(CACHE / "index.json", json.dumps(new, ensure_ascii=False, separators=(",", ":")))
    return new


def load(data_dir=None):
    if data_dir:
        index = build(*read_dir(data_dir))
        index.update(commit="local copy %s" % data_dir, date="(local)")
        return index
    return cached_data()


# ---------------------------------------------------------------- reading the index

def fold(s):
    """Lowercase text without accents, for word search."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def norm(s):
    """A name for comparison: no accents, case, spaces, $, braces, backslashes or punctuation."""
    return re.sub("[\\s$\\\\{}_\\-\u2013'\u2019.,()]", "", fold(s))


def num(xid):
    return int(xid.rsplit("_", 1)[1])


def ring_url(rid):
    return "%s/rings/ring/%d/" % (SITE, num(rid))


def prop_url(pid):
    return "%s/properties/property/%d/" % (SITE, num(pid))


class Dart:
    def __init__(self, index):
        self.x = index

    def lookup(self, text, table, prefix, url_path, kind_name, listing):
        """An id from an id (PREFIX_000012 or 12), a DaRT link, or a unique name."""
        s = text.strip()
        if not s:
            raise Fail("empty %s" % kind_name)
        if any(c.isdigit() and not c.isascii() for c in s):
            raise Fail("%r contains digits other than 0-9" % s)
        m = (re.fullmatch(r"%s_([0-9]{1,9})" % prefix, s, re.I) or re.fullmatch(r"([0-9]{1,9})", s)
             or re.fullmatch(r"(?:https?://)?ringtheory\.herokuapp\.com/%s([0-9]{1,9})/?(?:[?#].*)?" % url_path, s))
        if m:
            xid = "%s_%06d" % (prefix, int(m.group(1)))
            if xid not in table:
                raise Fail("DaRT has no %s %s (try: dart.py %s WORD)" % (kind_name, xid, listing))
            return xid
        key = norm(s)
        if not key:
            raise Fail("%r is not a %s id or name" % (s, kind_name))
        exact = [k for k, v in table.items() if norm(v["name"]) == key]
        if len(exact) == 1:
            return exact[0]
        part = exact or [k for k, v in table.items() if key in norm(v["name"])]
        if len(part) == 1:
            return part[0]
        if not part:
            raise Fail("no %s is named like %r (try: dart.py %s WORD)" % (kind_name, s, listing))
        raise Fail("%r matches %d %s names: %s; use the id" % (s, len(part), kind_name, "; ".join(
            "%s %s" % (k, table[k]["name"]) for k in sorted(part)[:12]) + ("; ..." if len(part) > 12 else "")))

    def ring(self, s):
        return self.lookup(s, self.x["rings"], "RING", r"rings/ring/", "ring", "rings")

    def prop(self, s):
        return self.lookup(s, self.x["props"], "PROP", r"(?:comm)?properties/property/", "property", "properties")

    def shown(self, rid):
        """The properties DaRT's page of a ring shows: all for a commutative ring, else those not
        restricted to commutative rings."""
        comm = self.x["rings"][rid]["commutative"]
        return [p for p, v in self.x["props"].items() if comm or not v["commutative_only"]]

    def value(self, rid, pid, side):
        """True, False or None (unknown) for a side ("left", "right") or None (no side)."""
        v = self.x["rings"][rid]["props"].get(pid)
        if v is None:
            return None
        if side == "right":
            return v[1]
        if side == "left" or v[0] == v[1]:
            return v[0]
        return None

    def cite(self, cid):
        c = self.x["modcites" if cid.startswith("MOD") else "cites"].get(cid)
        if not c:
            return "%s (not in the data)" % cid
        pub = self.x["pubs"].get(c[0])
        text = publication(pub) if pub else c[0]
        return "%s%s  [%s]" % (text, ", " + c[1] if c[1].strip(" .,") else "", cid)

    def errata(self, cids):
        return ["Erratum %s for %s: %s%s" % (e, x["at"], one_line(x["description"]),
                                             " Corrected in: %s." % ", ".join(x["corrected"]) if x["corrected"] else "")
                for e, x in sorted(self.x["errata"].items()) if x["at"] in cids]

    def data_line(self, path):
        commit = self.x["commit"]
        if re.fullmatch(r"[0-9a-f]{40}", commit):
            return "Data file: %s/blob/%s/%s" % (GITHUB, commit, path)
        return "Data file: %s" % path


def publication(p):
    parts = []
    for k in ("authors", "title"):
        if p.get(k):
            parts.append(str(p[k]).rstrip("."))
    venue = p.get("journal") or p.get("book_title") or p.get("publisher") or ""
    if venue:
        if p.get("journal") and p.get("volume"):
            venue += " %s" % p["volume"] + ("(%s)" % p["number"] if p.get("number") else "")
        if p.get("pages"):
            venue += ", %s" % p["pages"]
        parts.append(str(venue))
    text = ". ".join(parts) + (" (%s)" % p["year"] if p.get("year") else "")
    if p.get("doi"):
        text += ", doi:%s" % p["doi"]
    elif p.get("url"):
        text += ", %s" % p["url"]
    return text


LINKS = [(re.compile(r"(?:https?://ringtheory\.herokuapp\.com)?/?rings/ring/([0-9]+)/?"), "RING"),
         (re.compile(r"(?:https?://ringtheory\.herokuapp\.com)?/?keywords/keyword/([0-9]+)/?"), "KWD"),
         (re.compile(r"(?:https?://ringtheory\.herokuapp\.com)?/?modules/([0-9]+)/?"), "MOD")]


def unlink(s):
    """DaRT's texts contain HTML links (<a href="/rings/ring/69">...</a>): keep the text and name
    the target by its id, or by its URL when it is outside DaRT."""
    def link(m):
        href, text = m.group(1), m.group(2)
        for pat, prefix in LINKS:
            hit = pat.fullmatch(href)
            if hit:
                return "%s (%s_%06d)" % (text, prefix, int(hit.group(1)))
        return "%s (%s)" % (text, href) if href.startswith(("http://", "https://")) else text
    return re.sub(r'<a\s+href="([^"]*)"\s*>(.*?)</a>', link, s, flags=re.S | re.I)


def one_line(s, limit=None):
    s = re.sub(r"\s+", " ", unlink(s or "")).strip()
    return s if not limit or len(s) <= limit else s[:limit - 3].rstrip() + "..."


def wrap(items, indent="    "):
    return textwrap.fill("; ".join(items), WIDTH, initial_indent=indent, subsequent_indent=indent,
                         break_long_words=False, break_on_hyphens=False) or indent + "none"


def mark(v):
    return {True: "has", False: "lacks", None: "unknown"}[v]


# ---------------------------------------------------------------- commands

def words_match(text, words):
    t = fold(text)
    return all(fold(w) in t for w in words)


def cmd_rings(b, args, every):
    hits = [rid for rid, r in sorted(b.x["rings"].items())
            if words_match(" ".join([r["name"], r["description"], r["notes"] or ""] +
                                    [b.x["keywords"].get(k, {}).get("name", "") for k in r["keywords"]]), args)]
    cap = len(hits) if every else SHOWN_LIST
    for rid in hits[:cap]:
        r = b.x["rings"][rid]
        comm = {True: "commutative", False: "noncommutative", None: "commutativity unknown"}[r["commutative"]]
        print("%s  %s  (%s)  %s" % (rid, one_line(r["name"]), comm, ring_url(rid)))
    print("(%d rings%s)" % (len(hits), ", first %d shown; --all lists them" % cap if len(hits) > cap else ""))


def cmd_ring(b, args, every):
    if len(args) != 1:
        raise Fail('usage: dart.py ring RING  (quote a name with spaces)')
    rid = b.ring(args[0])
    r, props = b.x["rings"][rid], b.x["props"]
    print("%s  %s  %s" % (rid, one_line(r["name"]), ring_url(rid)))
    print("Description: %s" % one_line(r["description"]))
    if r["notes"]:
        print("Notes: %s" % one_line(r["notes"]))
    print("Commutative: %s" % {True: "yes", False: "no", None: "unknown"}[r["commutative"]])
    if r["keywords"]:
        print("Keywords: %s" % "; ".join("%s (%s)" % (b.x["keywords"].get(k, {}).get("name", "?"), k)
                                         for k in r["keywords"]))
    if r["details"]:
        print("Expanded details: %s/rings/ring/%d/expanded-details/" % (SITE, num(rid)))
        details_path = "db/ringapp/ring/%s/%s_details.html" % (rid, rid)
        print("  " + b.data_line(details_path))
    print("References:" + ("" if r["cites"] else " none recorded"))
    for c in r["cites"]:
        print("    " + b.cite(c))
    for line in b.errata(r["cites"]):
        print("    " + line)
    shown = b.shown(rid)
    name = lambda p: props[p]["name"]
    if r["commutative"]:
        groups = {True: [], False: [], None: [], "differ": []}
        for p in sorted(shown, key=lambda p: name(p).lower()):
            left, right = b.value(rid, p, None if props[p]["symmetric"] else "left"), b.value(rid, p, "right")
            groups[left if props[p]["symmetric"] or left == right else "differ"].append(p)
        print("\nProperties (a commutative ring: left and right agree; %d):" % len(shown))
        for v in (True, False, None):
            print("  %s (%d):" % ({True: "Has", False: "Lacks", None: "Unknown"}[v], len(groups[v])))
            print(wrap([name(p) for p in groups[v]]))
        if groups["differ"]:   # not expected for a commutative ring; shown as recorded
            print("  Recorded differently on the left and on the right (%d):" % len(groups["differ"]))
            print(wrap(["%s (left %s, right %s)" % (name(p), mark(b.value(rid, p, "left")),
                                                     mark(b.value(rid, p, "right"))) for p in groups["differ"]]))
    else:
        sym = sorted((p for p in shown if props[p]["symmetric"]), key=lambda p: name(p).lower())
        print("\nProperties without a side (%d):" % len(sym))
        for v in (True, False, None):
            rows = [p for p in sym if b.value(rid, p, None) is v]
            print("  %s (%d):" % ({True: "Has", False: "Lacks", None: "Unknown"}[v], len(rows)))
            print(wrap([name(p) for p in rows]))
        sided = sorted((p for p in shown if not props[p]["symmetric"]), key=lambda p: name(p).lower())
        print("\nProperties with a left and a right version (%d):" % len(sided))
        cats = [("On both sides", lambda l, r: l is True and r is True),
                ("On the left only (lacks it on the right)", lambda l, r: l is True and r is False),
                ("On the right only (lacks it on the left)", lambda l, r: l is False and r is True),
                ("On neither side", lambda l, r: l is False and r is False),
                ("Known on one side only", lambda l, r: (l is None) != (r is None)),
                ("Unknown on both sides", lambda l, r: l is None and r is None)]
        for label, test in cats:
            rows = [p for p in sided if test(b.value(rid, p, "left"), b.value(rid, p, "right"))]
            if not rows and label.startswith(("On the", "Known")):
                continue
            print("  %s (%d):" % (label, len(rows)))
            if label.startswith("Known"):
                print(wrap(["%s (left %s, right %s)" % (name(p), mark(b.value(rid, p, "left")),
                                                         mark(b.value(rid, p, "right"))) for p in rows]))
            else:
                print(wrap([name(p) for p in rows]))
        hidden = len(props) - len(shown)
        if hidden:
            print("  (%d properties defined only for commutative rings are left out, as on DaRT's page)" % hidden)
    if r["dims"]:
        print("\nDimensions:")
        for did, (left, right, _, _, _) in sorted(r["dims"].items()):
            dim = b.x["dims"][did]
            show = lambda v: "unknown" if v in (None, "") else str(v)
            if dim["symmetric"] and left == right or right in (None, "") and dim["symmetric"]:
                print("    %s: %s" % (dim["name"], show(left)))
            else:
                print("    %s: left %s, right %s" % (dim["name"], show(left), show(right)))
    if r["subsets"]:
        print("\nSubsets:")
        for sid, (subset, _, _) in sorted(r["subsets"].items()):
            print("    %s: %s" % (b.x["subsets"][sid]["name"], one_line(str(subset))))
    print("\nAsk `dart.py why %s PROP` for the reason and citations behind a value." % rid)
    print(b.data_line("db/ringapp/ring/%s/properties.yaml" % rid))


def explain_reason(b, reason):
    """The reason, and DaRT's logic entry when the reason is a deduction."""
    if not reason:
        return ["Reason: none recorded"]
    out = ["Reason: %s" % one_line(reason)]
    m = re.match(r"Logic(?: \((rings|modules)\))? ([0-9]+):", reason)
    if m:
        lid = "%s_%06d" % ("MODLOG" if m.group(1) == "modules" else "LOG", int(m.group(2)))
        lg = b.x["modlogic" if lid.startswith("MOD") else "logic"].get(lid)
        if lg:
            out.append("  deduced by DaRT's logic entry %s: %s%s" % (
                lid, one_line(lg["readable"]), " (also used with left and right exchanged)" if lg["mirror"] else ""))
            out += ["    " + b.cite(c) for c in lg["cites"]]
    return out


def cmd_why(b, args, every):
    if len(args) != 2:
        raise Fail('usage: dart.py why RING PROP  (quote names with spaces)')
    rid, pid = b.ring(args[0]), b.prop(args[1])
    r, p = b.x["rings"][rid], b.x["props"][pid]
    print("%s  %s  %s" % (rid, one_line(r["name"]), ring_url(rid)))
    print("%s  %s%s  %s" % (pid, p["name"], "" if p["symmetric"] else " (has a left and a right version)", prop_url(pid)))
    if p["commutative_only"] and not r["commutative"]:
        print("(%s is defined for commutative rings; DaRT's page of this ring does not show it.)" % p["name"])
    v = r["props"].get(pid)
    if v is None:
        print("Not recorded in DaRT: unknown%s." % ("" if p["symmetric"] else " on both sides"))
    else:
        sides = [("Value", 0)] if p["symmetric"] and v[0] == v[1] else [("Left", 0), ("Right", 1)]
        for label, i in sides:
            print("%s: %s." % (label, mark(v[i])))
            for line in explain_reason(b, v[2 + i]):
                print("  " + line)
            cites = v[4 + i]
            if cites:
                print("  Citations:")
                for c in cites:
                    print("    " + b.cite(c))
                for line in b.errata(cites):
                    print("    " + line)
    print(b.data_line("db/ringapp/ring/%s/properties.yaml" % rid))


def cmd_properties(b, args, every):
    table = b.x["props"]
    hits = [k for k, v in sorted(table.items()) if words_match(v["name"] + " " + v["definition"], args)]
    if args:   # names first, then definitions
        hits.sort(key=lambda k: not words_match(table[k]["name"], args))
    cap = len(hits) if every else SHOWN_LIST
    for k in hits[:cap]:
        v = table[k]
        flags = "%s%s" % ("" if v["symmetric"] else "  (left/right)",
                          "  (commutative rings)" if v["commutative_only"] else "")
        print("%s  %s%s  %s" % (k, v["name"], flags, prop_url(k)))
        print("    " + one_line(v["definition"], 160))
    print("(%d ring properties%s)" % (len(hits),
                                      ", first %d shown; --all lists them" % cap if len(hits) > cap else ""))


def ring_lines(b, rids, cap):
    for rid in rids[:cap]:
        print("    %s  %s" % (rid, one_line(b.x["rings"][rid]["name"], 90)))
    if len(rids) > cap:
        print("    ... %d more (--all lists them)" % (len(rids) - cap))


def cmd_property(b, args, every):
    if len(args) != 1:
        raise Fail('usage: dart.py property PROP  (quote a name with spaces)')
    pid = b.prop(args[0])
    p = b.x["props"][pid]
    print("%s  %s  %s" % (pid, p["name"], prop_url(pid)))
    print("Definition: %s" % one_line(p["definition"]))
    print("Sides: %s" % ("none (the property has no left or right version)" if p["symmetric"]
                         else "a left and a right version"))
    if p["commutative_only"]:
        print("Defined for commutative rings: DaRT lists it for its commutative rings only.")
    if p["cites"]:
        print("References:")
        for c in p["cites"]:
            print("    " + b.cite(c))
    if p["meta"]:
        print("Metaproperties:")
        for mid, (has, example, _) in sorted(p["meta"].items()):
            if has is None:
                continue
            print("    %s %s%s" % ("has:" if has else "lacks:", b.x["metaprops"].get(mid, {}).get("name", mid),
                                   " (example %s)" % example if example else ""))
    rings = sorted(rid for rid, r in b.x["rings"].items() if r["commutative"] or not p["commutative_only"])
    cap = len(rings) if every else SHOWN_PROPERTY
    print("\nRings (%d%s):" % (len(rings), " commutative rings" if p["commutative_only"] else ""))
    if p["symmetric"]:
        for v in (True, False, None):
            rows = [rid for rid in rings if b.value(rid, pid, None) is v]
            print("  %s (%d):" % ({True: "Have it", False: "Lack it", None: "Unknown"}[v], len(rows)))
            ring_lines(b, rows, cap)
    else:
        cats = [("On both sides", lambda l, r: l is True and r is True),
                ("On the left only (lack it on the right)", lambda l, r: l is True and r is False),
                ("On the right only (lack it on the left)", lambda l, r: l is False and r is True),
                ("On neither side", lambda l, r: l is False and r is False),
                ("Known on one side only", lambda l, r: (l is None) != (r is None)),
                ("Unknown on both sides", lambda l, r: l is None and r is None)]
        for label, test in cats:
            rows = [rid for rid in rings if test(b.value(rid, pid, "left"), b.value(rid, pid, "right"))]
            print("  %s (%d):" % (label, len(rows)))
            if label.startswith("Known"):
                for rid in rows[:cap]:
                    print("    %s  %s  (left %s, right %s)" % (
                        rid, one_line(b.x["rings"][rid]["name"], 70), mark(b.value(rid, pid, "left")),
                        mark(b.value(rid, pid, "right"))))
                if len(rows) > cap:
                    print("    ... %d more (--all lists them)" % (len(rows) - cap))
            else:
                ring_lines(b, rows, cap)
    print("\nAsk `dart.py why RING %s` for a reason; `dart.py logic %s` for DaRT's implications." % (pid, pid))


def parse_terms(b, args):
    terms = []
    for a in args:
        s = a.strip()
        neg = re.match(r"(?:not\s+|~\s*|!\s*)", s, re.I)
        if neg:
            s = s[neg.end():]
        side = None
        m = re.match(r"(left|right)[\s-]+", s, re.I)
        if m:
            side, s = m.group(1).lower(), s[m.end():]
        m = re.search(r"\s+on\s+the\s+(left|right)\s*$", s, re.I)
        if m:
            if side:
                raise Fail("%r names a side twice" % a)
            side, s = m.group(1).lower(), s[:m.start()]
        pid = b.prop(s)
        p = b.x["props"][pid]
        if p["symmetric"] and side:
            raise Fail("%s has no left or right version in DaRT; drop %r from %r" % (p["name"], side, a))
        if not p["symmetric"] and not side:
            raise Fail('%s has a left and a right version in DaRT: write "left %s" or "right %s" (each side '
                       'is a separate term)' % (p["name"], p["name"], p["name"]))
        for q, qside, want in terms:
            if (q, qside) == (pid, side):
                raise Fail("%r %s an earlier term" % (a, "repeats" if want == (not neg) else "contradicts"))
        terms.append((pid, side, not neg))
    return terms


def term_text(b, t):
    pid, side, want = t
    name = b.x["props"][pid]["name"]
    return "%s%s%s" % ("" if want else "not ", name, " on the " + side if side else "")


def classify(values, terms):
    """match, out (a term is known to fail) or unknown."""
    if any(v is not None and v != want for v, (_, _, want) in zip(values, terms)):
        return "out"
    return "match" if all(v == want for v, (_, _, want) in zip(values, terms)) else "unknown"


def cmd_find(b, args, every, unknown=False):
    if not args:
        raise Fail('find takes at least one term, such as "right Noetherian" "not left Noetherian"')
    terms = parse_terms(b, args)
    cap = 10 ** 9 if every else SHOWN_FIND
    objs = sorted(b.x["rings"])
    comm_only = [t for t in terms if b.x["props"][t[0]]["commutative_only"]]
    if comm_only:
        objs = [r for r in objs if b.x["rings"][r]["commutative"]]
        print("(%s is defined for commutative rings: searching DaRT's %d commutative rings, as its "
              "commutative search does.)" % (b.x["props"][comm_only[0][0]]["name"], len(objs)))
    value = lambda o, t: b.value(o, t[0], t[1])
    label = lambda o: "%s  %s  %s" % (o, one_line(b.x["rings"][o]["name"], 70), ring_url(o))
    noun = "rings"
    groups = {"match": [], "unknown": [], "out": []}
    for o in objs:
        groups[classify([value(o, t) for t in terms], terms)].append(o)
    print("%s that are %s:" % (noun.capitalize(), " and ".join(term_text(b, t) for t in terms)))
    for o in groups["match"][:cap]:
        print("  " + label(o))
    n = len(groups["match"])
    print("(%d %s known%s; %d more not known either way; %d ruled out)" % (
        n, noun, ", first %d shown, --all lists them" % cap if n > cap else "", len(groups["unknown"]), len(groups["out"])))
    if not n:
        print("None known in DaRT. That is not a proof that none exists: see `dart.py logic PROP` for DaRT's "
              "implications, and the undecided %s with --unknown." % noun)
    if unknown and groups["unknown"]:
        print("\nNot known either way (the terms DaRT cannot decide):")
        for o in groups["unknown"][:cap]:
            open_terms = [term_text(b, t) for t in terms if value(o, t) is None]
            print("  %s\n      unknown: %s" % (label(o), "; ".join(open_terms)))
        if len(groups["unknown"]) > cap:
            print("  ... %d more (--all lists them)" % (len(groups["unknown"]) - cap))
    sided = [t for t in terms if t[1]]
    commutative = any(b.x["props"][p]["name"] == "commutative" and want for p, _, want in terms)
    if sided and not commutative:   # DaRT's mirror results
        mirror = [(p, {"left": "right", "right": "left"}.get(s), w) for p, s, w in terms]
        hits = [o for o in objs if o not in groups["match"]
                and classify([value(o, t) for t in mirror], mirror) == "match"]
        print("\nOther rings whose opposite ring has these properties (they are %s):" % (
            " and ".join(term_text(b, t) for t in mirror)))
        for o in hits[:cap]:
            print("  " + label(o))
        print("(%d rings%s)" % (len(hits), ", first %d shown" % cap if len(hits) > cap else ""))


def cmd_logic(b, args, every):
    if len(args) != 1:
        raise Fail('usage: dart.py logic PROP  (quote a name with spaces)')
    pid = b.prop(args[0])
    n = str(num(pid))
    hits = [k for k, v in sorted(b.x["logic"].items()) if n in v["props"]]
    active = [k for k in hits if b.x["logic"][k]["active"]]
    print("DaRT's logic entries that mention %s (%s): %d active" % (b.x["props"][pid]["name"], pid, len(active)))
    cap = len(active) if every else SHOWN_FIND
    for k in active[:cap]:
        lg = b.x["logic"][k]
        print("  %s  %s%s" % (k, one_line(lg["readable"]),
                              "  (also used with left and right exchanged)" if lg["mirror"] else ""))
        for c in lg["cites"]:
            print("      " + b.cite(c))
    if len(active) > cap:
        print("  ... %d more (--all lists them)" % (len(active) - cap))
    if len(hits) > len(active):
        print("(%d inactive entries are not shown; DaRT does not use them)" % (len(hits) - len(active)))
    print("The whole list: %s/rings/logics" % SITE)


def cmd_version(b, args, every):
    x = b.x
    recorded = sum(len(r["props"]) for r in x["rings"].values())
    print("DaRT data: %s/commit/%s (%s)" % (GITHUB, x["commit"], x["date"]) if re.fullmatch(r"[0-9a-f]{40}", x["commit"])
          else "DaRT data: %s" % x["commit"])
    print("Licence (LICENSE.md): %s" % x["license"])
    print("%d rings, %d ring properties, %d ring-property records, %d active logic entries" % (
        len(x["rings"]), len(x["props"]), recorded, sum(v["active"] for v in x["logic"].values())))
    print("Cache: %s" % CACHE)


COMMANDS = {"rings": cmd_rings, "ring": cmd_ring, "why": cmd_why, "properties": cmd_properties,
            "property": cmd_property, "find": cmd_find, "logic": cmd_logic, "version": cmd_version}
FLAGS = {"--all": {"rings", "properties", "property", "find", "logic"}, "--unknown": {"find"}}


def main(argv):
    if argv in ([], ["-h"], ["--help"], ["help"]):
        print(__doc__)
        return 0 if argv else 2
    cmd, rest = argv[0], argv[1:]
    if cmd not in COMMANDS:
        raise Fail("unknown command %r; one of: %s" % (cmd, ", ".join(COMMANDS)))
    data_dir = None
    if "--data" in rest:
        i = rest.index("--data")
        if i + 1 >= len(rest) or rest[i + 1].startswith("--"):
            raise Fail("--data takes the directory of a copy of dart_data")
        data_dir = rest[i + 1]
        del rest[i:i + 2]
    flags = [a for a in rest if a.startswith("--")]
    args = [a for a in rest if not a.startswith("--")]
    for fl in flags:
        if fl not in FLAGS:
            raise Fail("unknown option %s (options: %s)" % (fl, ", ".join(list(FLAGS) + ["--data DIR"])))
        if cmd not in FLAGS[fl]:
            raise Fail("%s does not apply to %s" % (fl, cmd))
    if len(set(flags)) != len(flags):
        raise Fail("an option is repeated")
    if cmd == "version" and args:
        raise Fail("version takes no arguments")
    b = Dart(load(data_dir))
    every = "--all" in flags
    if cmd == "find":
        cmd_find(b, args, every, unknown="--unknown" in flags)
    else:
        COMMANDS[cmd](b, args, every)
    if cmd != "version":
        commit = b.x["commit"]
        print("\n(DaRT data: %s, CC BY 4.0)" % ("dart_data commit %s of %s" % (commit[:7], b.x["date"])
                                               if re.fullmatch(r"[0-9a-f]{40}", commit) else commit))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("dart.py: %s" % e, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
