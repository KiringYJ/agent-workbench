#!/usr/bin/env python3
"""Query polyDB, the database of polytopes, matroids, manifolds and tropical objects behind
polymake and OSCAR, through its public REST API. Standard library only.

    polydb.py collections [WORD ...]     every collection with its first line of description
    polydb.py info COLLECTION            description, authors, references to cite, and size
    polydb.py fields COLLECTION          the properties of its objects, from one sample object
    polydb.py count COLLECTION [FILTER ...] [--query JSON]
    polydb.py find COLLECTION [FILTER ...] [--query JSON] [--fields F1,F2] [--limit N] [--skip N]
                                         matching objects in id order (10 unless --limit, at most 100)
    polydb.py distinct COLLECTION FIELD [FILTER ...] [--query JSON]   the values a field takes
    polydb.py get COLLECTION ID [--fields F1,F2] [--save FILE]        one object, as JSON

A FILTER is FIELD OP VALUE with OP one of = != < > <= >=, for example DIM=4, N_VERTICES>8,
SMOOTH=true; quote filters with < or > for the shell. Values are read as numbers, true/false,
or text. --query takes a MongoDB query as JSON instead, for anything filters cannot say
({"F_VECTOR.0": 6}, {"$or": [...]}); both may be given and are combined.
"""
import http.client
import json
import math
import os
import re
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://polydb.org/rest/current"
AGENT = "open-math-skills/1.0 (polydb-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "open-math-skills" / "polydb"
SECTIONS = ["Manifolds", "Matroids", "Polytopes", "Tropical", "Various"]
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
MAX_LIMIT = 100
PAGE = 10           # polyDB's REST API returns at most 10 objects per find request


class Fail(Exception):
    pass


TIMEOUT = 120


def get_json(path, params=None, tries=3):
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
            try:
                return json.loads(raw)
            except ValueError:
                raise Fail("polyDB did not answer with JSON for %s" % path)
        except urllib.error.HTTPError as e:
            if e.code == 504:
                raise Fail("polyDB timed out (HTTP 504): the query probably scans the whole collection. Narrow it "
                           "with a selective indexed filter, or check the field names with polydb.py fields")
            try:
                with e:
                    body = e.read(8192).decode("utf-8", "replace")
            except (http.client.HTTPException, OSError):
                body = ""
            try:
                payload = json.loads(body)
            except ValueError:
                payload = None
            detail = payload.get("detail") if isinstance(payload, dict) else None
            if not isinstance(detail, str) or not detail:
                detail = body
            detail = re.sub(r"<[^>]+>", " ", detail)
            detail = " ".join(detail.split())
            if e.code == 404:
                raise Fail("%s (see: polydb.py collections)" % (detail or "not found: %s" % path))
            if e.code in (400, 500) and params and "query" in params:
                raise Fail("polyDB could not run this query (HTTP %d%s): check the field names (polydb.py fields) "
                           "and the JSON" % (e.code, ": " + detail[:200] if detail else ""))
            if e.code not in (429, 502, 503) or i == tries - 1:
                raise Fail("HTTP %s from polyDB for %s%s" % (e.code, path, ": " + detail[:200] if detail else ""))
        except (TimeoutError, socket.timeout) as e:
            # a slow query is a full scan of a large collection; asking again will not help
            raise Fail("polyDB did not answer within %d s: the query probably scans the whole collection. "
                       "Narrow it (DIM or another basic field first), or check the field names with "
                       "polydb.py fields" % TIMEOUT)
        except urllib.error.URLError as e:
            if isinstance(e.reason, (TimeoutError, socket.timeout)):
                raise Fail("polyDB did not answer within %d s: narrow the query" % TIMEOUT)
            if i == tries - 1:
                raise Fail("cannot reach polyDB: %s" % e)
        except (http.client.HTTPException, OSError) as e:
            if i == tries - 1:
                raise Fail("cannot reach polyDB: %s" % e)
        time.sleep(2 * (i + 1))


def cached(name, build, is_valid, max_age=86400):
    path = CACHE / name
    previous = None
    try:
        age = time.time() - path.stat().st_mtime
        data = json.loads(path.read_text(encoding="utf-8"))
        if is_valid(data):
            previous = data
            if age < max_age:
                return previous
    except (ValueError, OSError):
        pass
    try:
        data = build()
    except Fail:
        if previous is not None:
            print("polydb.py: polyDB unreachable; using the cached %s" % name, file=sys.stderr)
            return previous
        raise
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(data))
        os.replace(tmp, path)
    except OSError as e:
        print("polydb.py: cannot cache %s: %s" % (name, e), file=sys.stderr)
    return data


