# Modified for Agent Workbench: exercise concurrent cache refreshes on Windows as well as POSIX.
"""Offline tests for eczoo.py. Run: python -m unittest discover -s skills/eczoo-query/scripts -p 'test_*.py'"""

import contextlib
import gzip
import http.client
import importlib.util
import io
import json
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("eczoo", Path(__file__).resolve().with_name("eczoo.py"))
eczoo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eczoo)

CSS_DESCRIPTION = r"""An \([[n,k,d]]\) code built from two \hyperref[code:ldpc_c]{classical codes} \cite{arXiv:quant-ph/9512032,preset:MacSlo}
and \hyperref[topic:homology]{chain complexes}~over \(\mathbb{Z}_2\) with 50\% \& more.

The check matrix is
\begin{align}
H=\begin{pmatrix}0 & H_Z\\ H_X & 0\end{pmatrix}
\label{eq:parity}
\end{align}
and \eqref{eq:parity} holds \cite[Lemma 7.4]{manual:{A. Author, \emph{Book, with commas}, 2001}}.
Again \cite{arxiv:quant-ph/9512032} and see \ref{code:surface} or \eqref{eq:far}.

\subsection{Homology}
\begin{defterm}{CSS-to-homology correspondence}
\label{topic:homology}
Codes are ``chain complexes'' -- see \href{https://example.org/notes}{these notes} and
\href{https://doi.org/10.1103%2Fphysreva.54.1098}{DOI}.
\end{defterm}
\begin{enumerate}[(a)]
\item \textit{First}: one.
\item Second: two.
\end{enumerate}
\begin{table}
  \begin{cells}
  \celldata<c H, c H>{alphabet & name}
  \celldata<c, c>{\(\mathbb{F}_2\) & bits \\ \(G\) & groups}
  \end{cells}
  \caption{Alphabets over \(\mathbb{F}_q\).}
  \label{table:alphabets}
\end{table}
\begin{figure}
  \includegraphics{pic.svg}
  \caption{A picture.}
  \label{figure:pic}
\end{figure}
See Table \ref{table:alphabets} and \ref{figure:pic}; an unknown \frobnicate stays."""


def code(cid, name, parents=(), **extra):
    c = {"code_id": cid, "name": name, "description": extra.pop("description", "The %s." % name),
         "relations": {"parents": [{"code_id": p, "detail": d} for p, d in parents]},
         "_meta": {"changelog": [{"user_id": "alice", "date": "2025-05-01"}]},
         "_zoodb": {"source_file_path": "codes/%s.yml" % cid}}
    c.update(extra)
    return c


