#!/usr/bin/env python3
"""Look up Erdős problems: the community database (teorth/erdosproblems) for status, prize, tags,
Lean formalization and OEIS links, and erdosproblems.com for the statement. Standard library only;
the database file is downloaded and cached for a day.

    erdos.py show N [N ...]          status and what it means, prize, tags, OEIS, Lean; statement
                                     and remarks from erdosproblems.com/N
    erdos.py find [FILTER ...] [--all]  problems matching every filter, one line each (first 60
                                     unless --all):
                                       tag:WORDS        a tag containing WORDS (tag:sidon, tag:"graph theory")
                                       status:open      open in general: open, falsifiable, verifiable,
                                                        decidable, not provable or not disprovable
                                       status:STATE     proved, disproved, solved, independent, or a full
                                                        status such as "open (Lean)"
                                       prize            a prize is offered
                                       prize:N          a dollar prize of at least $N (prizes in
                                                        other currencies are left out)
                                       lean             the statement is formalized in formal-conjectures
                                       oeis             linked to an OEIS sequence
                                       text:WORDS       WORDS in the tags or the short comments (not
                                                        the statements)
    erdos.py oeis ANUMBER            problems linked to that OEIS sequence
    erdos.py stats                   counts by status

Status: "(Lean)" after a status means a solution has been formalized in Lean; "open (Lean)" means
a machine-checked solution not yet accepted by human readers. The status is the community
database's: since October 2026 erdosproblems.com no longer shows statuses. Each status carries
the date it was last updated.
"""
import base64
import hashlib
import html
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DATA = "https://raw.githubusercontent.com/teorth/erdosproblems/main/data/problems.yaml"
CONTENTS = "https://api.github.com/repos/teorth/erdosproblems/contents/data/problems.yaml?ref=main"
SITE = "https://www.erdosproblems.com"
REPO = "https://github.com/teorth/erdosproblems"
LEAN = "https://github.com/google-deepmind/formal-conjectures/blob/main/FormalConjectures/ErdosProblems/%s.lean"
AGENT = "open-math-skills/1.0 (erdos-problems-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "open-math-skills" / "erdos-problems"


class Fail(Exception):
    pass


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise Fail("not found: %s" % url)
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise Fail("HTTP %s from %s" % (e.code, url))
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise Fail("cannot reach %s: %s" % (url, e))
        time.sleep(2 * (i + 1))


MIN_PROBLEMS = 1000   # an unverified copy with fewer problems is taken to be cut off


def verified_download():
    """problems.yaml with its size and git blob id checked against GitHub's record of the file, so a
    cut-off transfer is never taken for the database. Fails when the check cannot be made (the API
    allows 60 requests an hour from one address)."""
    try:
        meta = json.loads(get(CONTENTS))
        raw = base64.b64decode("".join(meta["content"].split()), validate=True)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise Fail("no usable answer from GitHub's API for problems.yaml (%s)" % e)
    blob = b"blob %d\0" % len(raw) + raw
    if len(raw) != meta["size"] or hashlib.sha1(blob).hexdigest() != meta["sha"]:
        raise Fail("problems.yaml does not match GitHub's size and blob id")
    return raw.decode("utf-8")


def well_formed(items):
    if (not isinstance(items, list) or not items
            or any(not isinstance(p, dict) or "number" not in p or not p.get("status") for p in items)):
        raise Fail("unexpected shape of problems.yaml")
    return items


def scalar(v):
    v = v.strip()
    if v.startswith(("[", '"')):
        try:
            return json.loads(v)
        except ValueError:
            pass
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    return v


