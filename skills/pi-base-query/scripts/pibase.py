#!/usr/bin/env python3
"""Query π-Base, the database of topological spaces, their properties and the theorems relating
them. Standard library only. The data is one public JSON bundle, downloaded and cached for a day.

    pibase.py property TEXT            properties whose name or alias contains TEXT
    pibase.py space TEXT               a space (S000001 or a name): description and every known
                                       property, whether asserted or deduced from the theorems
    pibase.py find PROP [PROP ...] [--all]  spaces having every PROP (first 40 unless --all); write
                                       "not PROP" for a property a space must lack
    pibase.py why SPACE PROP           how π-Base knows SPACE has or lacks PROP: the chain of
                                       theorems back to asserted facts
    pibase.py implies A [B ...] then C whether π-Base's theorems prove or refute "A and B imply C"
                                       (each may be "not P"; a quoted "=>" also works), with the
                                       argument; if they do neither, the spaces that have A and B
                                       but not C
    pibase.py theorems PROP            the theorems that mention PROP

A PROP is an id (P000016) or a name or alias (compact, Hausdorff, "T_2"). Deduction is what the
π-Base site does: the asserted facts of a space, then every theorem and its contrapositive, until
nothing changes. A property neither asserted nor deduced is unknown, not false.
"""
import http.client
import json
import os
import re
import sys
import textwrap
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

BUNDLE = "https://pub-65041ca69d744da88ade13abd31ad834.r2.dev/refs/heads/main.json"
SITE = "https://topology.pi-base.org"
AGENT = "open-math-skills/1.0 (pi-base-query)"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "open-math-skills" / "pi-base"


class Fail(Exception):
    pass


def download():
    for i in range(3):
        try:
            req = urllib.request.Request(BUNDLE, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            if i == 2:
                raise Fail("cannot download the π-Base bundle from %s: %s" % (BUNDLE, e))
            time.sleep(2 * (i + 1))


def load(path=None):
    if path:
        return json.loads(Path(path).read_text())
    cache = CACHE / "main.json"
    if not cache.exists() or time.time() - cache.stat().st_mtime > 86400:
        try:
            data = download()
            bundle = json.loads(data)
            if not isinstance(bundle, dict) or any(not isinstance(bundle.get(k), list) or not bundle[k]
                                                   for k in ("properties", "spaces", "theorems", "traits")):
                raise Fail("unexpected shape of the π-Base bundle")
            Base(bundle)   # refuse to cache a bundle the script cannot read
        except (Fail, ValueError, TypeError, KeyError) as e:
            if not cache.exists():
                raise Fail("no π-Base data: %s" % e)
            print("pibase.py: download failed (%s); using the cached bundle from %s" % (
                e, time.strftime("%Y-%m-%d", time.localtime(cache.stat().st_mtime))), file=sys.stderr)
        else:
            CACHE.mkdir(parents=True, exist_ok=True)
            tmp = cache.with_suffix(".%d.tmp" % os.getpid())
            tmp.write_bytes(data)
            os.replace(tmp, cache)   # never leave a half-written file for another agent to read
    return json.loads(cache.read_text())


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"[\s$\\{}_\-–'’.]", "", s).lower()