def names(path, params=None):
    result = get_json(path, params)
    if result is None:
        return []
    if not isinstance(result, list) or not all(
        isinstance(name, str) and NAME.fullmatch(name) for name in result
    ):
        raise Fail("unexpected names from polyDB for %s" % path)
    return result


def collection_info(coll):
    info = get_json("/collection/%s" % coll)
    if not isinstance(info, dict) or not isinstance(info.get("description") or "", str):
        raise Fail("unexpected collection metadata from polyDB for %s" % coll)
    return info


def all_collections():
    def build():
        out = {}
        for top in SECTIONS:
            sections = [top] + names("/sections/%s" % top, {"recursive": "true"})
            for sec in sections:
                for c in names("/collections/%s" % sec):
                    info = collection_info(c)
                    out[c] = (info.get("description") or "").strip()
        if not out:
            raise Fail("polyDB listed no collections")
        return out
    def is_valid(data):
        return isinstance(data, dict) and bool(data) and all(
            NAME.fullmatch(name) and isinstance(description, str) for name, description in data.items()
        )

    return cached("collections.json", build, is_valid)


def collection(name):
    cols = all_collections()
    if name in cols:
        return name
    last = [c for c in cols if c.split(".")[-1].lower() == name.lower()]
    if len(last) == 1:
        return last[0]
    near = [c for c in cols if name.lower() in c.lower()]
    if len(near) == 1:
        return near[0]
    raise Fail("no collection %r%s (polydb.py collections)" % (name, "; perhaps: " + ", ".join(near[:6]) if near else ""))


def finite_float(text):
    result = float(text)
    if not math.isfinite(result):
        raise Fail("non-finite number %r; for text, use a quoted string in --query" % text)
    return result


def value(text):
    t = text.strip()
    if t.lower() in ("true", "false"):
        return t.lower() == "true"
    for cast in (int, finite_float):
        try:
            return cast(t)
        except ValueError:
            pass
    return t


FILTER = re.compile(r"^([A-Za-z_][A-Za-z0-9_.]*)\s*(!=|<=|>=|=|<|>)(.*)$")
OPS = {"!=": "$ne", "<": "$lt", ">": "$gt", "<=": "$lte", ">=": "$gte"}


def unique_json_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Fail("--query repeats a JSON object key; use $and for separate conditions on the same field")
    return obj


def build_query(filters, query_json):
    q = {}
    if query_json is not None:
        try:
            q = json.loads(query_json, parse_float=finite_float, parse_constant=finite_float,
                           object_pairs_hook=unique_json_keys)
        except ValueError as e:
            raise Fail("--query is not valid JSON: %s" % e)
        if not isinstance(q, dict):
            raise Fail("--query must be a JSON object")
    for f in filters:
        m = FILTER.match(f)
        if not m:
            raise Fail("not a filter: %r (want FIELD=VALUE, FIELD>VALUE, ...; or use --query JSON)" % f)
        field, op, val = m.groups()
        v = value(val)
        if op in ("<", ">", "<=", ">=") and type(v) not in (int, float):
            raise Fail("%s%s needs a number, not %r" % (field, op, val))
        if op == "=":
            if field in q:
                raise Fail("%s is given twice" % field)
            q[field] = v
        else:
            comparisons = q.setdefault(field, {})
            if not isinstance(comparisons, dict) or any(not k.startswith("$") for k in comparisons):
                raise Fail("%s is given both as a value and with a comparison" % field)
            if OPS[op] in comparisons:
                raise Fail("%s has repeated %s comparisons; use one bound or combine JSON conditions with $and"
                           % (field, op))
            comparisons[OPS[op]] = v
    return q


def options(rest, names):
    out = {}
    for n in names:
        if n in rest:
            i = rest.index(n)
            if rest.count(n) > 1:
                raise Fail("%s is given twice" % n)
            if i + 1 >= len(rest) or rest[i + 1].startswith("--"):
                raise Fail("%s takes a value" % n)
            out[n] = rest[i + 1]
            del rest[i:i + 2]
    unknown = next((a for a in rest if a.startswith("--")), None)
    if unknown:
        raise Fail("unknown option %s" % unknown)
    return out


