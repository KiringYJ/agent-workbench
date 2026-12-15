# Modified for Agent Workbench: run subprocesses in UTF-8 mode for redirected Windows output.
"""Offline tests for dart.py. Run: python -m unittest discover -s skills/dart-query/scripts -p 'test_*.py'

The YAML snippets marked "from dart_data" are short excerpts of the Database of Ring Theory's data
(https://github.com/rschwiebert/dart_data, CC BY 4.0); the small database built below is
synthetic, in the same layout.
"""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().with_name("dart.py")
spec = importlib.util.spec_from_file_location("dart_helper", SCRIPT)
dart = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dart)


class Yaml(unittest.TestCase):
    def test_real_excerpts(self):
        # from dart_data: a multi-line plain value (db/ringapp/keyword/KWD_000004.yaml)
        text = ("description: Given two rings $R$ and $S$, and an $R, S$ bimodule $M$, the underlying\n"
                "  set is $R\\times M\\times S$. Addition and multiplication are given by matrix operations\n"
                "  in $\\begin{bmatrix}R&M\\\\0&S\\end{bmatrix}$\nname: triangular ring\n")
        self.assertEqual(dart.parse_yaml(text), {
            "description": "Given two rings $R$ and $S$, and an $R, S$ bimodule $M$, the underlying set is "
                           "$R\\times M\\times S$. Addition and multiplication are given by matrix operations in "
                           "$\\begin{bmatrix}R&M\\\\0&S\\end{bmatrix}$", "name": "triangular ring"})
        # from dart_data: nested mappings, [], booleans, integers, a multi-line single-quoted value
        text = ("PROP_000007:\n  citation_left: []\n  crosstable_pk: 35139\n  has_on_left: true\n"
                "  reason_left: 'Logic (rings) 621: \\( \"Baer\" \\) <=== \\( \"orthogonally finite\" \\) AND\n"
                "    \\( \"Rickart\" on the left\\).'\n  ring: RING_000019\n")
        self.assertEqual(dart.parse_yaml(text), {"PROP_000007": {
            "citation_left": [], "crosstable_pk": 35139, "has_on_left": True, "ring": "RING_000019",
            "reason_left": 'Logic (rings) 621: \\( "Baer" \\) <=== \\( "orthogonally finite" \\) AND '
                           '\\( "Rickart" on the left\\).'}})
        # from dart_data: double-quoted values with escapes; a sequence of numbers; null
        text = ('authors: "M. T. Ko\\u015Fan"\njournal: "Journal f\\xFCr die reine und angewandte Mathematik"\n'
                "citation:\n- 580\n- CITE_000001\nexample: null\n")
        self.assertEqual(dart.parse_yaml(text), {"authors": "M. T. Koşan",
                                                 "journal": "Journal für die reine und angewandte Mathematik",
                                                 "citation": [580, "CITE_000001"], "example": None})

    def test_folding_and_escapes(self):
        self.assertEqual(dart.parse_yaml("a: 'one\n\n  two ''q'''\n"), {"a": "one\ntwo 'q'"})
        self.assertEqual(dart.parse_yaml('a: "x\\\n  \\ y\\ty"\n'), {"a": "x y\ty"})
        self.assertEqual(dart.parse_yaml('a: "x \n  y"\n'), {"a": "x y"})
        self.assertEqual(dart.parse_yaml("a: '1'\nb: '~'\nc: '1.5'\nd: ?-ring\ne: -7\n"),
                         {"a": "1", "b": "~", "c": "1.5", "d": "?-ring", "e": -7})
        self.assertEqual(dart.parse_yaml("{}\n"), {})

    def test_refusals(self):
        for text in ("a:\tb\n", "a: b # note\n", "a: &x b\n", "a: !!python/str b\n", "a: |\n  b\n",
                     "a: {b: 1}\n", "a: [1]\n", "a: yes\n", "a: 1.5\n", "a: 2002-12-14\n", "a: 0x1F\n",
                     "a: 1\na: 2\n", "a:\n   b: 1\n", "a: 'open\n", "a: 'x' y\n", "a:\n", "- a\n",
                     "a:\n- - b\n", "a:\n- b: c\n", "a: b: c\n", "a: x\u2028y\n", "---\na: b\n", "a: b\n\nc: d\n",
                     'a: "\\U00110000"\n', 'a: "\\uD800"\n'):
            with self.subTest(text=text), self.assertRaises(dart.YamlError):
                dart.parse_yaml(text)