class Base:
    def __init__(self, bundle):
        self.version = bundle.get("version", {})
        self.props = {p["uid"]: p for p in bundle["properties"]}
        self.spaces = {s["uid"]: s for s in bundle["spaces"]}
        self.theorems = []
        for t in bundle["theorems"]:
            when = t["when"]["subs"] if t["when"]["kind"] == "and" else [t["when"]]
            if t["then"]["kind"] != "atom" or any(w["kind"] != "atom" for w in when):
                continue   # every theorem in the bundle is of this form; skip any that is not
            self.theorems.append((t["uid"], [(w["property"], w["value"]) for w in when],
                                  (t["then"]["property"], t["then"]["value"])))
        self.asserted = {}
        for tr in bundle["traits"]:
            self.asserted.setdefault(tr["space"], {})[tr["property"]] = tr["value"]
        self._known = {}
        self.conflicts = set()

    def find(self, table, text, kind):
        text = text.strip()
        if text in table:
            return text
        key = norm(text)
        names = lambda x: [x["name"]] + x.get("aliases", [])
        exact = [u for u, x in table.items() if key in {norm(n) for n in names(x)}]
        if len(exact) == 1:
            return exact[0]
        part = exact or [u for u, x in table.items() if any(key in norm(n) for n in names(x))]
        if len(part) == 1:
            return part[0]
        if not part:
            raise Fail("no %s matches %r (try: pibase.py %s WORD)" % (kind, text, "property" if kind == "property" else "space"))
        raise Fail("%r matches %d %s entries: %s" % (text, len(part), kind, "; ".join(
            "%s %s" % (u, table[u]["name"]) for u in part[:12])))

    def prop(self, text):
        return self.find(self.props, text, "property")

    def space(self, text):
        return self.find(self.spaces, text, "space")

    def deduce(self, start):
        """Unit propagation from start = {property: (value, source)} through every theorem and its
        contrapositive. Returns (known, conflict); conflict is (theorem, property) when the facts
        contradict a theorem, else None."""
        k = dict(start)
        changed = True
        while changed:
            changed = False
            for uid, when, (tp, tv) in self.theorems:
                held = [k.get(p, (None,))[0] == v for p, v in when]
                if all(held):
                    if tp not in k:
                        k[tp] = (tv, uid)
                        changed = True
                    elif k[tp][0] != tv:
                        return k, (uid, tp)
                elif tp in k and k[tp][0] != tv:
                    # contrapositive: the conclusion fails, so one premise must fail
                    open_ = [(p, v) for (p, v), h in zip(when, held) if not h and p not in k]
                    false = [p for (p, v), h in zip(when, held) if not h and p in k]
                    if len(open_) == 1 and not false:
                        p, v = open_[0]
                        k[p] = (not v, uid)
                        changed = True
        return k, None

    def known(self, s):
        """{property: (value, source)} for a space; source is "asserted" or a theorem id."""
        if s not in self._known:
            k, conflict = self.deduce({p: (v, "asserted") for p, v in self.asserted.get(s, {}).items()})
            if conflict:
                print("warning: π-Base data for %s contradicts %s" % (s, conflict[0]), file=sys.stderr)
            self._known[s] = k
        return self._known[s]

    def explain_conflict(self, k, conflict):
        """Print the whole contradiction: every fact the clashing theorem uses, then the theorem."""
        uid, q = conflict
        when, then = next((w, t) for u, w, t in self.theorems if u == uid)
        seen = set()
        for p, _ in when + [then]:
            if p in k:
                self.explain(k, p, 1, seen)
        print("  but %s: %s" % (uid, self.statement(uid)))

    def statement(self, uid):
        lit = lambda q, v: ("" if v else "not ") + self.props[q]["name"]
        for t, when, (tp, tv) in self.theorems:
            if t == uid:
                return " and ".join(lit(q, v) for q, v in when) + " ⇒ " + lit(tp, tv)
        return "?"

    def explain(self, k, q, depth=1, seen=None, space=None):
        """Print why k holds q: the theorems back to asserted or assumed facts."""
        seen = set() if seen is None else seen
        v, src = k[q]
        line = "  " * depth + "%s %s %s" % (("has" if v else "lacks"), q, self.props[q]["name"])
        if src in ("asserted", "assumed"):
            where = "  (asserted: %s/spaces/%s/properties/%s)" % (SITE, space, q) if space else "  (%s)" % src
            print(line + where)
            return
        print(line + "  by %s: %s" % (src, self.statement(src)))
        if (q, src) in seen:
            return
        seen.add((q, src))
        when, then = next((w, t) for u, w, t in self.theorems if u == src)
        for wp, _ in when + [then]:
            if wp != q and wp in k:
                self.explain(k, wp, depth + 1, seen, space)