def projection_fields(option):
    if option is None:
        return []
    fields = [f.strip() for f in option.split(",")]
    if any(not f or "." in f or f.startswith("$") for f in fields):
        raise Fail("--fields takes a comma-separated list of top-level fields; select the parent of a dotted path")
    return list(dict.fromkeys(fields))


def sample_fields(coll):
    """Top-level fields of one object of the collection (cached for a day)."""
    def build():
        obj = get_json("/find_one/%s" % coll)
        if not isinstance(obj, dict) or not obj:
            raise Fail("no sample object in %s" % coll)
        return sorted(obj)

    def is_valid(data):
        return isinstance(data, list) and bool(data) and all(isinstance(field, str) for field in data)

    return cached("fields-%s.json" % coll, build, is_valid)


def check_fields(coll, q):
    if not q:
        return
    known = set(sample_fields(coll))
    for k in q:
        if not k.startswith("$") and k.split(".")[0] not in known:
            print("polydb.py: warning: %s is not a field of a sample object of %s; it may match nothing and make "
                  "the query slow (polydb.py fields %s)" % (k, coll, coll.split(".")[-1]), file=sys.stderr)


def count(coll, q):
    n = get_json("/count/%s" % coll, {"query": json.dumps(q)} if q else None)
    if type(n) is not int or n < 0:
        raise Fail("unexpected count from polyDB: %r" % n)
    return n


def short(v, width=80):
    s = json.dumps(v, ensure_ascii=False, separators=(",", ":")) if not isinstance(v, str) else v
    return s if len(s) <= width else s[:width - 1] + "…"


def cmd_collections(args):
    words = [w.lower() for w in args]
    cols = all_collections()
    shown = [c for c in sorted(cols) if all(w in (c + " " + cols[c]).lower() for w in words)]
    for c in shown:
        first = re.split(r"(?<=[.!?])\s", cols[c].replace("\n", " "), maxsplit=1)[0]
        print("%-52s %s" % (c, short(first, 110)))
    print("(%d collections)" % len(shown))


def cmd_info(args):
    if len(args) != 1:
        raise Fail("usage: polydb.py info COLLECTION")
    c = collection(args[0])
    d = collection_info(c)
    print("%s  (%d objects)  https://polydb.org/#collection=%s" % (c, count(c, {}), c))
    print("\n" + re.sub(r"\[\[([^|\]]+)\|([^\]]+)\]\]", r"\2 (\1)", (d.get("description") or "").strip()))
    for key in ("author", "contributor", "maintainer"):
        people = d.get(key) or []
        if people:
            print("\n%s: %s" % (key, "; ".join("%s%s" % (p.get("name", "?"), " (%s)" % p["affiliation"] if p.get("affiliation") else "")
                                              for p in people)))
    refs = d.get("references") or []
    if refs:
        print("\nCite:")
        for r in refs:
            links = " ".join(l.get("link", "") for l in r.get("links") or [])
            print("  - %s, %s. %s %s" % (r.get("authors", "?"), r.get("title", "?"), r.get("bib", ""), links))
    print("\nand polyDB: A. Paffenholz, polyDB: A Database for Polytopes and Related Objects, "
          "doi:10.1007/978-3-319-70566-8_23")


def cmd_fields(args):
    if len(args) != 1:
        raise Fail("usage: polydb.py fields COLLECTION")
    c = collection(args[0])
    obj = get_json("/find_one/%s" % c)
    if not isinstance(obj, dict) or not obj:
        raise Fail("no object to read fields from in %s" % c)
    for k in sorted(obj):
        if not k.startswith("_"):
            v = obj[k]
            print("%-28s %-8s e.g. %s" % (k, type(v).__name__, short(v, 70)))
    print("(fields of one sample object, %s; others may lack some)" % obj.get("_id"))


def cmd_count(args):
    opt = options(args, ["--query"])
    if not args:
        raise Fail("give a collection")
    q = build_query(args[1:], opt.get("--query"))
    c = collection(args[0])
    check_fields(c, q)
    print("%d objects in %s match %s" % (count(c, q), c, json.dumps(q) if q else "(no filter)"))


