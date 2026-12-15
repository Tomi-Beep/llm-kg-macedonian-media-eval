# Knowledge-graph quality report

[Measured results](audit.json) · [Audit script](../../audit-graph.py) · [Research update](../research-update.md)

## Findings

The active graph contains **19,060 entities, 35,102 relationships and 57 relationship types**. All **70,050 active source assertions** match explicit fields and applicable context in their archived sources. All **2,001 question references** agree with an independent graph traversal, and all six generated dataset files rebuild byte for byte.

One source-level error was excluded: Wikidata credits a Wikimedia list article as a film cast member. The original edge, target record and reason remain in the graph's `excluded_assertions`, outside the usable `nodes` and `edges`. No benchmark question depends on that edge. This demonstrates why correct copying alone is insufficient.

These results establish consistency and traceability within the checks' coverage. **They are not a measurement of the factual accuracy of every relationship.** Unknown source types and unverified real-world claims remain explicit limitations. No larger model benchmark was run.

The external benchmark-fact checks below corroborate **850 of 7,599 distinct proof relationships**. They completely cover every saved proof fact for **100 questions**. The remaining facts retain an automatic unconfirmed status; no manual annotation or review queue is required.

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

## External checks of benchmark facts

[Fact and question results](benchmark-verification.json) · [Film identifier comparison](film-id-checks.json) · [External source snapshots](../../data/benchmark-evidence.zip)

The check inventories every distinct edge appearing in every accepted answer's saved proof paths across the 2,000 corpus questions and the supplementary diagnostic. It inspects the references for data quality, without using model outputs or changing the held-out question membership. The 7,599 edges cover 39 relationship types. The graph, questions, answers, proofs and evaluation splits are unchanged by this check.

| Measurement | Result |
| --- | ---: |
| Distinct benchmark proof relationships assessed | 7,599 |
| Relationships with qualifying external support | 850 |
| Relationships remaining unconfirmed | 6,749 |
| Relationships with a matching already-cited upstream source | 71 |
| Questions with every saved proof fact externally supported | 100 |
| Questions with at least one fully supported proof for every accepted answer | 105 |
| Answerable questions without complete coverage of all saved proof facts | 1,800 |
| Graph-relative insufficient-evidence questions | 101 |

Upstream matches can overlap the externally supported group when another source supplies qualifying evidence. They are not added to the support count as independent confirmations. A missing name, failed lookup, different title, incomplete listing or absent credit is not treated as proof that a graph fact is false. No contradiction is established merely from these failures to confirm.

### Sources and matching rules

- **BSF, the Slovenian film database, and Kino Tuškanac's film archive:** match the film title and release year, then a unique documented name alias inside an explicit cast, director or music-credit field. A director of photography is not accepted as the film director. Same-title films with different years are rejected.
- **Official film websites:** accept structured `Movie` metadata with matching title/year and explicit role fields. Pages without usable structured credits provide no confirmation.
- **AVIE's original release pages:** match the catalogue item, a credited artist, complete track count, track order, movement title and duration. Explicit piano credits can support an instrument relationship; generic artist lists cannot establish vocal credits. Album-wide production credits are considered only for matched tracks and the exact published role.
- **Deezer catalogue metadata:** identify recordings by ISRC plus title, or products by a unique collected UPC plus matching album title. Track containment additionally requires the complete track count, order, title and duration within two seconds. Generic artist metadata supports generic credits, not composer, vocal or instrument roles. Product/edition alignment is an explicit metadata mapping, not a claim that Deezer publishes MusicBrainz release-group identifiers.
- **IMDb's official research files:** compare unique title/person identifiers only after the title, release year and documented person-name alias also match. Credit categories distinguish actors, directors and composers. A missing principal credit does not refute a credit elsewhere. The comparison validated 174 film nodes and 582 person nodes; 1,173 proof edges had unambiguous candidate identifier pairs before those identity checks.

MusicBrainz lookup responses are used only to discover product identifiers, catalogue numbers and external links. They never count as new external evidence. The collector examines the full benchmark proof inventory rather than selecting questions based on model performance. Automatic source matching is deliberately limited to the declared formats and identity rules; source availability does not guarantee a usable match.

The independently maintained publications yield overlapping support as follows:

