#!/usr/bin/env python3
"""Query KnotInfo (knots up to 13 crossings) and LinkInfo (links up to 11 crossings). Standard
library only. The tables come from the database_knotinfo release on PyPI: its wheel is
downloaded, checked against PyPI's SHA-256 and cached. It checks for a newer release after a
week, and tries again on a later call if the check fails.

    knotinfo.py show NAME [COLUMN ...] [--all]   one knot (3_1, 8_19, 11n_34) or link (L2a1{1}):
                                                 the main invariants, the columns named, or
                                                 --all for every column with a value
    knotinfo.py find FILTER ... [--links] [--columns C1,C2] [--all]
                                                 knots (or links) matching every FILTER, first 50
                                                 unless --all
    knotinfo.py stats COLUMN [FILTER ...] [--links]  how often each value occurs (top 40)
    knotinfo.py columns [WORD ...] [--links]     column keys and their KnotInfo labels
    knotinfo.py version                          the data release in use

A FILTER is COLUMN OP VALUE with OP one of = != < > <= >= ~ (contains), for example
crossing_number=10, alternating=N, signature<=-4, jones_polynomial~t^8. Quote filters with < or >
for the shell. Spaces are ignored when comparing; < > <= >= compare numbers and leave out rows
whose value is not a number (empty, "Not known", or a range such as [2,3]), and say how many.
"""
import csv
import difflib
import hashlib
import http.client
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

PYPI = "https://pypi.org/pypi/database-knotinfo/json"
WHEEL_NAME = re.compile(r"database_knotinfo-[A-Za-z0-9._+-]+\.whl")
SHA256 = re.compile(r"[0-9a-f]{64}")
AGENT = "open-math-skills/1.0 (knotinfo-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "open-math-skills" / "knotinfo"
KNOT_PAGE = "https://knotinfo.org/results.php?searchmode=singleknot&desktop=1&singleknot=%s"
LINK_PAGE = "https://knotinfo.org/linkinfo/results.php?searchmode=singleknot&desktop=1&singleknot=%s"
KNOT_DEFAULT = ["name", "crossing_number", "alternating", "dt_name", "braid_notation", "signature", "determinant",
                "three_genus", "smooth_four_genus", "unknotting_number", "bridge_index", "braid_index", "fibered",
                "symmetry_type", "volume", "alexander_polynomial", "jones_polynomial", "homfly_polynomial"]
LINK_DEFAULT = ["name", "rolfsen_name", "components", "crossing_number", "alternating", "braid_notation",
                "linking_matrix", "signature", "determinant", "multivariable_alexander", "jones_polynomial",
                "homflypt_polynomial", "volume"]
SHOWN = 50


class Fail(Exception):
    pass


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise Fail("HTTP %s from %s" % (e.code, url))
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise Fail("cannot reach %s: %s" % (url, e))
        time.sleep(2 * (i + 1))


def latest_release():
    try:
        meta = json.loads(get(PYPI))
        wheel = next(u for u in meta["urls"] if u["filename"].endswith(".whl"))
        version, name, url, sha = meta["info"]["version"], wheel["filename"], wheel["url"], wheel["digests"]["sha256"]
        parts = urllib.parse.urlsplit(url)
        if not (WHEEL_NAME.fullmatch(name) and SHA256.fullmatch(sha) and isinstance(version, str) and version
                and parts.scheme == "https" and parts.netloc == "files.pythonhosted.org"):
            raise ValueError("invalid wheel metadata")
        return version, name, url, sha
    except (ValueError, KeyError, StopIteration, TypeError, AttributeError) as e:
        raise Fail("unexpected answer from PyPI about database_knotinfo (%s)" % e)


def read_state(state_file):
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        name, sha = state["file"], state["sha256"]
        if not (WHEEL_NAME.fullmatch(name) and SHA256.fullmatch(sha)
                and isinstance(state["version"], str) and type(state["checked"]) in (int, float)):
            return None, {}
        current = CACHE / name
        if hashlib.sha256(current.read_bytes()).hexdigest() == sha:
            return current, state
    except (ValueError, KeyError, TypeError, OSError):
        pass
    return None, {}


