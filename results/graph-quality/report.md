# Knowledge-graph quality report

[Measured results](audit.json) · [Audit script](../../audit-graph.py) · [Research update](../research-update.md)

## Findings

The active graph contains **19,060 entities, 35,102 relationships and 57 relationship types**. All **70,050 active source assertions** match explicit fields and applicable context in their archived sources. All **2,001 question references** agree with an independent graph traversal, and all six generated dataset files rebuild byte for byte.

One source-level error was excluded: Wikidata credits a Wikimedia list article as a film cast member. The original edge, target record and reason remain in the graph's `excluded_assertions`, outside the usable `nodes` and `edges`. No benchmark question depends on that edge. This demonstrates why correct copying alone is insufficient.

These results establish consistency and traceability within the checks' coverage. **They are not a measurement of the factual accuracy of every relationship.** Unknown source types and unverified real-world claims remain explicit limitations. No larger model benchmark was run.

## Method and research basis

Construction integrates structured Wikidata and MusicBrainz records, preserves specific roles and statement context, and merges identities only through explicit identifiers. The inherited pilot also includes Makfest winner cards and ZAMP domestic-work credits. Original responses and reconstruction inputs are retained in the [source archive](../../data/media-source-snapshots.zip).

Hofer et al., [Construction of Knowledge Graphs: Current State and Challenges](https://doi.org/10.3390/info15080509), Section 4.7, motivates the quality dimensions: correctness, consistency, completeness, provenance and related coverage limits. Kontokostas et al., [Test-driven Evaluation of Linked Data Quality](https://doi.org/10.1145/2566486.2568002) ([open paper](https://archives.iw3c2.org/www2014/proceedings/proceedings/p747.pdf)), motivates explicit domain-specific tests. The implementation applies these ideas to the project's JSON graph; it does not reproduce RDFUnit or claim full ontology reasoning.

The checker reads archived responses independently of the builder. It uses separate relationship mappings and endpoint rules, rather than importing the builder's functions or accepting its observed endpoint lists as constraints. A general [MusicBrainz artist credit](https://musicbrainz.org/doc/Artist_Credits) cannot establish a vocal, instrument or composer role. [Wikidata statement context](https://www.wikidata.org/wiki/Wikidata:Data_model) and MusicBrainz relationship attributes must agree with the source.

## Measurements

Counts have different denominators and are not combined into an overall quality score.

| Check | Examined | Result |
| --- | ---: | --- |
| Structure | 19,060 nodes; 35,102 edges | No missing endpoints, undefined relations, missing assertions, missing source links or duplicate edge IDs/triples. |
| Archive integrity | 1,269 source records | Every referenced member exists and every checksum matches. For 23 older records, the checksum establishes a baseline for the current archived bytes, not proof of the original download. |
| Source agreement | 70,050 active assertions | All match the source triple and applicable qualifiers, rank, references, relationship attributes, direction, dates or track/medium fields. All 35,102 edges have full support under these checks. |
| Legacy HTML credits | 49 rows | All 39 Makfest winner cards and 10 ZAMP domestic-work cards match their work and credit fields. A different winner from the same page fails the diagnostic check. |
| Source-relative mapping coverage | 35,102 comparable triples | All represented. This covers checked mappings between represented identities, not all available media or every API field. |
| Endpoint consistency | 35,102 edges | 35,101 pass independently specified source-type rules; one has insufficient source typing. No active edge violates the evaluated rules. |
| Identifier integration | 71 merged artist identifiers; 122 mapping rows | Explicit identifiers agree with archived evidence; no unsupported or ambiguous merge was found. This does not independently prove the providers' identity claims. |
| Cross-provider type agreement | 62 linked people | Wikidata and MusicBrainz both explicitly classify them as people; no conflicting explicit person type was found in the checked overlap. Provider independence is not established, and their individual credits are not thereby corroborated. |
| Domain connections | 19,060 nodes | Every node has a documented Macedonian connection under the bounded rule below. |
| Question references | 2,001 unique questions | No answer/proof mismatch, stale graph hash, qualifier-dependent reference or source-unverified proof. All 101 graph-relative missing-evidence cases remain empty. |
| Evaluation stages | 101 / 300 / 1,600 questions | Manifest membership matches; no repeated IDs or shared starting identities across stages under the documented identity rule. |
| Reconstruction | Six generated files | All byte-identical after rebuilding in an isolated folder. Auditing does not alter the input files. |

## Resolved construction and evidence gaps

- Added explicit parsers for the older webpage credits. Matching requires the credit field inside the same winner/work card; names appearing elsewhere on the page are insufficient.
- Restored source qualifiers, ranks, references and track/medium context to the pilot assertions where those fields were present in the archived response.
- Retrieved richer release and release-group responses. Sixteen old assertions whose responses lacked explicit relationship fields remain in `historical_assertions`; they are excluded from active evidence and replaced by supported assertions. No corresponding relationship was discarded merely because an old response was incomplete.
- Recovered two omitted relationships for an already represented Mozart work: its composer and arrangement connection. A third added edge records an explicit release artist credit. Existing edge IDs remain stable except for the excluded list-article credit.
- Excluded the film credit pointing to [Q2994394](https://www.wikidata.org/wiki/Q2994394), explicitly typed as a Wikimedia list article. The cited cast statement exists on [The Steppe](https://www.wikidata.org/wiki/Q3212969); source agreement did not make its target suitable as a cast member. No replacement actor was guessed.
- Recorded checksums for the older archived files and retained actual source retrieval information. Hash agreement protects reproducibility; it does not validate a claim's truth.

The question cohort is fixed in `question-membership.json` inside the source archive. `build-questions.py` recomputes answers and complete proof paths against the rebuilt graph rather than selecting a different sample after a graph correction. **All 2,000 question IDs, wording, queries, split assignments, accepted answers and proof paths remain unchanged.** Their graph hashes were updated. The extra diagnostic and the 101/300/1,600 evaluation-stage membership also remain unchanged.

## Macedonian connection rule

Eligibility starts from archived country, language and eligible-credit evidence, domestic ZAMP works and Makfest editions. The audit checks all 452 artist eligibility records and 737 film evidence rows against their source responses or query context. A release-country seed must have an explicit MK country and at most one release event; worldwide digital availability alone is insufficient.

Two individually specified documentary anchors resolve inherited cases:

- [Foltin's official biography](https://foltin.mk/about) identifies its Bitola origin. This supports the band's domestic connection, including the existing *Momoma* release group.
- [Ohrid Summer's programme](https://ohridskoleto.com.mk/en/events/petri-ceku-guitar-kosovo-croatia/) documents Petrit Çeku as a guest artist. His retained recordings therefore have a documented connection through their credited artist. This does **not** classify him as Macedonian or claim that the recordings were made in Macedonia.

Both pages are frozen, hashed and linked to the existing provider identities. Their specific source-to-entity mappings are declared in the collection script; the audit independently checks the expected page fields. This is a bounded pair of documentary checks, not a general automatic web-identity resolver.

The rule then follows verified media links between release groups, editions, recordings, works and work parts. Explicitly connected contributors, credited acts, co-artists, dedicatees and publishers may be terminal nodes. Their precise relationships remain intact; their other catalogues are not expanded simply because they share a collaborator. This resolves the earlier audit's 947 unresolved connections without asserting nationality or merging people by similar names.

## Remaining uncertainty

**Two hundred primary agent types remain unspecified.** There are 174 MusicBrainz artists, 25 ZAMP credited-name records and one Wikidata entity in that group. Direct lookups returned 173 MusicBrainz artist records without a supplied type; one lookup remains unavailable with an HTTP 503 response. The additional Wikidata lookup did not supply a usable type. ZAMP credit names are not split into guessed people or groups.

One film-credit endpoint, Teuta Ajdini, remains untyped under the independently checked source rules. Its credit statement matches the source; the absent type is not treated as either a confirmed contradiction or a successful type check.

Some other source errors can remain undetected. Repeated agreement with one provider is not independent corroboration, and two providers can share an upstream source. The 62 cross-provider person-type agreements have narrow coverage. No overall factual-accuracy percentage, Macedonian-language quality score or claim of comprehensive domain coverage is supported by this audit.

Missing evidence means missing in this frozen graph. It does not mean that the requested fact is false or absent from all original sources. Likewise, correct formal references do not prove that every Macedonian question expresses its intended query perfectly. These limitations require a separately scoped review if the research is to claim more than graph-relative navigation performance.

## Reproduce

Run from the project folder with ordinary Python and no additional audit packages:

```powershell
python audit-graph.py
```

The audit writes `results/graph-quality/audit.json`. It runs eight small checker diagnostics and reconstructs the graph, question references and evaluation subsets in a temporary folder. It makes no model calls and does not change the inputs.

To rebuild the published data from the frozen archive:

```powershell
python build-graph.py
python build-questions.py
python prepare-evaluation.py
```

These commands replace generated dataset files. `resolve-sources.py` is the separate network step used for the targeted source lookups and two documentary pages; it is unnecessary for an offline rebuild. The frozen archive includes the successful responses and the unresolved request.

## Next steps before model evaluation

1. Share the measured checks, excluded credit and remaining source limitations with Martina. Agree whether graph-relative navigation is the intended evaluation claim and whether any additional independent factual review is needed.
2. Keep the graph version and question cohort fixed for subsequent comparisons. Earlier model results retain their original graph and input snapshots; they are not measurements of this corrected graph.
3. When model evaluation is authorized, use the 101-question development iteration, then the 300-question fresh check. Freeze the setup before the 1,600-question held-out test.

The larger benchmark remains unrun.
