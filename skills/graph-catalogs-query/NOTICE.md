# Third-party material

`scripts/graphcat_index.json` is the upstream skill's bundled index of file
names, metadata and catalog descriptions. Sources include [Brendan McKay's
Combinatorial Data](https://users.cecs.anu.edu.au/~bdm/data/) and Gordon
Royle and Derek Holt, [Vertex-transitive Graphs On Fewer Than 48 Vertices,
version 1.0.0](https://doi.org/10.5281/zenodo.4010122).

The sources license McKay's own data and the Royle–Holt dataset under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The upstream
index compiled the file list, sizes and stated counts and supplied its own
descriptions. Check the source page for notices and terms of files credited
to other contributors. Graph data files are retrieved from their sources
when selected.

The offline tests in `scripts/test_graphcat.py` include McKay's `graph5.g6`
and the first graph from `5reg_12-20.pc`, encoded as test fixtures under
the same CC BY 4.0 terms.