def write(root, files):
    for path, text in files.items():
        p = Path(root) / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def prop(name, symmetric, comm_only=False, definition="A definition.", cites=" []"):
    return ("citation:%s\ncommutative_only: %s\ndefinition: %s\nname: %s\nsymmetric: %s\n"
            % (cites, str(comm_only).lower(), definition, name, str(symmetric).lower()))


def rp(ring, pid, left, right, reason_left="null", reason_right="null", cl=" []", cr=" []"):
    return ("%s:\n  citation_left:%s\n  citation_right:%s\n  crosstable_pk: 1\n  has_on_left: %s\n"
            "  has_on_right: %s\n  property: %s\n  reason_left: %s\n  reason_right: %s\n  ring: %s\n"
            % (pid, cl, cr, left, right, pid, reason_left, reason_right, ring))


def ring(name, comm, keywords=" []", cites=" []"):
    return ("citation:%s\ndescription: %s, see <a href=\"/rings/ring/1\">$R_1$</a>.\nis_commutative: %s\n"
            "keywords:%s\nkrull_dim: null\nname: %s\nnotes: null\noptional_template: ''\n"
            % (cites, name, comm, keywords, name))


FILES = {
    "LICENSE.md": "Attribution 4.0 International\n\n(text)\n",
    "db/publications/publication/PUB_000001.yaml":
        "authors: T. Lam\nbook_title: ''\ndoi: ''\njournal: ''\nnumber: null\npages: ''\npublisher: Springer\n"
        "title: A first course in noncommutative rings\nurl: ''\nvolume: 131\nyear: 2013\n",
    "db/publications/publication/PUB_000002.yaml":
        'authors: "M. T. Ko\\u015Fan"\nbook_title: \'\'\ndoi: 10.1000/x\njournal: J. Algebra\nnumber: 2\n'
        "pages: 1-9\npublisher: ''\ntitle: Rings\nurl: ''\nvolume: 7\nyear: 2001\n",
    "db/ringapp/citation/CITE_000001.yaml": "location: p 20\npublication: PUB_000001\n",
    "db/ringapp/citation/CITE_000002.yaml": "location: Theorem 2\npublication: PUB_000002\n",
    "db/ringapp/erratum/ERR_000001.yaml": "corrected_location: []\ndescription: Theorem 2 needs a hypothesis.\n"
                                          "error_location: CITE_000002\nexample: null\n",
    "db/ringapp/keyword/KWD_000004.yaml": "description: Matrix rings with a zero corner.\nname: triangular ring\n",
    "db/ringapp/dimension/DIM_000004.yaml": "definition: Supremum of projective dimensions.\nname: global dimension\n"
                                            "symmetric: false\n",
    "db/ringapp/subset/SUBSET_000001.yaml": "definition: Intersection of maximal right ideals.\nname: Jacobson radical\n",
    "db/ringapp/metaproperty/METAPROP_000001.yaml": "definition: Shared by Morita equivalent rings.\n"
                                                    "name: Morita invariant\nrelation_type: MORITA_EQ_TO\n",
    "db/ringapp/logic/LOG_000009.yaml":
        "active: true\ncitation:\n- CITE_000001\nconcs: ring_deduced(\"has\",3,64)\nhyps: ring_deduced(\"has\",3,63)\n"
        "readable: ring is Artinian on the right ===> ring is Noetherian on the right\nsymmetric: false\nvariety: 0\n",
    "db/ringapp/logic/LOG_000002.yaml":
        "active: false\ncitation: []\nconcs: ring_deduced(\"has\",1,64)\nhyps: ring_deduced(\"has\",0,1)\n"
        "readable: old entry\nsymmetric: true\nvariety: 0\n",
    "db/ringapp/property/PROP_000001/data.yaml": prop("commutative", True),
    "db/ringapp/property/PROP_000010/data.yaml": prop("reduced", True, definition="No nonzero nilpotents"),
    "db/ringapp/property/PROP_000011/data.yaml": prop("semiprime", True),
    "db/ringapp/property/PROP_000006/data.yaml": prop("semiprimitive", True),
    "db/ringapp/property/PROP_000063/data.yaml": prop("Artinian", False),
    "db/ringapp/property/PROP_000064/data.yaml": prop("Noetherian", False, definition="ACC on right ideals",
                                                      cites="\n- CITE_000001"),
    "db/ringapp/property/PROP_000064/metaproperties.yaml":
        "METAPROP_000001:\n  citation:\n  - 2\n  commutative_only: false\n  crosstable_pk: 1\n  example: null\n"
        "  has_metaproperty: true\n  metaproperty: METAPROP_000001\n  property: PROP_000064\n  relation: null\n",
    "db/ringapp/property/PROP_000130/data.yaml": prop("Krull domain", True, comm_only=True),
    # RING_000001: commutative and Noetherian
    "db/ringapp/ring/RING_000001/data.yaml": ring("$\\mathbb Z$", "true", cites="\n- CITE_000001"),
    "db/ringapp/ring/RING_000001/properties.yaml":
        rp("RING_000001", "PROP_000001", "true", "true") + rp("RING_000001", "PROP_000010", "true", "true")
        + rp("RING_000001", "PROP_000063", "false", "false") + rp("RING_000001", "PROP_000064", "true", "true")
        + rp("RING_000001", "PROP_000130", "true", "true", "'Logic (rings) 9: deduced'", "'Logic (rings) 9: deduced'"),
    # RING_000019: Noetherian on the right only
    "db/ringapp/ring/RING_000019/data.yaml": ring("Right-not-left Noetherian triangular ring", "false",
                                                 keywords="\n- KWD_000004"),
    "db/ringapp/ring/RING_000019/properties.yaml":
        rp("RING_000019", "PROP_000001", "false", "false") + rp("RING_000019", "PROP_000010", "false", "false")
        + rp("RING_000019", "PROP_000063", "false", "false")
        + rp("RING_000019", "PROP_000064", "false", "true", "Given in Lam FC p 20", "'Logic (rings) 9: from Artinian'",
             cl="\n  - CITE_000001", cr="\n  - CITE_000002")
        + rp("RING_000019", "PROP_000130", "false", "false"),
    "db/ringapp/ring/RING_000019/dimensions.yaml":
        "DIM_000004:\n  citation: []\n  crosstable_pk: 1\n  dimension_type: DIM_000004\n  left_dimension: ''\n"
        "  reason_left: null\n  reason_right: null\n  right_dimension: '1'\n  ring: RING_000019\n",
    "db/ringapp/ring/RING_000019/subsets.yaml":
        "SUBSET_000001:\n  citation: []\n  crosstable_pk: 1\n  reason: null\n  ring: RING_000019\n"
        "  subset: $\\begin{bmatrix}0&\\mathbb Q\\\\0&0\\end{bmatrix}$\n  subset_type: SUBSET_000001\n",
    "db/ringapp/ring/RING_000019/RING_000019_details.html": "<p>details</p>\n",
    # RING_000021: Noetherian on the left only
    "db/ringapp/ring/RING_000021/data.yaml": ring("Left-not-right Noetherian domain", "false"),
    "db/ringapp/ring/RING_000021/properties.yaml":
        rp("RING_000021", "PROP_000001", "false", "false") + rp("RING_000021", "PROP_000010", "true", "true")
        + rp("RING_000021", "PROP_000064", "true", "false"),
    # RING_000030: little known
    "db/ringapp/ring/RING_000030/data.yaml": ring("Mystery ring", "false"),
    "db/ringapp/ring/RING_000030/properties.yaml":
        rp("RING_000030", "PROP_000001", "false", "false")
        + rp("RING_000030", "PROP_000064", "null", "true", "null", "'Logic (modules) 1: from a module'"),
    "db/moduleapp/citation/MODCITE_000001.yaml": "location: p. 315\npublication: PUB_000001\n",
    "db/moduleapp/logic/MODLOG_000001.yaml":
        "active: true\ncitation:\n- MODCITE_000001\nconcs: module_deduced(\"has\",2)\nhyps: module_deduced(\"has\",1)\n"
        "readable: module is Artinian ===> module is Noetherian\nvariety: 0\n",
}