def fixture():
    codes = [
        code("ecc", "Error-correcting code (ECC)"),
        code("qecc", "Quantum error-correcting code (QECC)"),
        code("binary", "Binary code", [("ecc", "")]),
        code("qubits", "Qubit code", [("qecc", "")]),
        code("qudits", "Modular-qudit code", [("qecc", "")]),
        code("galois", "Galois-qudit code", [("qecc", "")]),
        code("ldpc_c", "Low-density parity-check (LDPC) code", [("binary", "")],
             features={"decoders": ["Belief propagation."]}),
        code("qudit_css", "Modular-qudit CSS code", [("qudits", "")]),
        code("css", "Qubit CSS code", [("qubits", ""), ("qudit_css", r"Modular-qudit CSS codes for \(q=2\).")],
             description=CSS_DESCRIPTION, short_name="CSS", alternative_names=["Qubit Euclidean code"],
             introduced=r"\cite{arxiv:quant-ph/9512032,doi:10.1/x}",
             protection=r"Distance \(d\) \cite{doi:10.1/y}.",
             features={"rate": "Rate one half.", "decoders": [r"Syndrome decoding \cite{doi:10.1/z}.", "Second decoder."]},
             notes=["A note."], physical="qubits", logical="qubits",
             _meta={"changelog": [{"user_id": "alice", "date": "2026-03-04"}, {"user_id": "bob", "date": "2021-01-02"}]}),
        code("surface", "Kitaev surface code", [("css", r"Surface codes are CSS \cite{doi:10.1/s}.")],
             alternative_names=["Toric code"], description="A surface code on a lattice. Decoders are many."),
        code("qldpc", "Qubit QLDPC code", [("css", "")], description="Quantum LDPC codes with sparse checks."),
        code("galois_ldpc", r"Galois \([[n,k]]\) LDPC code", [("galois", ""), ("qldpc", "")]),
        code("hamiltonian", "Hamiltonian-based code", [("qecc", "")], description="Ground states; surface mentioned."),
    ]
    codes = {c["code_id"]: c for c in codes}
    codes["css"]["relations"]["cousins"] = [{"code_id": "ldpc_c", "detail": r"Classical cousins \cite{doi:10.1/c}."}]
    codes["hamiltonian"]["relations"]["cousins"] = [{"code_id": "css", "detail": "Hamiltonian view."}]
    kingdoms = {
        "bits_into_bits": {"kingdom_id": "bits_into_bits", "name": "Binary Kingdom",
                           "parent_domain": {"domain_id": "classical_domain"}, "root_codes": [{"code_id": "binary"}]},
        "qubits_into_qubits": {"kingdom_id": "qubits_into_qubits", "name": "Qubit Kingdom",
                               "parent_domain": {"domain_id": "quantum_domain"}, "root_codes": [{"code_id": "qubits"}]},
        "qudits_into_qudits": {"kingdom_id": "qudits_into_qudits", "name": "Modular-qudit Kingdom",
                               "parent_domain": {"domain_id": "quantum_domain"}, "root_codes": [{"code_id": "qudits"}]},
        "galois_into_galois": {"kingdom_id": "galois_into_galois", "name": "Galois-qudit Kingdom",
                               "parent_domain": {"domain_id": "quantum_domain"}, "root_codes": [{"code_id": "galois"}]},
    }
    domains = {
        "classical_domain": {"domain_id": "classical_domain", "name": "Classical Domain",
                             "description": "Classical codes", "root_codes": [{"code_id": "ecc"}]},
        "quantum_domain": {"domain_id": "quantum_domain", "name": "Quantum Domain",
                           "description": "Quantum codes", "root_codes": [{"code_id": "qecc"}]},
    }

    def codelist(lid, title, select, intro=""):
        return {"list_id": lid, "title": title, "intro": intro, "codes": {"select": select}, "sort": {"by": "name"},
                "_zoodb": {"source_file_path": "codelists/%s.yml" % lid}}

    lists = [
        codelist("qubit_css", "Qubit CSS codes", [{"descendant_of": "css"}],
                 r"Codes like \hyperref[code:css]{CSS codes} \cite{doi:10.1/x}."),
        codelist("quantum", "Quantum codes", [{"domain": "quantum_domain", "not_any_domain": ["classical_domain"]}]),
        codelist("decoders", "Codes with decoders", [{"property_set": "features.decoders"}]),
        codelist("mixed", "Mixed", [{"descendant_of": "qldpc", "not_descendant_of": "galois"},
                                    {"cousin_of": "ldpc_c"}, {"manual_code_list": ["ecc"]}]),
        codelist("both", "Both", [{"all_descendant_of": ["qldpc", "galois"]}]),
        codelist("all", "Index of all codes", [{}]),
        codelist("weird", "Weird", [{"mystery_rule": "x"}]),
    ]
    snippets = [{"label": "codes/%s.yml#name" % c["code_id"], "text": c["name"]} for c in codes.values()]
    snippets += [{"label": "codelists/%s.yml#title" % cl["list_id"], "text": cl["title"]} for cl in lists]
    cites = [{"key": "arxiv:quant-ph/9512032", "text": "A. R. Calderbank and P. W. Shor, “Good codes” (1996)\n "
                                                      r"\href{https://arxiv.org/abs/quant-ph/9512032}{arXiv:quant-ph/9512032}"},
             {"key": "preset:MacSlo", "text": r"F. J. MacWilliams and N. J. A. Sloane, \emph{The Theory} (1977)"},
             {"key": "manual:{A. Author, \\emph{Book, with commas}, 2001}", "text": r"{A. Author, \emph{Book, with commas}, 2001}"},
             {"key": "doi:10.1/x", "text": "X paper"}, {"key": "doi:10.1/y", "text": "Y paper"},
             {"key": "doi:10.1/z", "text": "Z paper"}, {"key": "doi:10.1/s", "text": "S paper"},
             {"key": "doi:10.1/c", "text": "C paper"}]
    index = [{"label": "topic:homology", "href": "/c/css#defterm-x", "display": "CSS-to-homology correspondence"},
             {"label": "eq:far", "href": "/c/surface#eq-far", "display": "Kitaev surface code"}]
    return {"db": {"objects": {"code": codes, "kingdom": kingdoms, "domain": domains,
                               "codelist": {cl["list_id"]: cl for cl in lists},
                               "user": {"alice": {"user_id": "alice", "name": "Alice A."}}}, "schemas": {}},
            "zooflm": {"citations": cites, "snippets": snippets, "index": {"default": index}, "graphics": []}}


SMALL = {"code": 5, "kingdom": 2, "domain": 2, "codelist": 2}
STATE = {"date": "2026-11-15", "fetched": 1.0, "checked": 1.0}


def zoo():
    return eczoo.Zoo(fixture(), dict(STATE))