def wheel_path():
    """The cached wheel, refreshed when PyPI has a newer release (checked weekly). Only a wheel
    matching PyPI's SHA-256 is ever cached."""
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise Fail("cannot create cache directory %s: %s" % (CACHE, e))
    state_file = CACHE / "state.json"
    current, state = read_state(state_file)
    if current and 0 <= time.time() - state["checked"] < 7 * 86400:
        return current, state["version"]
    try:
        version, name, url, sha = latest_release()
        target = CACHE / name
        if current != target or state["sha256"] != sha:
            data = get(url)
            if hashlib.sha256(data).hexdigest() != sha:
                raise Fail("the downloaded %s does not match PyPI's SHA-256" % name)
            tmp = CACHE / (name + ".%d.tmp" % os.getpid())
            try:
                tmp.write_bytes(data)
                # Check the table layout before promoting the verified archive.
                table(wheel=tmp)
                table(links=True, wheel=tmp)
                os.replace(tmp, target)
            finally:
                tmp.unlink(missing_ok=True)
        # Keep earlier wheels: another reader may already hold that path, or a refresh may
        # be interrupted before it can replace the state file.
        updated = {"file": name, "version": version, "sha256": sha, "checked": time.time()}
        tmp = state_file.with_suffix(".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(updated), encoding="utf-8")
        os.replace(tmp, state_file)
        return target, version
    except (Fail, OSError) as e:
        if current:
            print("knotinfo.py: %s; using the cached release %s" % (e, state["version"]), file=sys.stderr)
            return current, state["version"]
        raise Fail("%s, and no cached copy" % e)


def table(links=False, wheel=None):
    """(rows, labels): rows as dicts; labels maps each column to KnotInfo's name for it."""
    path = wheel or wheel_path()[0]
    member = "database_knotinfo/csv_data/%s_data_complete.csv" % ("linkinfo" if links else "knotinfo")
    try:
        with zipfile.ZipFile(path) as z, z.open(member) as f:
            rows = list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8"), delimiter="|"))
    except (zipfile.BadZipFile, KeyError, OSError, csv.Error, UnicodeError) as e:
        raise Fail("cannot read %s from %s (%s)" % (member, path, e))
    if len(rows) < 2 or "name" not in rows[0] or any(None in row or None in row.values() for row in rows):
        raise Fail("the %s table is empty or malformed" % ("LinkInfo" if links else "KnotInfo"))
    return rows[1:], rows[0]


def columns_of(labels):
    return [c for c in labels if c and not c.endswith("_anon")]


def column(labels, name):
    cols = columns_of(labels)
    if name in cols:
        return name
    near = difflib.get_close_matches(name, cols, n=4, cutoff=0.5) or [c for c in cols if name in c][:4]
    raise Fail("no column %r%s (knotinfo.py columns WORD lists them)" % (name, "; did you mean %s?" % ", ".join(near) if near else ""))


def knot_name(name):
    """KnotInfo's spelling of a knot name: K11n34 -> 11n_34, 8_19 stays."""
    m = re.fullmatch(r"K?(\d+)([an])_?(\d+)", name.strip())
    return "%s%s_%s" % m.groups() if m else name.strip()


def norm(v):
    return re.sub(r"\s+", "", v or "")


def number(v):
    try:
        x = Decimal(norm(v))
        return x if x.is_finite() else None
    except InvalidOperation:
        return None


FILTER = re.compile(r"^([A-Za-z0-9_]+)\s*(!=|<=|>=|=|<|>|~)(.*)$")


def parse_filters(args, labels):
    out = []
    for a in args:
        m = FILTER.match(a)
        if not m:
            raise Fail("not a filter: %r (want COLUMN=VALUE, COLUMN<VALUE, COLUMN~TEXT, ...)" % a)
        col, op, val = m.groups()
        col = column(labels, col)
        if op in ("<", ">", "<=", ">="):
            threshold = number(val)
            if threshold is None:
                raise Fail("%s%s needs a finite number, not %r" % (col, op, val))
            val = threshold
        out.append((col, op, val))
    return out


def matches(row, filters):
    """True, False, or None if missing numbers prevent a decision on this row."""
    unusable = False
    for col, op, val in filters:
        cell = row.get(col, "")
        if op in ("=", "!="):
            same = norm(cell).lower() == norm(val).lower()
            if same != (op == "="):
                return False
        elif op == "~":
            if norm(val).lower() not in norm(cell).lower():
                return False
        else:
            x = number(cell)
            if x is None:
                unusable = True
                continue
            if not {"<": x < val, ">": x > val, "<=": x <= val, ">=": x >= val}[op]:
                return False
    return None if unusable else True


def select(rows, filters):
    hits, unusable = [], 0
    for r in rows:
        m = matches(r, filters)
        if m:
            hits.append(r)
        elif m is None:
            unusable += 1
    return hits, unusable


def is_link(name):
    return name.strip().startswith("L")


def cmd_show(args, every):
    if not args:
        raise Fail("give a knot or link name")
    name, wanted = args[0], args[1:]
    links = is_link(name)
    rows, labels = table(links)
    key = name.strip() if links else knot_name(name)
    row = next((r for r in rows if r["name"] == key), None)
    if row is None:
        near = difflib.get_close_matches(key, [r["name"] for r in rows], n=5, cutoff=0.6)
        raise Fail("no %s named %r%s" % ("link" if links else "knot", key, "; close: %s" % ", ".join(near) if near else ""))
    cols = [column(labels, c) for c in wanted] if wanted else (
        [c for c in columns_of(labels) if row.get(c, "").strip()] if every else
        [c for c in (LINK_DEFAULT if links else KNOT_DEFAULT) if c in labels])
    print("%s %s" % ("LinkInfo" if links else "KnotInfo", key))
    for c in cols:
        v = row.get(c, "").strip()
        print("  %-28s %s" % (c, v if v else "(no value)"))
    print("page: %s" % ((LINK_PAGE if links else KNOT_PAGE) % urllib.parse.quote(key, safe="")))


def cmd_find(args, links, cols, every):
    rows, labels = table(links)
    filters = parse_filters(args, labels)
    if not filters:
        raise Fail("give at least one filter")
    hits, unusable = select(rows, filters)
    show = [column(labels, c) for c in cols.split(",")] if cols else []
    for r in hits if every else hits[:SHOWN]:
        print("%-12s %s" % (r["name"], "  ".join("%s=%s" % (c, norm(r.get(c, "")) or "-") for c in show)))
    total = "%d of %d %s" % (len(hits), len(rows), "oriented link rows" if links else "knot rows")
    print("(%s match%s%s)" % (total, "; first %d shown, --all lists them" % SHOWN if len(hits) > SHOWN and not every else "",
                              "; %d left out: no numeric value for a < > filter" % unusable if unusable else ""))


def cmd_stats(args, links):
    if not args:
        raise Fail("give a column")
    rows, labels = table(links)
    col = column(labels, args[0])
    hits, unusable = select(rows, parse_filters(args[1:], labels))
    counts = {}
    for r in hits:
        v = norm(r.get(col, "")) or "(no value)"
        counts[v] = counts.get(v, 0) + 1
    for v, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:40]:
        print("%7d  %s" % (n, v))
    print("(%d rows, %d distinct values%s%s)" % (len(hits), len(counts), ", first 40 shown" if len(counts) > 40 else "",
                                                "; %d left out by a numeric filter" % unusable if unusable else ""))


