#!/usr/bin/env python3
"""Search the OEIS and print compact results. Standard library only.

    oeis.py search QUERY [--start N]     up to 10 matches per page, with the total: A-number, name,
                                         first terms; says when there are too many to show
    oeis.py show ANUMBER [SECTION ...]   one entry; sections: name data offset formula program
                                         mathematica maple example comment reference link xref
                                         keyword author (default: name data offset formula xref)
                                         The offset is the index of the first term.
    oeis.py terms ANUMBER [--count N]    more terms from the b-file (index value), default 100

QUERY is what the OEIS search box takes: terms separated by commas (1,2,5,14,42), an id
(id:A000108), words (catalan triangulations) or prefixes such as keyword:nice or author:Sloane.
"""
import html
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://oeis.org"
AGENT = "open-math-skills/1.0 (oeis-query)"
SECTIONS = ["name", "data", "offset", "formula", "program", "mathematica", "maple", "example",
            "comment", "reference", "link", "xref", "keyword", "author"]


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


def anumber(s):
    m = re.fullmatch(r"[Aa]?0*(\d{1,7})", s.strip())
    if not m:
        raise Fail("not an A-number: %r" % s)
    return "A%06d" % int(m.group(1))


def entries(text):
    """The entries of an OEIS fmt=text page, as {field letter: [lines]} with the A-number."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"%(\w) (A\d{6})\s?(.*)", line)
        if m:
            out.setdefault(m.group(2), {}).setdefault(m.group(1), []).append(m.group(3))
    return out


def search(query, start=0):
    if not query.strip():
        raise Fail("give a query: terms, id:ANUMBER or words")
    url = "%s/search?fmt=text&q=%s&start=%d" % (BASE, urllib.parse.quote(query, safe=",:"), start)
    text = get(url)
    head = text.split("\n%I ", 1)[0]
    if re.search(r"^Too many results", head, re.M):
        print("Too many results for %r: the OEIS shows none. Narrow it: more terms, or add words "
              "(keyword:nonn, author:NAME)." % query)
        return
    shown = re.search(r"Showing (\d+)-(\d+) of (\d+)", text)
    if not shown:
        if re.search(r"^No results", head, re.M):
            print("No results for %r." % query)
            return
        raise Fail("unexpected answer from the OEIS for %r" % query)
    first, last, total = map(int, shown.groups())
    print("Results %d-%d of %d for %r:" % (first, last, total, query))
    for a, e in entries(text).items():
        terms = "".join(e.get("S", []) + e.get("T", []) + e.get("U", []))
        print("%s  %s" % (a, " ".join(e.get("N", [""]))))
        print("    terms: %s%s" % (terms[:120], "…" if len(terms) > 120 else ""))
        print("    offset %s (first number: index of the first term); keywords %s; %d formula lines; %s/%s" % (
            " ".join(e.get("O", ["?"])), " ".join(e.get("K", [""])), len(e.get("F", [])), BASE, a))
    if last < total:
        print("(more: --start %d)" % last)


def show(a, sections):
    a = anumber(a)
    sections = sections or ["name", "data", "offset", "formula", "xref"]
    for sec in sections:
        if sec not in SECTIONS:
            raise Fail("unknown section %r; one of: %s" % (sec, " ".join(SECTIONS)))
    try:
        hits = json.loads(get("%s/search?fmt=json&q=id:%s" % (BASE, a))) or []
    except ValueError:
        raise Fail("the OEIS did not answer with JSON for %s" % a)
    if not hits:
        raise Fail("%s not found" % a)
    s = hits[0]
    print("%s  %s/%s" % (a, BASE, a))
    for sec in sections:
        v = s.get(sec)
        if v in (None, "", []):
            continue
        if sec == "link":   # entries hold HTML anchors
            v = [html.unescape(re.sub(r'<a href="([^"]+)">(.*?)</a>',
                                      lambda m: "%s (%s)" % (m.group(2), urllib.parse.urljoin(BASE + "/", m.group(1))), x))
                 for x in v]
        print("\n[%s]" % sec)
        print("\n".join(v) if isinstance(v, list) else v)


def terms(a, count):
    a = anumber(a)
    if count < 1:
        raise Fail("--count must be at least 1")
    text = get("%s/%s/b%s.txt" % (BASE, a, a[1:]))
    n = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        print(line)
        n += 1
        if n >= count:
            break
    print("(%d terms from %s/%s/b%s.txt)" % (n, BASE, a, a[1:]), file=sys.stderr)


def main(argv):
    if len(argv) < 2 or argv[0] not in ("search", "show", "terms"):
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    opt = {}
    for flag in ("--start", "--count"):
        if flag in rest:
            i = rest.index(flag)
            try:
                opt[flag] = int(rest[i + 1])
            except (IndexError, ValueError):
                raise Fail("%s takes a number" % flag)
            del rest[i:i + 2]
    if cmd != "search" and not rest:
        raise Fail("%s takes an A-number" % cmd)
    if cmd == "search":
        search(" ".join(rest), opt.get("--start", 0))
    elif cmd == "show":
        show(rest[0], rest[1:])
    else:
        terms(rest[0], opt.get("--count", 100))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("oeis.py: %s" % e, file=sys.stderr)
        sys.exit(1)