| External publication | Distinct supported relationships |
| --- | ---: |
| IMDb research datasets, after excluding known IMDb dependencies | 434 |
| Deezer | 344 |
| BSF | 78 |
| Kino Tuškanac | 30 |
| AVIE | 20 |

These rows overlap and must not be summed. Artist-published Bandcamp candidates returned access challenges and supplied no accepted evidence. No access challenge was bypassed or turned into a manual task. Other inaccessible, incomplete or unmatched sources likewise leave the affected facts unconfirmed.

### What external support establishes

The checks corroborate the **base relationship under the recorded identity rules**. They do not independently establish every attached date, qualifier, credit attribute or the quality of the Macedonian wording. In particular, a generic artist credit remains different from a specific performance role.

Known original source hosts and upstream reference URLs are checked before counting support. IMDb references are recognized through their domain, archived URLs and Wikidata's explicit IMDb source identifier. Those matches remain separate from new corroboration. **Undocumented shared origins cannot be ruled out automatically**, so the result is external corroboration with a stated dependency check, not proof of complete statistical source independence or universal factual accuracy.

The 100 fully covered question IDs are listed automatically in `benchmark-verification.json`. They preserve their original development/test assignments. The weaker count of 105 allows unconfirmed alternative proof paths and therefore does not replace the stricter list. No new question sampling or model tuning was performed.

The remaining 1,800 answerable questions remain usable as **graph-relative navigation questions**. They are not labelled independently fact-confirmed. The 101 negative cases concern absence in the supplied graph, which external sources cannot turn into a claim of real-world nonexistence. These are final automatic classifications, without a pending human-review step.

### Reproduce the external check

```powershell
python collect-evidence.py
python verify-film-ids.py
python verify-benchmark.py
```

The first two commands collect/check public reference data and reuse cached successful downloads. The last command runs offline from the published evidence snapshots and film-comparison outcomes. All three scripts use the standard library and imperative loops; they do not call a language model. Existing graph construction, navigation and scoring code are unchanged.

The public ZIP retains factual API records or extracted credit fields, source URLs, retrieval provenance and checksums. Full webpage HTML stays in the ignored local cache. IMDb's raw research files also remain in the ignored cache; only comparison outcomes, code and dataset fingerprints are published. Recomputing that comparison requires the locally cached files or a new download, whose version may differ. [IMDb dataset documentation](https://developer.imdb.com/non-commercial-datasets/)

Information courtesy of IMDb (https://www.imdb.com). Used with permission.

The source files and generated results were actually processed locally. All four IMDb file checksums matched their recorded values. Diagnostics checked role separation, incorrect film identity rejection and exclusion of known upstream matches. Offline verification regenerated the same output bytes. No larger benchmark or new model run was performed.

## Remaining uncertainty

**Two hundred primary agent types remain unspecified.** There are 174 MusicBrainz artists, 25 ZAMP credited-name records and one Wikidata entity in that group. Direct lookups returned 173 MusicBrainz artist records without a supplied type; one lookup remains unavailable with an HTTP 503 response. The additional Wikidata lookup did not supply a usable type. ZAMP credit names are not split into guessed people or groups.

One film-credit endpoint, Teuta Ajdini, remains untyped under the independently checked source rules. Its credit statement matches the source; the absent type is not treated as either a confirmed contradiction or a successful type check.

Some other source errors can remain undetected. Repeated agreement with one provider is not independent corroboration, and two providers can share an upstream source. The 62 cross-provider person-type agreements have narrow coverage. No overall factual-accuracy percentage, Macedonian-language quality score or claim of comprehensive domain coverage is supported by this audit.

Missing evidence means missing in this frozen graph. It does not mean that the requested fact is false or absent from all original sources. Likewise, correct formal references do not prove that every Macedonian question expresses its intended query perfectly. Claims of external factual confirmation are restricted automatically to the measured coverage above; unconfirmed cases do not become a manual-review requirement.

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

1. Keep the graph version, question cohort and automatic external-support classifications fixed. Report full-corpus graph navigation separately from claims supported by the externally corroborated subset.
2. Retain earlier model results with their original graph and input snapshots; they are not measurements of the corrected graph or this external-support subset.
3. When model evaluation is authorized, use the 101-question development iteration, then the 300-question fresh check. Freeze the setup before the 1,600-question held-out test. No manual fact-annotation stage is required by this workflow.

The larger benchmark remains unrun.