def parse(text):
    """The subset of YAML problems.yaml uses: a list of mappings, nested mappings, inline lists,
    quoted scalars and folded (>-) or literal (|) blocks."""
    try:
        import yaml   # use a real parser when one is installed
    except ImportError:
        pass
    else:
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as e:
            raise Fail("problems.yaml does not parse: %s" % str(e).splitlines()[0])
    items, stack = [], []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if line.startswith("- "):
            items.append({})
            stack = [(indent + 2, items[-1])]
            line, indent = line[2:], indent + 2
        if ":" not in line or not stack:
            raise Fail("unexpected line %d in problems.yaml: %r" % (i, raw))
        while stack and indent < stack[-1][0]:
            stack.pop()
        key, _, value = line.partition(":")
        target = stack[-1][1]
        value = value.strip()
        if value in (">-", ">", "|", "|-"):
            block = []
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip(" ")) > indent):
                block.append(lines[i].strip())
                i += 1
            target[key] = (" " if value.startswith(">") else "\n").join(block).strip()
        elif value == "":
            target[key] = {}
            stack.append((indent + 2, target[key]))
        elif value.startswith("[") and not value.endswith("]"):   # a flow list over several lines
            while i < len(lines) and not value.endswith("]"):
                value += " " + lines[i].strip()
                i += 1
            if not value.endswith("]"):
                raise Fail("problems.yaml ends inside a list (line %d)" % i)
            target[key] = scalar(value)
        elif value.startswith('"') and not re.search(r'(?<!\\)(\\\\)*"$', value[1:]):
            while i < len(lines) and not re.search(r'(?<!\\)(\\\\)*"$', value[1:]):   # a quoted string over several lines
                value += " " + lines[i].strip()
                i += 1
            if not re.search(r'(?<!\\)(\\\\)*"$', value[1:]):
                raise Fail("problems.yaml ends inside a quoted string (line %d)" % i)
            target[key] = scalar(value)
        else:
            target[key] = scalar(value)
    return items


def problems():
    """The database, refreshed daily. Only a copy verified against GitHub is cached. When it cannot
    be verified, an older cached copy is used; with none, an unverified copy serves this run only,
    with a warning, and is not cached."""
    cache = CACHE / "problems.yaml"
    if cache.exists() and time.time() - cache.stat().st_mtime <= 86400:
        return {str(p["number"]): p for p in parse(cache.read_text())}
    try:
        text = verified_download()
        well_formed(parse(text))
    except Fail as e:
        if cache.exists():
            print("erdos.py: %s; using the cached database from %s" % (
                e, time.strftime("%Y-%m-%d", time.localtime(cache.stat().st_mtime))), file=sys.stderr)
            return {str(p["number"]): p for p in parse(cache.read_text())}
        text = get(DATA)
        items = well_formed(parse(text))
        if len(items) < MIN_PROBLEMS or not text.endswith("\n"):
            raise Fail("%s, and the unverified copy looks cut off (%d problems)" % (e, len(items)))
        print("erdos.py: %s; using an unverified copy for this run only (not cached): if counts matter, "
              "run again later" % e, file=sys.stderr)
        return {str(p["number"]): p for p in items}
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".%d.tmp" % os.getpid())
    tmp.write_text(text)
    os.replace(tmp, cache)   # never leave a half-written file for another agent to read
    return {str(p["number"]): p for p in parse(text)}


OPEN = {"open", "falsifiable", "verifiable", "decidable", "not provable", "not disprovable"}


def state(p, key="status"):
    s = p.get(key) or {}
    return s.get("state", "?"), s.get("last_update", "")


def oeis_ids(p):
    return [a for a in p.get("oeis") or [] if re.fullmatch(r"A\d{6}", a)]


def line(p):
    st, date = state(p)
    return "#%-5s %-18s prize %-7s %s%s" % (
        p["number"], st, p.get("prize", "?"), ", ".join(p.get("tags") or []),
        ("  OEIS " + " ".join(oeis_ids(p))) if oeis_ids(p) else "")


def statement(n):
    page = get("%s/%s" % (SITE, n))

    def block(start, end):
        a = page.find(start)
        if a < 0:
            return ""
        a = page.find(">", a) + 1
        b = page.find(end, a)
        text = re.sub(r"<br\s*/?>", "\n", page[a:b if b > 0 else None])
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
        return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n\n", text)).strip()

    return block('<div id="content">', "</div>"), block('<div class="problem-additional-text">', '<div id="bib-container')


def cmd_show(db, args):
    for n in args:
        n = n.lstrip("#")
        if n not in db:
            raise Fail("no Erdős problem %s in the database" % n)
        p = db[n]
        st, date = state(p)
        informal, idate = state(p, "informal_status")
        formal, fdate = state(p, "formal_status")
        f, sdate = state(p, "formalized")
        print("Erdős problem #%s  %s/%s" % (n, SITE, n))
        print("status: %s (the later of the next two dates: %s)" % (st, date or "?"))
        print("  as understood by human readers: %s%s (updated %s)" % (
            informal, " (an open problem)" if informal in OPEN and informal != "open" else "", idate or "?"))
        print("  solution formalized in Lean: %s (updated %s)" % (
            "yes" if formal == "Lean" else "none recorded", fdate or "?"))
        print("statement formalized in formal-conjectures: %s (updated %s)" % (
            "yes, %s" % (LEAN % n) if f == "yes" else "no", sdate or "?"))
        print("prize: %s; tags: %s" % (p.get("prize", "?"), ", ".join(p.get("tags") or [])))
        oe = p.get("oeis") or []
        print("OEIS: %s" % (", ".join("https://oeis.org/" + a if re.fullmatch(r"A\d{6}", a) else a for a in oe) or "none"))
        for key in ("informal_status", "formal_status", "status"):
            for extra in ("note", "url", "criterion"):
                if (p.get(key) or {}).get(extra):
                    print("%s %s: %s" % (key, extra, p[key][extra]))
        if p.get("comments"):
            print("comments: %s" % p["comments"])
        try:
            text, more = statement(n)
            print("\nStatement (erdosproblems.com, LaTeX as written there):\n%s" % (text or "(not found on the page)"))
            if more:
                print("\nRemarks on the page:\n%s" % (more[:2500] + (" …" if len(more) > 2500 else "")))
        except Fail as e:
            print("\nStatement: could not be fetched (%s); read %s/%s" % (e, SITE, n))
        print()