def cmd_property(b, args):
    query = " ".join(args).strip()
    key = norm(query)
    hits = [query] if query in b.props else [
        p for p, x in b.props.items() if any(key in norm(n) for n in [x["name"]] + x.get("aliases", []))]
    for p in hits[:40]:
        al = b.props[p].get("aliases", [])
        print("%s  %s%s  %s/properties/%s" % (p, b.props[p]["name"], " (%s)" % ", ".join(al) if al else "", SITE, p))
    print("(%d properties)" % len(hits))


def cmd_space(b, args):
    s = b.space(" ".join(args))
    x = b.spaces[s]
    print("%s  %s  %s/spaces/%s" % (s, x["name"], SITE, s))
    if x.get("aliases"):
        print("aliases: " + ", ".join(x["aliases"]))
    desc = x.get("description", "").strip()
    print("\n" + (desc[:1200] + (" …" if len(desc) > 1200 else "")))
    k = b.known(s)
    for value, label in ((True, "Has"), (False, "Lacks")):
        rows = sorted(p for p, (v, _) in k.items() if v == value)
        print("\n%s (%d; * = asserted, the rest deduced):" % (label, len(rows)))
        print(textwrap.fill("; ".join("%s %s%s" % (p, b.props[p]["name"], "*" if k[p][1] == "asserted" else "")
                                      for p in rows), 100, initial_indent="  ", subsequent_indent="  ") or "  none")
    unknown = sorted(set(b.props) - set(k))
    print("\nUnknown (%d): %s" % (len(unknown), "; ".join(b.props[p]["name"] for p in unknown[:30]) +
                                  (" …" if len(unknown) > 30 else "") if unknown else "none"))
    print("Ask `pibase.py why %s PROP` for the reason behind any of these." % s)


def cmd_find(b, args, quiet=False):
    every = "--all" in args
    props = [a for a in args if a != "--all"]
    if not props:
        raise Fail("find takes at least one property")
    want = literals(b, props)
    yes, maybe = [], 0
    for s in b.spaces:
        k = b.known(s)
        vals = [k.get(p, (None,))[0] for p, v in want]
        if all(kv == v for kv, (p, v) in zip(vals, want)):
            yes.append(s)
        elif not any(kv is not None and kv != v for kv, (p, v) in zip(vals, want)):
            maybe += 1
    print("Spaces with " + ", ".join(("" if v else "not ") + b.props[p]["name"] for p, v in want) + ":")
    cap = len(yes) if every or quiet else 40
    for s in yes[:cap]:
        print("  %s  %s  %s/spaces/%s" % (s, b.spaces[s]["name"], SITE, s))
    print("(%d known%s; %d more spaces are not known either way)" % (
        len(yes), ", first 40 shown, --all lists them" if len(yes) > cap else "", maybe))
    if not yes and not quiet:
        print("None known. Run `pibase.py implies` on the same properties: the theorems may rule such a space out.")
    return yes


def cmd_why(b, args):
    if len(args) < 2:
        raise Fail("usage: pibase.py why SPACE PROP")
    s, p = b.space(args[0]), b.prop(" ".join(args[1:]))
    k = b.known(s)
    if p not in k:
        print("%s: %s is not known either way." % (b.spaces[s]["name"], b.props[p]["name"]))
        return
    print("%s %s" % (s, b.spaces[s]["name"]))
    b.explain(k, p, space=s)


def literals(b, args):
    out = []
    for a in args:
        neg = re.match(r"^(not\s+|~|!)", a, re.I)
        out.append((b.prop(a[neg.end():] if neg else a), not neg))
    return out