def cmd_columns(args, links):
    _, labels = table(links)
    words = [w.lower() for w in args]
    shown = [c for c in columns_of(labels) if all(w in (c + " " + labels[c]).lower() for w in words)]
    for c in shown:
        print("%-40s %s" % (c, re.sub(r"<[^>]+>", "", labels[c])))
    print("(%d columns; website descriptions: https://knotinfo.org/%sdescriptions/COLUMN.html)"
          % (len(shown), "linkinfo/" if links else ""))


def main(argv):
    flags = {f: f in argv for f in ("--links", "--all")}
    argv = [a for a in argv if a not in flags]
    cols = None
    if "--columns" in argv:
        i = argv.index("--columns")
        if i + 1 >= len(argv):
            raise Fail("--columns takes a comma-separated list")
        cols = argv[i + 1]
        del argv[i:i + 2]
    if not argv or argv[0] not in ("show", "find", "stats", "columns", "version"):
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "show":
        cmd_show(rest, flags["--all"])
    elif cmd == "find":
        cmd_find(rest, flags["--links"], cols, flags["--all"])
    elif cmd == "stats":
        cmd_stats(rest, flags["--links"])
    elif cmd == "columns":
        cmd_columns(rest, flags["--links"])
    else:
        path, version = wheel_path()
        print("database_knotinfo %s (%s), from KnotInfo and LinkInfo by C. Livingston and A. H. Moore" % (version, path.name))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("knotinfo.py: %s" % e, file=sys.stderr)
        sys.exit(1)