def cmd_find(db, args):
    every = "--all" in args
    args = [a for a in args if a != "--all"]
    hits = list(db.values())
    for a in args:
        key, sep, val = a.partition(":")
        val = val.lower().strip()
        if (sep or key in ("tag", "status", "text")) and not val:
            raise Fail("%s: needs a value after the colon (%s)" % (key, {"prize": "prize:500", "status": "status:open"}.get(key, key + ":WORDS")))
        if key == "tag":
            hits = [p for p in hits if any(val in t.lower() for t in p.get("tags") or [])]
        elif key == "status":
            known = OPEN | {"proved", "disproved", "solved", "independent"} | {state(p)[0].lower() for p in db.values()}
            if val not in known:
                raise Fail("unknown status %r; one of: open, %s" % (val, ", ".join(sorted(known - {"open"}))))
            if val == "open":
                hits = [p for p in hits if state(p, "informal_status")[0] in OPEN]
            else:
                hits = [p for p in hits if state(p, "informal_status")[0].lower() == val or state(p)[0].lower() == val]
        elif key == "prize" and not val:
            hits = [p for p in hits if str(p.get("prize", "no")).lower() not in ("no", "")]
        elif key == "prize":
            if not re.fullmatch(r"\$?\d+", val):
                raise Fail("prize:N takes a dollar amount, as in prize:500")
            least = int(val.lstrip("$"))
            hits = [p for p in hits if re.fullmatch(r"\$\d+", str(p.get("prize", ""))) and int(p["prize"][1:]) >= least]
        elif key == "lean" and not val:
            hits = [p for p in hits if (p.get("formalized") or {}).get("state") == "yes"]
        elif key == "oeis" and not val:
            hits = [p for p in hits if oeis_ids(p)]
        elif key == "text":
            hits = [p for p in hits if val in (" ".join(p.get("tags") or []) + " " + str(p.get("comments", ""))).lower()]
        else:
            raise Fail("unknown filter %r; see erdos.py with no arguments" % a)
    cap = len(hits) if every else 60
    for p in sorted(hits, key=lambda p: int(re.sub(r"\D", "", str(p["number"])) or 0))[:cap]:
        print(line(p))
    print("(%d problems%s)" % (len(hits), "; first 60 shown, --all lists them" if len(hits) > cap else ""))


def cmd_oeis(db, args):
    a = args[0].upper() if args else ""
    m = re.fullmatch(r"A?0*(\d{1,7})", a)
    if not m:
        raise Fail("give an A-number")
    a = "A%06d" % int(m.group(1))
    hits = [p for p in db.values() if a in (p.get("oeis") or [])]
    for p in hits:
        print(line(p))
    print("(%d problems linked to %s)" % (len(hits), a))


def cmd_stats(db, args):
    counts = {}
    for p in db.values():
        counts[state(p)[0]] = counts.get(state(p)[0], 0) + 1
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print("%5d  %s" % (v, k))
    print("%5d  problems in %s" % (len(db), REPO))
    n = sum(1 for p in db.values() if state(p, "informal_status")[0] in OPEN)
    print("%5d  open in general (what find status:open returns: open, falsifiable, verifiable, decidable,"
          " not provable, not disprovable, with or without (Lean))" % n)


def main(argv):
    cmds = {"show": cmd_show, "find": cmd_find, "oeis": cmd_oeis, "stats": cmd_stats}
    if not argv or argv[0] not in cmds or (argv[0] in ("show", "oeis") and len(argv) < 2):
        print(__doc__)
        return 2
    cmds[argv[0]](problems(), argv[1:])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("erdos.py: %s" % e, file=sys.stderr)
        sys.exit(1)
