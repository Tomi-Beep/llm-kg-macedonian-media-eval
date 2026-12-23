# Knowledge-graph quality report

**The full 2,000-question corpus remains the main benchmark.** It tests graph-relative answers. The first development iteration is complete; the final evaluation is pending. [Research update](../research-update.md)

## Construction and audit

The graph integrates Wikidata and MusicBrainz with Makfest and ZAMP records. Explicit identifiers connect sources; specific roles, types and statement context are retained. These are documented source assertions, without a guarantee that every upstream claim is correct.

The checks adapt quality dimensions from Hofer et al., [Construction of Knowledge Graphs: Current State and Challenges](https://doi.org/10.3390/info15080509), Section 4.7, and domain-specific testing from Kontokostas et al., [Test-driven Evaluation of Linked Data Quality](https://doi.org/10.1145/2566486.2568002). The audit reads archived evidence independently of the builder.

| Check | Result |
| --- | --- |
| Structure | 19,060 nodes, 35,102 edges, 57 predicates; no structural violations or duplicate triples. |
| Source fidelity | All 70,050 active assertions match checked source fields and applicable context. |
| Identity | 71 merged artist identifiers and 122 mapping rows agree with explicit source identifiers. |
| Domain connection | Every retained node has a connection under the documented bounded Macedonian eligibility rule. |
| Types | 35,101 edge endpoint checks pass; one is unresolved. 200 primary agent types remain unspecified. |
| Question references | All 2,001 references agree with independent traversal, including the extra diagnostic. |
| Question wording | Zero answerability-specific markers. All five missing-evidence templates have answerable counterparts. |
| Reconstruction | Six generated input files rebuild byte for byte. |

Two omitted work relationships and an explicit release credit were recovered. A source credit incorrectly naming a Wikimedia list article as a cast member was excluded while retaining its history. Unknown types were not guessed. Coverage is limited to collected sources and checked mappings, not all Macedonian media. [Complete audit](audit.json)

```powershell
python audit-graph.py
```

### External-source bonus check

Separate publications corroborate **850 of 7,599 distinct proof relationships**, completely covering every saved proof fact for **100 questions**. The other 6,749 relationships remain externally unconfirmed, with their original source evidence intact. This is a measure of additional checking coverage, not the dataset's accuracy rate. A second source for every fact is not a requirement of the main graph-navigation experiment.

Comparisons use film-archive role fields, AVIE credits, Deezer identifiers and IMDb research files. Matching checks identity and specific roles. MusicBrainz discovery responses never count as new evidence; 71 matching already-cited upstream cases are recorded separately. Missing credits, access failures and incomplete matches do not establish falsity. Undocumented shared origins and unchecked qualifiers remain limitations.

This optional bonus check is outside the main research evaluation. It preserves original IDs and splits, does not filter the corpus and is not used for main method selection or ranking. No human annotation or review queue is required. [Fact evidence and the 100 IDs](benchmark-verification.json) · [Film comparison outcomes](film-id-checks.json) · [External snapshots](../../data/benchmark-evidence.zip)

Optional collection and verification:

```powershell
python collect-evidence.py
python verify-film-ids.py
python verify-benchmark.py
```

The last command runs offline from published snapshots and comparison outcomes. Full webpage HTML and raw IMDb files stay in the ignored cache. Source checksums, role/identity diagnostics and byte-identical offline verification were checked. No model was called.

Information courtesy of IMDb (https://www.imdb.com). Used with permission.