def cmd_find(args):
    opt = options(args, ["--query", "--fields", "--limit", "--skip"])
    if not args:
        raise Fail("give a collection")
    q = build_query(args[1:], opt.get("--query"))
    try:
        limit, skip = int(opt.get("--limit", 10)), int(opt.get("--skip", 0))
    except ValueError:
        raise Fail("--limit and --skip take numbers")
    if not 1 <= limit <= MAX_LIMIT or skip < 0:
        raise Fail("--limit is 1 to %d and --skip at least 0; use count and narrower filters for more" % MAX_LIMIT)
    fields = projection_fields(opt.get("--fields")) or sorted({k.split(".")[0] for k in q if not k.startswith("$")})
    c = collection(args[0])
    check_fields(c, q)
    rows = []
    while len(rows) < limit:    # pages of PAGE, in _id order so that consecutive pages fit together
        n = min(PAGE, limit - len(rows))
        params = {"limit": n, "skip": skip + len(rows), "sort": json.dumps({"_id": 1}),
                  "projection": json.dumps({f: 1 for f in fields + ["_id"]})}
        if q:
            params["query"] = json.dumps(q)
        page = get_json("/find/%s" % c, params)
        if not isinstance(page, list) or len(page) > n or any(not isinstance(r, dict) or "_id" not in r for r in page):
            raise Fail("unexpected answer from polyDB: %s" % short(page))
        rows += page
        if len(page) < n:
            break
    total = count(c, q)
    if not rows:
        print("(no objects at --skip %d; %d total matches in %s)" % (skip, total, c))
        return
    for r in rows:
        print("%-24s %s" % (r.get("_id"), "  ".join("%s=%s" % (f, short(r.get(f, "-"), 60)) for f in fields)))
    print("(%d-%d of %d matching objects in %s%s)" % (skip + 1, skip + len(rows), total, c,
                                                     "; more with --skip %d" % (skip + len(rows)) if skip + len(rows) < total else ""))


def cmd_distinct(args):
    opt = options(args, ["--query"])
    if len(args) < 2:
        raise Fail("usage: polydb.py distinct COLLECTION FIELD [FILTER ...]")
    q = build_query(args[2:], opt.get("--query"))
    c = collection(args[0])
    check_fields(c, q)
    vals = get_json("/distinct/%s/%s" % (c, urllib.parse.quote(args[1], safe="")), {"query": json.dumps(q)} if q else None)
    if not isinstance(vals, list):
        raise Fail("unexpected answer from polyDB: %s" % short(vals))
    for v in vals[:200]:
        print(short(v, 100))
    print("(%d distinct values of %s%s)" % (len(vals), args[1], ", first 200 shown" if len(vals) > 200 else ""))


def cmd_get(args):
    opt = options(args, ["--fields", "--save"])
    if len(args) != 2:
        raise Fail("usage: polydb.py get COLLECTION ID")
    fields = projection_fields(opt.get("--fields"))
    c = collection(args[0])
    obj = get_json("/id/%s/%s" % (c, urllib.parse.quote(args[1], safe="")))
    if not isinstance(obj, dict) or not obj:
        raise Fail("no object %r in %s" % (args[1], c))
    if fields:
        obj = {k: obj[k] for k in ["_id"] + fields if k in obj}
    text = json.dumps(obj, indent=1, ensure_ascii=False)
    if "--save" in opt:
        path = Path(opt["--save"])
        try:
            with tempfile.TemporaryDirectory(prefix=".polydb-", dir=path.parent) as directory:
                draft = Path(directory) / "record.json"
                draft.write_text(text, encoding="utf-8")
                os.link(draft, path)  # Install the complete file only if the destination is unused.
        except OSError as e:
            raise Fail("cannot save %s: %s" % (path, e))
        print("saved %s (%d bytes) to %s" % (args[1], len(text.encode("utf-8")), path))
    else:
        print(text if len(text) <= 20000 else text[:20000] + "\n… (%d characters in all; --save FILE keeps everything)" % len(text))


def main(argv):
    cmds = {"collections": cmd_collections, "info": cmd_info, "fields": cmd_fields, "count": cmd_count,
            "find": cmd_find, "distinct": cmd_distinct, "get": cmd_get}
    if not argv or argv[0] not in cmds:
        print(__doc__)
        return 2
    cmds[argv[0]](argv[1:])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("polydb.py: %s" % e, file=sys.stderr)
        sys.exit(1)