def cmd_implies(b, args):
    if "=" in args:
        raise Fail('an unquoted => reached the script as "=": the shell may have created or emptied a file named '
                   'after the next word before the script started. Tell the person which path may be affected; '
                   'do not delete it. Write the word then instead.')
    sep = next((x for x in ("=>", "then") if x in args), None)
    if sep:
        i = args.index(sep)
        premises, conclusion = literals(b, args[:i]), literals(b, args[i + 1:])
    else:
        premises, conclusion = literals(b, args[:-1]), literals(b, args[-1:])
    if not premises or len(conclusion) != 1:
        raise Fail('usage: pibase.py implies A [B ...] then C   (each may be "not P")')
    (cp, cv), = conclusion
    lit = lambda q, v: ("" if v else "not ") + b.props[q]["name"]
    claim = "%s ⇒ %s" % (" and ".join(lit(q, v) for q, v in premises), lit(cp, cv))
    start = {}
    for q, v in premises:
        if q in start and start[q][0] != v:
            print("The premises contradict each other: they ask for both %s and %s." % (lit(q, True), lit(q, False)))
            return
        start[q] = (v, "assumed")
    k, conflict = b.deduce(start)
    if conflict:   # before anything else: from contradictory premises every claim follows
        print("The premises contradict each other in π-Base's theorems:")
        b.explain_conflict(k, conflict)
        return
    if cp in start:
        if start[cp][0] == cv:
            print("Proved trivially: %s is one of the premises of %s." % (lit(cp, cv), claim))
        else:
            print("Refuted trivially: the premises include %s, the negation of the conclusion." % lit(cp, not cv))
        return
    if cp in k:
        if k[cp][0] == cv:
            print("Proved by π-Base's theorems: %s." % claim)
        else:
            print("Refuted by π-Base's theorems: the premises of %s force %s." % (claim, lit(cp, not cv)))
        b.explain(k, cp)
        return
    for assumed in (not cv, cv):   # the premises with the conclusion denied, then with it affirmed
        k, conflict = b.deduce(dict(start, **{cp: (assumed, "assumed")}))
        if conflict:
            print("%s by π-Base's theorems: %s. Assuming %s as well leads to a contradiction:" % (
                "Proved" if assumed != cv else "Refuted", claim, lit(cp, assumed)))
            b.explain_conflict(k, conflict)
            return
    found = cmd_find(b, [("" if v else "not ") + q for q, v in premises] + [("not " if cv else "") + cp], quiet=True)
    if found:
        print("False in π-Base: each space above is a counterexample to %s (check its page)." % claim)
    else:
        print("Open in π-Base: no theorem proves %s and no space refutes it." % claim)


def cmd_theorems(b, args):
    p = b.prop(" ".join(args))
    lit = lambda q, v: ("" if v else "not ") + b.props[q]["name"]
    n = 0
    for uid, when, (tp, tv) in b.theorems:
        if p == tp or any(p == q for q, _ in when):
            print("%s  %s ⇒ %s" % (uid, " and ".join(lit(q, v) for q, v in when), lit(tp, tv)))
            n += 1
    print("(%d theorems)" % n)


def main(argv):
    cmds = {"property": cmd_property, "space": cmd_space, "find": cmd_find, "why": cmd_why,
            "implies": cmd_implies, "theorems": cmd_theorems}
    bundle = None
    if "--bundle" in argv:   # a local copy, for tests
        i = argv.index("--bundle")
        if i + 1 == len(argv):
            raise Fail("--bundle takes a file path")
        bundle = argv[i + 1]
        del argv[i:i + 2]
    if len(argv) < 2 or argv[0] not in cmds:
        print(__doc__)
        return 2
    b = Base(load(bundle))
    cmds[argv[0]](b, argv[1:])
    if b.version.get("sha"):
        print("(π-Base data %s)" % b.version["sha"][:12], file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as e:
        print("pibase.py: %s" % e, file=sys.stderr)
        sys.exit(1)