def run(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        fn(*args)
    return out.getvalue(), err.getvalue()


class Markup(unittest.TestCase):
    def setUp(self):
        self.zoo = zoo()
        self.text = eczoo.Text(self.zoo, eczoo.numbering([CSS_DESCRIPTION]))
        self.blocks = self.text.blocks(CSS_DESCRIPTION)
        self.all = "\n".join(self.blocks)

    def test_math_links_citations_and_escapes(self):
        self.assertEqual(self.blocks[0], "An $[[n,k,d]]$ code built from two classical codes [ldpc_c] [1, 2] and chain "
                                         "complexes over $\\mathbb{Z}_2$ with 50% & more.")
        self.assertEqual(self.blocks[1], "The check matrix is")
        self.assertEqual(self.blocks[2], "\\begin{align} H=\\begin{pmatrix}0 & H_Z\\\\ H_X & 0\\end{pmatrix} \\tag{1} \\end{align}")
        self.assertTrue(self.blocks[3].startswith("and (1) holds [3; Lemma 7.4]. Again [1] and see Kitaev surface code "
                                                  "[surface] or (an equation on the page of Kitaev surface code [surface])."))

    def test_citation_keys(self):
        # arXiv: and arxiv: are one citation; a manual key keeps its commas inside braces
        self.assertEqual(self.text.cites, {"arxiv:quant-ph/9512032": 1, "preset:MacSlo": 2,
                                           "manual:{A. Author, \\emph{Book, with commas}, 2001}": 3})

    def test_structures(self):
        self.assertIn("-- Homology --", self.blocks)
        self.assertIn("CSS-to-homology correspondence (definition): Codes are “chain complexes” – see these "
                      "notes (https://example.org/notes) and https://doi.org/10.1103/physreva.54.1098.", self.blocks)
        self.assertIn("(a) First: one.", self.blocks)
        self.assertIn("(b) Second: two.", self.blocks)
        self.assertIn("[Table 1: Alphabets over $\\mathbb{F}_q$.]", self.blocks)
        self.assertIn("| alphabet | name |", self.blocks)
        self.assertIn("| $\\mathbb{F}_2$ | bits |", self.blocks)
        self.assertIn("| $G$ | groups |", self.blocks)
        self.assertIn("[Figure 1: A picture.]", self.blocks)
        self.assertIn("(an image; see the zoo page)", self.blocks)
        self.assertIn("See Table Table 1 and Figure 1; an unknown \\frobnicate stays.", self.blocks)
        self.assertNotIn("\\label", self.all)

    def test_references_render(self):
        self.assertEqual(self.zoo.quiet.inline(self.zoo.refs["arxiv:quant-ph/9512032"]),
                         "A. R. Calderbank and P. W. Shor, “Good codes” (1996) arXiv:quant-ph/9512032")
        self.assertEqual(self.zoo.quiet.inline(self.zoo.refs["manual:{A. Author, \\emph{Book, with commas}, 2001}"]),
                         "A. Author, Book, with commas, 2001")

    def test_citations_belong_to_their_paragraph(self):
        cited = eczoo.Text(self.zoo).cited_blocks(r"One \cite{a,b}." + "\n\n" + r"Two \textit{see \cite[p. 2]{c}}.")
        self.assertEqual(cited, [("One [1, 2].", {1, 2}), ("Two see [3; p. 2].", {3})])

    def test_shortening_never_splits_math(self):
        self.assertEqual(eczoo.cut("short", 10), "short")
        self.assertEqual(eczoo.cut("ab $x+y+z$ cd", 8), "ab\u2026")
        self.assertEqual(eczoo.cut("ab $x$ cd ef gh", 10), "ab $x$ cd\u2026")

    def test_quiet_drops_citations(self):
        self.assertEqual(self.zoo.quiet.inline(r"Codes \cite{doi:10.1/x} exist."), "Codes exist.")


class Hierarchy(unittest.TestCase):
    def setUp(self):
        self.zoo = zoo()

    def test_primary_chain_kingdom_and_domain(self):
        z = self.zoo
        self.assertEqual(z.chain("surface"), ["surface", "css", "qubits"])
        self.assertEqual((z.kingdom_of("surface"), z.domain_of("surface")), ("qubits_into_qubits", "quantum_domain"))
        # the first parent decides: galois_ldpc also descends from qldpc, but sits in the Galois kingdom
        self.assertEqual(z.kingdom_of("galois_ldpc"), "galois_into_galois")
        # a kingdom root code has no primary parent, and a code outside every kingdom keeps its domain
        self.assertEqual(z.chain("qubits"), ["qubits"])
        self.assertEqual((z.kingdom_of("hamiltonian"), z.domain_of("hamiltonian")), (None, "quantum_domain"))
        self.assertEqual(z.where("hamiltonian"), "Quantum Domain, no kingdom")
        self.assertEqual(eczoo.hierarchy(z, "surface"),
                         "Quantum Domain > Qubit Kingdom > Qubit code [qubits] > Qubit CSS code [css] > Kitaev surface code")

    def test_ancestors_and_descendants(self):
        z = self.zoo
        self.assertEqual(z.ancestors("surface"), {"surface": 0, "css": 1, "qubits": 2, "qudit_css": 2,
                                                  "qecc": 3, "qudits": 3})
        self.assertEqual(z.descendants("css"), {"surface": (1, "css"), "qldpc": (1, "css"), "galois_ldpc": (2, "qldpc")})

    def test_relations_both_ways(self):
        z = self.zoo
        self.assertEqual([r["code_id"] for r in z.rel("css", "children")], ["surface", "qldpc"])
        self.assertEqual([r["code_id"] for r in z.rel("css", "cousin_of")], ["hamiltonian"])
        self.assertEqual([r["code_id"] for r in z.rel("ldpc_c", "cousin_of")], ["css"])


class Lists(unittest.TestCase):
    def setUp(self):
        self.zoo = zoo()

    def test_selection_as_the_site(self):
        z = self.zoo

        def members(lid):
            return {c for c in z.codes if z.in_list(lid, c)}
        self.assertEqual(members("qubit_css"), {"css", "surface", "qldpc", "galois_ldpc"})   # itself included
        self.assertEqual(members("quantum"), {c for c in z.codes if z.domain_of(c) == "quantum_domain"})
        self.assertEqual(members("decoders"), {"ldpc_c", "css"})
        self.assertEqual(members("mixed"), {"qldpc", "css", "ecc"})   # qldpc but not galois_ldpc; a cousin; manual
        self.assertEqual(members("both"), {"galois_ldpc"})
        self.assertEqual(len(members("all")), len(z.codes))
        with self.assertRaises(eczoo.Fail):
            members("weird")
        self.assertEqual(z.lists_of("css"), (["qubit_css", "quantum", "decoders", "mixed"], 1))

    def test_sorted_by_name_text_case_sensitively(self):
        # "Galois \(..." sorts before "Kitaev", and capitals before lowercase, as JavaScript compares
        self.assertEqual(sorted(["css", "qldpc", "surface", "galois_ldpc"], key=self.zoo.sort_key),
                         ["galois_ldpc", "surface", "css", "qldpc"])


class Resolve(unittest.TestCase):
    def setUp(self):
        self.zoo = zoo()

    def test_code_ids(self):
        z = self.zoo
        for text in ("css", "CSS", " css ", "https://errorcorrectionzoo.org/c/css", "errorcorrectionzoo.org/c/css/",
                     "/c/css#defterm-x", "Qubit CSS code", "qubit euclidean code"):
            self.assertEqual(z.code_id(text), "css", text)
        self.assertEqual(z.code_id("Toric code"), "surface")
        self.assertEqual(z.code_id("galois [[n,k]] ldpc code"), "galois_ldpc")
        with self.assertRaises(eczoo.Fail) as e:
            z.code_id("surface code")
        self.assertIn("codes with those words in a name: surface (Kitaev surface code)", str(e.exception))
        with self.assertRaises(eczoo.Fail) as e:
            z.code_id("qubit_cs")
        self.assertIn("codes with those words in a name: css (Qubit CSS code)", str(e.exception))
        with self.assertRaises(eczoo.Fail) as e:
            z.code_id("survace")
        self.assertIn("close ids: surface (Kitaev surface code)", str(e.exception))
        with self.assertRaises(eczoo.Fail):
            z.code_id("")

    def test_kingdoms_and_domains(self):
        z = self.zoo
        self.assertEqual(z.kingdom_ids("qubit"), ["qubits_into_qubits"])
        self.assertEqual(z.kingdom_ids("Qubit Kingdom"), ["qubits_into_qubits"])
        self.assertEqual(z.kingdom_ids("https://errorcorrectionzoo.org/kingdom/galois_into_galois"), ["galois_into_galois"])
        self.assertEqual(z.kingdom_ids("qudits"), ["qudits_into_qudits"])       # a root code
        self.assertEqual(z.kingdom_ids("qudit"), ["qudits_into_qudits", "galois_into_galois"])
        with self.assertRaises(eczoo.Fail) as e:
            z.kingdom_ids("quantum")
        self.assertIn("is a domain, not a kingdom: use --domain quantum", str(e.exception))
        with self.assertRaises(eczoo.Fail):
            z.kingdom_ids("bosonic")
        self.assertEqual(z.domain_id("classical"), "classical_domain")
        self.assertEqual(z.domain_id("Quantum Domain"), "quantum_domain")
        with self.assertRaises(eczoo.Fail):
            z.domain_id("c-q")   # not in this fixture


def export_bytes(data=None):
    return json.dumps(data or fixture()).encode()


class Cache(unittest.TestCase):
    """download() replaced by canned answers; the cache in a temporary directory."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = eczoo.CACHE, eczoo.download, eczoo.MIN_COUNTS
        eczoo.CACHE = Path(self.tmp.name) / "eczoo"
        eczoo.MIN_COUNTS = SMALL
        self.calls = []
        self.answers = []

        def download(etag=None, modified=None, tries=3):
            self.calls.append((etag, modified))
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        eczoo.download = download

    def tearDown(self):
        eczoo.CACHE, eczoo.download, eczoo.MIN_COUNTS = self.saved
        self.tmp.cleanup()

    def fresh(self, raw=None):
        return (200, raw if raw is not None else export_bytes(), '"e1"', "Sun, 15 Nov 2026 15:40:29 GMT")

    def age(self, **fields):
        path = eczoo.CACHE / "state.json"
        state = json.loads(path.read_text())
        state.update(fields)
        path.write_text(json.dumps(state))

    def test_cold_download_is_cached_and_reused_for_a_week(self):
        self.answers = [self.fresh()]
        data, state = eczoo.zoo_data()
        self.assertEqual((state["date"], state["etag"]), ("2026-11-15", '"e1"'))
        self.assertEqual(self.calls, [(None, None)])
        eczoo.zoo_data()
        self.assertEqual(len(self.calls), 1)                       # checked less than a week ago
        self.age(checked=time.time() - 8 * 86400)
        self.answers = [(304, None, '"e1"', None)]
        data, state = eczoo.zoo_data()
        self.assertEqual(self.calls[-1], ('"e1"', "Sun, 15 Nov 2026 15:40:29 GMT"))   # a conditional request
        self.assertGreater(state["checked"], time.time() - 60)
        self.assertIn("css", data["db"]["objects"]["code"])

    def test_newer_export_replaces_the_cache(self):
        self.answers = [self.fresh()]
        eczoo.zoo_data()
        newer = fixture()
        newer["db"]["objects"]["code"]["css"]["name"] = "Renamed CSS code"
        self.answers = [(200, export_bytes(newer), '"e2"', "Mon, 16 Nov 2026 10:00:00 GMT")]
        data, state = eczoo.zoo_data(force=True)
        self.assertEqual((state["etag"], state["date"]), ('"e2"', "2026-11-16"))
        self.assertEqual(eczoo.zoo_data()[0]["db"]["objects"]["code"]["css"]["name"], "Renamed CSS code")

    def test_failed_refresh_keeps_the_previous_copy_and_waits_a_day(self):
        self.answers = [self.fresh()]
        eczoo.zoo_data()
        self.age(checked=time.time() - 8 * 86400)
        self.answers = [eczoo.Fail("cannot download it")]
        out, err = run(eczoo.zoo_data)
        self.assertIn("cannot download it; using the cached export of 2026-11-15", err)
        out, err = run(eczoo.zoo_data)                              # no new attempt within a day
        self.assertEqual(len(self.calls), 2)
        self.assertIn("the last update check failed: cannot download it", err)

    def test_invalid_features_do_not_replace_the_cache(self):
        self.answers = [self.fresh()]
        eczoo.zoo_data()
        path = eczoo.CACHE / "eczoodata.json"
        original = path.read_bytes()
        invalid = fixture()
        invalid["db"]["objects"]["code"]["css"]["features"] = ["unexpected shape"]
        self.answers = [self.fresh(export_bytes(invalid))]
        _, err = run(eczoo.zoo_data, True)
        self.assertIn("code 'css' in the zoo's export has an unexpected form", err)
        self.assertEqual(path.read_bytes(), original)

    def test_incompatible_schema_keeps_a_usable_cache(self):
        self.answers = [self.fresh()]
        eczoo.zoo_data()
        for malformed, message in (
                (lambda f: f["zooflm"]["snippets"][0].update(label=["old", "new"]), "snippets"),
                (lambda f: f["db"]["objects"]["codelist"]["mixed"]["codes"].update(
                    select=[{"manual_code_list": None}]), "malformed arguments for 'manual_code_list'"),
                (lambda f: f["db"]["objects"]["code"]["css"]["relations"]["parents"][0].update(
                    code_id={"id": "qubits"}), "parents of code")):
            with self.subTest(message=message):
                data = fixture()
                malformed(data)
                self.answers = [self.fresh(export_bytes(data))]
                _, err = run(eczoo.main, ["refresh"])
                self.assertIn(message, err)
                self.assertIn("using the cached export", err)
                self.assertIn("Qubit CSS code", run(eczoo.main, ["show", "css"])[0])

    def test_interrupted_cache_switch_preserves_the_active_export(self):
        self.answers = [self.fresh()]
        eczoo.zoo_data()
        self.age(checked=0)
        renamed = fixture()
        renamed["db"]["objects"]["code"]["css"]["name"] = "Renamed CSS code"
        self.answers = [self.fresh(export_bytes(renamed))]
        write = eczoo.write_atomic

        def interrupted(path, data):
            if path.name == "state.json":
                raise KeyboardInterrupt()
            write(path, data)

        with mock.patch.object(eczoo, "write_atomic", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                eczoo.zoo_data()
        self.answers = [eczoo.Fail("offline")]
        out, err = run(eczoo.main, ["show", "css"])
        self.assertIn("Qubit CSS code", out)
        self.assertIn("using the cached export", err)

    def test_no_cache_and_no_network(self):
        self.answers = [eczoo.Fail("cannot download it")]
        with self.assertRaises(eczoo.Fail) as e:
            eczoo.zoo_data()
        self.assertIn("no usable cached copy", str(e.exception))

    def test_bad_downloads_are_never_cached(self):
        dangling = fixture()
        dangling["db"]["objects"]["code"]["css"]["relations"]["parents"].append({"code_id": "nowhere"})
        small = fixture()
        small["db"]["objects"]["code"] = {"ecc": small["db"]["objects"]["code"]["ecc"]}
        shapes = [b"<!doctype html><title>Maintenance</title>", b"[1, 2]", json.dumps({"db": {}}).encode(),
                  export_bytes(dangling), json.dumps(small).encode(), b"\xff\xfe"]
        for raw, why in zip(shapes, ("did not answer with JSON", "not the zoo's JSON export", "not the zoo's JSON export",
                                     "malformed or unknown", "only 1 code objects", "did not answer with JSON")):
            self.answers = [self.fresh(raw)]
            with self.assertRaises(eczoo.Fail) as e:
                eczoo.zoo_data()
            self.assertIn(why, str(e.exception))
            self.assertFalse((eczoo.CACHE / "eczoodata.json").exists())

    def test_damaged_or_odd_cache_files_are_refetched(self):
        self.answers = [self.fresh()]
        eczoo.zoo_data()
        (eczoo.CACHE / "eczoodata.json").write_bytes(b'{"db": 1}')       # hash no longer matches
        self.answers = [self.fresh()]
        eczoo.zoo_data()
        self.assertEqual(self.calls[-1], (None, None))                    # unconditional: no usable copy
        for state in ("[1]", "not json", json.dumps({"sha256": 5}), json.dumps(dict(STATE, checked=10 ** 12))):
            (eczoo.CACHE / "state.json").write_text(state)
            self.answers = [self.fresh()]
            eczoo.zoo_data()
        self.assertEqual(len(self.calls), 6)

    def test_valid_json_of_the_wrong_shape_in_the_cache(self):
        raw = b'{"db": {"objects": []}, "zooflm": 3}'
        eczoo.CACHE.mkdir(parents=True)
        (eczoo.CACHE / "eczoodata.json").write_bytes(raw)
        (eczoo.CACHE / "state.json").write_text(json.dumps(dict(STATE, sha256=eczoo.hashlib.sha256(raw).hexdigest(),
                                                                checked=time.time())))
        self.answers = [self.fresh()]
        data, _ = eczoo.zoo_data()
        self.assertIn("css", data["db"]["objects"]["code"])

    def test_two_cold_runs_download_once(self):
        lock = threading.Lock()

        def slow(etag=None, modified=None, tries=3):
            with lock:
                self.calls.append(etag)
            time.sleep(0.3)
            return self.fresh()
        eczoo.download = slow
        threads = [threading.Thread(target=eczoo.zoo_data) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(self.calls), 1)


class FakeResponse(io.BytesIO):
    def __init__(self, body, headers):
        super().__init__(body)
        self.headers = headers


class Download(unittest.TestCase):
    """urllib.request.urlopen replaced by canned answers."""

    def answer(self, *answers):
        queue = list(answers)

        def urlopen(req, timeout=None):
            self.requests.append(dict(req.header_items()))
            a = queue.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        self.requests = []
        return mock.patch.object(eczoo.urllib.request, "urlopen", urlopen)

    @staticmethod
    def error(code, headers=None, body=b"busy"):
        return urllib.error.HTTPError(eczoo.URL, code, "x", headers or {}, io.BytesIO(body))

    def test_gzip_and_plain_bodies(self):
        raw = b'{"a": 1}'
        with self.answer(FakeResponse(gzip.compress(raw), {"Content-Encoding": "gzip", "ETag": "e"}),
                         FakeResponse(raw, {})):
            self.assertEqual(eczoo.download(), (200, raw, "e", None))
            self.assertEqual(eczoo.download()[1], raw)
        self.assertEqual(self.requests[0]["Accept-encoding"], "gzip")
        self.assertIn("eczoo-query", self.requests[0]["User-agent"])

    def test_conditional_request_and_304(self):
        with self.answer(self.error(304, {"ETag": "e2"})):
            self.assertEqual(eczoo.download("e1", "Sun, 15 Nov 2026 15:40:29 GMT"),
                             (304, None, "e2", "Sun, 15 Nov 2026 15:40:29 GMT"))
        self.assertEqual(self.requests[0]["If-none-match"], "e1")

    def test_retries_honour_retry_after(self):
        sleeps = []
        with mock.patch.object(eczoo.time, "sleep", sleeps.append):
            with self.answer(self.error(503, {"Retry-After": "5"}), FakeResponse(b"{}", {})):
                self.assertEqual(eczoo.download()[0], 200)
            self.assertEqual(sleeps, [5])
            with self.answer(self.error(429, {"Retry-After": "600"})):
                with self.assertRaises(eczoo.Fail) as e:
                    eczoo.download()
            self.assertIn("asks to wait 600 s", str(e.exception))
            with self.answer(self.error(404)):
                with self.assertRaises(eczoo.Fail) as e:
                    eczoo.download()
            self.assertIn("HTTP 404", str(e.exception))
            with self.answer(*[OSError("down")] * 3):
                with self.assertRaises(eczoo.Fail) as e:
                    eczoo.download()
            self.assertIn("cannot download", str(e.exception))
        self.assertEqual(len(sleeps), 3)

    def test_truncated_and_oversized_bodies(self):
        whole = gzip.compress(b'{"a": 1}' * 100)
        with mock.patch.object(eczoo.time, "sleep", lambda s: None):
            with self.answer(*[FakeResponse(whole[:-12], {"Content-Encoding": "gzip"}) for _ in range(3)]):
                with self.assertRaises(eczoo.Fail):
                    eczoo.download()
            with mock.patch.object(eczoo, "MAX_BYTES", 100):
                with self.answer(FakeResponse(b"x" * 200, {})):
                    with self.assertRaises(eczoo.Fail) as e:
                        eczoo.download()
                self.assertIn("larger than", str(e.exception))
            with self.answer(FakeResponse(b"{}", {"Content-Encoding": "br"})):
                with self.assertRaises(eczoo.Fail):
                    eczoo.download()
            with self.answer(*[http.client.IncompleteRead(b"{")] * 3):
                with self.assertRaises(eczoo.Fail):
                    eczoo.download()

    def test_retry_after_forms(self):
        self.assertEqual(eczoo.retry_after({"Retry-After": "7"}), 7)
        self.assertIsNone(eczoo.retry_after({}))
        self.assertIsNone(eczoo.retry_after({"Retry-After": "soon"}))
        self.assertEqual(eczoo.retry_after({"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}), 0)


class Commands(unittest.TestCase):
    def setUp(self):
        self.zoo = zoo()
        self.saved = eczoo.SHOW_CHARS, eczoo.RELATIONS_SHOWN, eczoo.SEARCH_SHOWN

    def tearDown(self):
        eczoo.SHOW_CHARS, eczoo.RELATIONS_SHOWN, eczoo.SEARCH_SHOWN = self.saved

    def test_show_whole_entry(self):
        out, _ = run(eczoo.cmd_show, self.zoo, ["css"], {})
        self.assertTrue(out.startswith("Qubit CSS code  [css]\nhttps://errorcorrectionzoo.org/c/css\nShort name: CSS\n"
                                       "Alternative names: Qubit Euclidean code\nPrimary hierarchy: Quantum Domain > "
                                       "Qubit Kingdom > Qubit code [qubits] > Qubit CSS code\n"
                                       "Physical space: qubits; logical space: qubits\nIntroduced in: [1, 2]\n"))
        # numbering follows the page: introduced, description, protection, features, ..., cousins, parents, children
        self.assertIn("[1, 3]", out)
        self.assertIn("\nProtection\n  Distance $d$ [5].\n", out)
        self.assertIn("\nRate\n  Rate one half.\n", out)
        self.assertIn("\nDecoding\n  - Syndrome decoding [6].\n  - Second decoder.\n", out)
        self.assertIn("\nCousins (1 listed on this page, 1 more that list it)\n"
                      "  - Low-density parity-check (LDPC) code [ldpc_c]: Classical cousins [7].\n"
                      "  - Hamiltonian-based code [hamiltonian]: Hamiltonian view.\n", out)
        self.assertIn("\nParents (2)\n  - Qubit code [qubits]\n  - Modular-qudit CSS code [qudit_css]: "
                      "Modular-qudit CSS codes for $q=2$.\n", out)
        self.assertIn("\nChildren (2)\n  - Kitaev surface code [surface]: Surface codes are CSS [8].\n"
                      "  - Qubit QLDPC code [qldpc]\n", out)
        self.assertIn("Member of code lists (4; 1 lists use rules this script cannot check, see the page)\n"
                      "  - Qubit CSS codes [list qubit_css]\n", out)
        self.assertIn("\nReferences\n  [1] A. R. Calderbank and P. W. Shor", out)
        self.assertIn("  [8] S paper\n", out)
        self.assertIn("Page contributors (edit log): Alice A., bob; last edit 2026-03-04\n", out)
        self.assertIn("Cite as: “Qubit CSS code”, The Error Correction Zoo (V. V. Albert & P. Faist, eds.), 2026. "
                      "https://errorcorrectionzoo.org/c/css, arXiv:2606.11484\n", out)
        self.assertIn("licensed CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/); keep this attribution", out)

    def test_show_sections_and_caps(self):
        out, _ = run(eczoo.cmd_show, self.zoo, ["css", "protection"], {})
        self.assertIn("\nProtection\n", out)
        self.assertNotIn("\nDescription\n", out)
        self.assertIn("References (those cited above: 3 of the page's 8)\n  [1] A. R.", out)   # introduced + protection
        self.assertIn("  [2] X paper\n  [5] Y paper\n", out)
        out, _ = run(eczoo.cmd_show, self.zoo, ["css", "references"], {})
        self.assertIn("\nReferences\n", out)
        self.assertIn("  [7] C paper", out)
        out, _ = run(eczoo.cmd_show, self.zoo, ["css", "magic"], {})
        self.assertIn("\nMagic\n  (not recorded in this export)\n", out)
        eczoo.SHOW_CHARS, eczoo.RELATIONS_SHOWN = 300, 1
        out, _ = run(eczoo.cmd_show, self.zoo, ["css"], {})
        self.assertIn("(Left out to keep this short: the rest of Description (13 of 15 lines); Protection (1 paragraph); "
                      "Rate (1 paragraph); Decoding (2 items); Notes (1 item); Parents (2); Children (2); Cousins (2); "
                      "Member of code lists (4). Print them with: eczoo.py show css description protection rate decoding "
                      "notes parents children cousins lists; --all prints everything.)", out)
        self.assertIn("References (those cited above: 3 of the page's 8)", out)   # the budget counts them too
        self.assertNotIn("A. Author", out)                                       # cited further down only
        eczoo.SHOW_CHARS = 10 ** 6
        out, _ = run(eczoo.cmd_show, self.zoo, ["css"], {})
        self.assertIn("  - Low-density parity-check (LDPC) code [ldpc_c]: Classical cousins [7].\n"
                      "  (1 more: eczoo.py show css cousins)\n", out)
        out, _ = run(eczoo.cmd_show, self.zoo, ["css", "relations"], {})
        self.assertIn("Hamiltonian view.", out)                     # named sections are printed in full
        with self.assertRaises(eczoo.Fail):
            eczoo.cmd_show(self.zoo, ["css", "pictures"], {})

    def test_search(self):
        out, _ = run(eczoo.cmd_search, self.zoo, ["ldpc"], {})
        # qldpc only by its text (a word must start with the term), css not through a link target
        self.assertTrue(out.startswith("3 codes match 'ldpc': 2 by name, broader families first, then 1 by text"))
        lines = [line.split()[0] for line in out.splitlines()[1:] if line and not line.startswith((" ", "("))]
        self.assertEqual(lines, ["galois_ldpc", "ldpc_c", "qldpc"])
        out, _ = run(eczoo.cmd_search, self.zoo, ["css"], {})
        self.assertEqual(out.splitlines()[1].split()[0], "css")      # an exact short name first
        out, _ = run(eczoo.cmd_search, self.zoo, ["toric"], {})
        self.assertIn("surface  Kitaev surface code  [also: Toric code]  (Qubit Kingdom)", out)
        out, _ = run(eczoo.cmd_search, self.zoo, ["surface"], {"--kingdom": "qubit"})
        self.assertNotIn("hamiltonian", out)
        out, _ = run(eczoo.cmd_search, self.zoo, ["surface"], {"--domain": "quantum"})
        self.assertIn("hamiltonian", out)
        out, _ = run(eczoo.cmd_search, self.zoo, ["code"], {"--in": "css"})
        ids = [line.split()[0] for line in out.splitlines()[1:] if line and not line.startswith((" ", "("))]
        self.assertEqual(sorted(ids), ["css", "galois_ldpc", "qldpc", "surface"])
        out, _ = run(eczoo.cmd_search, self.zoo, ["qwerty"], {})
        self.assertIn("No code has every word of 'qwerty'", out)
        eczoo.SEARCH_SHOWN = 1
        out, _ = run(eczoo.cmd_search, self.zoo, ["code"], {})
        self.assertIn("(first 1 of 13 shown; --all lists them", out)
        with self.assertRaises(eczoo.Fail):
            eczoo.cmd_search(self.zoo, ["code"], {"--kingdom": "binary", "--domain": "quantum"})

    def test_hierarchy_commands(self):
        out, _ = run(eczoo.cmd_ancestors, self.zoo, ["surface"], {})
        self.assertIn("descends from 5 codes, its generalizations, nearest first", out)
        self.assertIn("Parents:\n  css  Qubit CSS code  (Qubit Kingdom)\n2 levels up:\n", out)
        self.assertIn("  qudit_css  Modular-qudit CSS code  (Modular-qudit Kingdom)  parent of css\n", out)
        out, _ = run(eczoo.cmd_descendants, self.zoo, ["css"], {"--kingdom": "galois"})
        self.assertIn("3 codes descend from it (its special cases); 1 of them in the Galois-qudit Kingdom.", out)
        self.assertIn("2 levels down:\n  galois_ldpc  Galois $[[n,k]]$ LDPC code  (Galois-qudit Kingdom)  child of qldpc", out)
        out, _ = run(eczoo.cmd_descendants, self.zoo, ["css"], {"--depth": "1"})
        self.assertNotIn("galois_ldpc", out)
        for bad in ("0", "x", "١"):
            with self.assertRaises(eczoo.Fail):
                eczoo.cmd_descendants(self.zoo, ["css"], {"--depth": bad})


class Options(unittest.TestCase):
    def test_refusals_before_any_download(self):
        with mock.patch.object(eczoo, "zoo_data", side_effect=AssertionError("no download")):
            for argv in (["search", "x", "--depth", "2"], ["show", "x", "--kingdom", "qubit"], ["search", "x", "--in"],
                         ["search", "x", "--kingdom", "a", "--kingdom", "b"], ["version", "x"], ["refresh", "--all"],
                         ["show", "x", "--every"], ["search", "x", "--domain", ""]):
                with self.assertRaises(eczoo.Fail, msg=argv):
                    eczoo.main(argv)

    def test_usage(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(eczoo.main([]), 2)
            self.assertEqual(eczoo.main(["--help"]), 0)
        self.assertIn("eczoo.py show ID", out.getvalue())


if __name__ == "__main__":
    unittest.main()