class Commands(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "dart_data"
        write(self.data, FILES)

    def tearDown(self):
        self.tmp.cleanup()

    def run_dart(self, *args, ok=True):
        env = dict(os.environ, XDG_CACHE_HOME=str(Path(self.tmp.name) / "cache"))
        r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), *args, "--data", str(self.data)],
                           capture_output=True, encoding="utf-8", env=env)
        self.assertEqual(r.returncode, 0 if ok else 1, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_ring_sides_and_unknowns(self):
        out = self.run_dart("ring", "19")
        self.assertIn("RING_000019  Right-not-left Noetherian triangular ring  "
                      "https://ringtheory.herokuapp.com/rings/ring/19/", out)
        self.assertIn("see $R_1$ (RING_000001).", out)
        self.assertIn("Keywords: triangular ring (KWD_000004)", out)
        self.assertIn("Expanded details: https://ringtheory.herokuapp.com/rings/ring/19/expanded-details/", out)
        self.assertIn("Data file: db/ringapp/ring/RING_000019/RING_000019_details.html", out)
        self.assertIn("  On the right only (lacks it on the left) (1):\n    Noetherian", out)
        self.assertIn("  On neither side (1):\n    Artinian", out)
        self.assertIn("  Unknown (2):\n    semiprime; semiprimitive", out)
        self.assertNotIn("Krull domain", out)   # commutative-only, hidden for a noncommutative ring
        self.assertIn("(1 properties defined only for commutative rings are left out", out)
        self.assertIn("global dimension: left unknown, right 1", out)
        self.assertIn("Jacobson radical: $\\begin{bmatrix}0&\\mathbb Q\\\\0&0\\end{bmatrix}$", out)
        out = self.run_dart("ring", "RING_000030")
        self.assertIn("Known on one side only (1):\n    Noetherian (left unknown, right has)", out)
        out = self.run_dart("ring", "1")
        self.assertIn("Properties (a commutative ring: left and right agree; 7):", out)
        self.assertIn("  Has (4):\n    commutative; Krull domain; Noetherian; reduced", out)

    def test_why_gives_reasons_logic_citations_and_errata(self):
        out = self.run_dart("why", "19", "noetherian")
        self.assertIn("Left: lacks.\n  Reason: Given in Lam FC p 20", out)
        self.assertIn("T. Lam. A first course in noncommutative rings. Springer (2013), p 20  [CITE_000001]", out)
        self.assertIn("Right: has.\n  Reason: Logic (rings) 9: from Artinian", out)
        self.assertIn("deduced by DaRT's logic entry LOG_000009: ring is Artinian on the right ===> ring is "
                      "Noetherian on the right (also used with left and right exchanged)", out)
        self.assertIn("M. T. Koşan. Rings. J. Algebra 7(2), 1-9 (2001), doi:10.1000/x, Theorem 2  [CITE_000002]", out)
        self.assertIn("Erratum ERR_000001 for CITE_000002: Theorem 2 needs a hypothesis.", out)
        out = self.run_dart("why", "30", "noetherian")   # deduced by DaRT's module logic
        self.assertIn("deduced by DaRT's logic entry MODLOG_000001: module is Artinian ===> module is Noetherian", out)
        self.assertIn("T. Lam. A first course in noncommutative rings. Springer (2013), p. 315  [MODCITE_000001]", out)
        out = self.run_dart("why", "30", "reduced")
        self.assertIn("Not recorded in DaRT: unknown.", out)
        self.assertIn("Value: has.", self.run_dart("why", "1", "reduced"))

    def test_property(self):
        out = self.run_dart("property", "Noetherian")
        self.assertIn("Sides: a left and a right version", out)
        self.assertIn("has: Morita invariant", out)
        self.assertIn("  On both sides (1):\n    RING_000001", out)
        self.assertIn("  On the left only (lack it on the right) (1):\n    RING_000021", out)
        self.assertIn("  On the right only (lack it on the left) (1):\n    RING_000019", out)
        self.assertIn("  Known on one side only (1):\n    RING_000030  Mystery ring  (left unknown, right has)", out)
        out = self.run_dart("property", "krull domain")
        self.assertIn("Rings (1 commutative rings):", out)
        out = self.run_dart("property", "reduced")
        self.assertIn("  Have it (2):", out)
        self.assertIn("  Unknown (1):\n    RING_000030", out)

    def test_find_with_sides_mirror_and_unknowns(self):
        out = self.run_dart("find", "right Noetherian", "not left noetherian", "--unknown")
        self.assertIn("Rings that are Noetherian on the right and not Noetherian on the left:\n  RING_000019", out)
        self.assertIn("(1 rings known; 1 more not known either way; 2 ruled out)", out)
        self.assertIn("Not known either way (the terms DaRT cannot decide):\n  RING_000030", out)
        self.assertIn("unknown: not Noetherian on the left", out)
        self.assertIn("they are Noetherian on the left and not Noetherian on the right):\n  RING_000021", out)
        out = self.run_dart("find", "Noetherian on the left", "reduced")
        self.assertIn("RING_000021", out)
        self.assertIn("RING_000001", out)
        out = self.run_dart("find", "krull domain")
        self.assertIn("searching DaRT's 1 commutative rings", out)
        out = self.run_dart("find", "commutative", "right artinian")
        self.assertIn("None known in DaRT. That is not a proof", out)
        self.assertNotIn("opposite ring", out)   # no mirror search when commutativity is required

    def test_find_input_errors(self):
        self.assertIn('write "left Noetherian" or "right Noetherian"', self.run_dart("find", "noetherian", ok=False))
        self.assertIn("has no left or right version", self.run_dart("find", "left reduced", ok=False))
        self.assertIn("repeats an earlier term", self.run_dart("find", "reduced", "reduced", ok=False))
        self.assertIn("contradicts an earlier term", self.run_dart("find", "reduced", "not reduced", ok=False))
        self.assertIn("names a side twice", self.run_dart("find", "left Noetherian on the right", ok=False))
        self.assertIn("matches 2 property names", self.run_dart("find", "semiprim", ok=False))
        self.assertIn("no property is named like", self.run_dart("find", "Gorenstein", ok=False))
        self.assertIn("digits other than 0-9", self.run_dart("ring", "\uff11\uff19", ok=False))
        self.assertIn("DaRT has no ring RING_000999", self.run_dart("ring", "999", ok=False))
        self.assertIn("--unknown does not apply to ring", self.run_dart("ring", "19", "--unknown", ok=False))
        self.assertIn("unknown option --bogus", self.run_dart("find", "reduced", "--bogus", ok=False))

    def test_lists_logic_and_version(self):
        out = self.run_dart("rings", "triangular")
        self.assertIn("RING_000019", out)
        self.assertIn("(1 rings)", out)
        out = self.run_dart("properties", "nilpotents")
        self.assertIn("PROP_000010  reduced", out)
        out = self.run_dart("logic", "PROP_000064")
        self.assertIn("1 active", out)
        self.assertIn("LOG_000009", out)
        self.assertIn("(1 inactive entries are not shown", out)
        out = self.run_dart("version")
        self.assertIn("Licence (LICENSE.md): Attribution 4.0 International", out)
        self.assertIn("4 rings, 7 ring properties, 15 ring-property records, 1 active logic entries", out)

    def test_unexpected_data_is_refused(self):
        bad = dict(FILES)
        bad["db/ringapp/ring/RING_000030/properties.yaml"] = rp("RING_000030", "PROP_000999", "true", "true")
        write(self.data, bad)
        self.assertIn("not a property of this ring known to DaRT", self.run_dart("version", ok=False))
        write(self.data, {"db/ringapp/ring/RING_000030/properties.yaml": "PROP_000001:\n  has_on_left: 1.5\n"})
        self.assertIn("cannot read db/ringapp/ring/RING_000030/properties.yaml: line 2", self.run_dart("version", ok=False))


def archive(sha, files, top=None):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for path, text in files.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo("%s/%s" % (top or "dart_data-" + sha, path))
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def tree(files):
    return {"truncated": False, "tree": [{"path": p, "type": "blob", "sha": dart.blob_id(t.encode("utf-8"))}
                                         for p, t in files.items()]}


SHA, TREE = "a" * 40, "b" * 40


class Archive(unittest.TestCase):
    def test_verified_files(self):
        files, details = dart.verified_files(archive(SHA, FILES), SHA, tree(FILES))
        self.assertIn("db/ringapp/ring/RING_000019/properties.yaml", files)
        self.assertNotIn("db/ringapp/ring/RING_000019/RING_000019_details.html", files)
        self.assertEqual(details, ["db/ringapp/ring/RING_000019/RING_000019_details.html"])
        self.assertEqual(len(dart.build(files, details)["rings"]), 4)

    def test_damaged_archives_are_refused(self):
        changed = dict(FILES, **{"db/ringapp/citation/CITE_000001.yaml": "location: p 21\npublication: PUB_000001\n"})
        cases = [(archive(SHA, changed), tree(FILES), "does not match GitHub's blob id"),
                 (archive(SHA, {k: v for k, v in FILES.items() if "CITE_000002" not in k}), tree(FILES), "lacks 1 of"),
                 (archive(SHA, FILES, top="dart_data-" + "c" * 40), tree(FILES), "not of commit"),
                 (archive(SHA, FILES)[:-300], tree(FILES), "damaged or incomplete"),
                 (archive(SHA, FILES), dict(tree(FILES), truncated=True), "whole file tree")]
        for raw, listing, message in cases:
            with self.subTest(message=message), self.assertRaises(dart.Fail) as cm:
                dart.verified_files(raw, SHA, listing)
            self.assertIn(message, str(cm.exception))


class Cache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(dart, "CACHE", Path(self.tmp.name) / "dart")
        self.patch.start()
        self.calls = []

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def network(self, sha=SHA, files=FILES, fail=False):
        def get_json(url):
            self.calls.append(url)
            if fail:
                raise dart.Fail("cannot reach api.github.com")
            if "/commits/" in url:
                return {"sha": sha, "commit": {"tree": {"sha": TREE}, "committer": {"date": "2026-11-20T23:14:03Z"}}}
            return tree(files)

        def get(url, **kw):
            self.calls.append(url)
            return archive(sha, files)
        return mock.patch.multiple(dart, get_json=get_json, get=get)

    def test_cold_warm_and_same_commit(self):
        with self.network():
            index = dart.cached_data()
        self.assertEqual((index["commit"], index["date"], len(self.calls)), (SHA, "2026-11-20", 3))
        self.calls.clear()
        with self.network():
            self.assertEqual(dart.cached_data()["commit"], SHA)
        self.assertEqual(self.calls, [])   # checked less than a day ago
        state = dart.CACHE / "state.json"
        state.write_text(json.dumps({"checked": time.time() - 2 * 86400}))
        with self.network():
            dart.cached_data()
        self.assertEqual(len(self.calls), 1)   # same commit: no tree or archive download

    def test_failed_refresh_keeps_the_old_index(self):
        with self.network():
            dart.cached_data()
        (dart.CACHE / "state.json").write_text(json.dumps({"checked": time.time() - 2 * 86400}))
        err = io.StringIO()
        with self.network(fail=True), mock.patch.object(sys, "stderr", err):
            self.assertEqual(dart.cached_data()["commit"], SHA)
        self.assertIn("could not check GitHub", err.getvalue())
        self.assertIn("using the cached data at commit aaaaaaa of 2026-11-20", err.getvalue())
        self.calls.clear()
        err = io.StringIO()
        with self.network(fail=True), mock.patch.object(sys, "stderr", err):
            self.assertEqual(dart.cached_data()["commit"], SHA)
        self.assertIn("using the cached data at commit aaaaaaa", err.getvalue())
        self.assertEqual(self.calls, [])

    def test_no_cache_and_no_network_fails(self):
        with self.network(fail=True), self.assertRaises(dart.Fail):
            dart.cached_data()
        with self.network():   # a failure does not block the next attempt when nothing is cached
            self.assertEqual(dart.cached_data()["commit"], SHA)

    def test_damaged_cache_is_rebuilt(self):
        dart.CACHE.mkdir(parents=True)
        (dart.CACHE / "index.json").write_text(json.dumps({"version": dart.INDEX_VERSION, "rings": []}))
        (dart.CACHE / "state.json").write_text(json.dumps({"checked": time.time()}))
        with self.network():
            self.assertEqual(len(dart.cached_data()["rings"]), 4)

    def test_unreadable_new_data_keeps_the_old_index(self):
        with self.network():
            dart.cached_data()
        (dart.CACHE / "state.json").write_text(json.dumps({"checked": time.time() - 2 * 86400}))
        bad = dict(FILES, **{"db/ringapp/keyword/KWD_000004.yaml": "name: x\ndescription: yes\n"})
        err = io.StringIO()
        with self.network(sha="d" * 40, files=bad), mock.patch.object(sys, "stderr", err):
            self.assertEqual(dart.cached_data()["commit"], SHA)
        self.assertIn("cannot read db/ringapp/keyword/KWD_000004.yaml", err.getvalue())


class Network(unittest.TestCase):
    def test_rate_limit_is_reported(self):
        headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1795330000"}
        e = urllib.error.HTTPError("https://api.github.com/x", 403, "Forbidden", headers, None)
        with mock.patch.object(dart.urllib.request, "urlopen", side_effect=e), self.assertRaises(dart.Fail) as cm:
            dart.get("https://api.github.com/x")
        self.assertIn("limit for requests without a token is used up until", str(cm.exception))

    def test_long_retry_after_is_reported_not_slept(self):
        e = urllib.error.HTTPError("https://api.github.com/x", 503, "Busy", {"Retry-After": "120"}, None)
        with mock.patch.object(dart.urllib.request, "urlopen", side_effect=e), \
                mock.patch.object(dart.time, "sleep") as sleep, self.assertRaises(dart.Fail) as cm:
            dart.get("https://api.github.com/x")
        self.assertIn("asks to wait 120 seconds", str(cm.exception))
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
