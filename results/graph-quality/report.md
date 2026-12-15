# Automatic knowledge-graph quality audit

Audit date: 15 December 2026. [Machine-readable results](audit.json) · [Audit script](../../audit-graph.py)

## Conclusion

The frozen graph passes the structural checks, the checked identity links agree with archived evidence, and all **2,001 graph-relative question references** agree with an independent traversal implementation. Reconstruction reproduces all six generated input files byte for byte.

Source comparisons support **34,970 of 35,100 edges**, but this is **source agreement, not a factual-accuracy estimate**. There are **130 edges without a verified source triple**, two source-relative omissions, and unresolved provenance, typing and scope coverage. These are documented below; none is silently accepted as verified or deleted. The larger LLM benchmark has not been started and is not cleared by this report alone.

## Method and research basis

The construction follows a source-integration pipeline: documented Macedonian eligibility → frozen structured API responses → explicit mappings into entities and relationships → identifier-based integration → retained source assertions → quality evaluation. Wikidata supplies film statements and identities; MusicBrainz supplies artists, release groups, editions, recordings, works and specific roles. The inherited 363-node, 344-edge pilot is retained as structured seed data. Rebuilding that pilot from the archive does not itself re-extract or verify its original web-page facts.

Hofer et al., [Construction of Knowledge Graphs: Current State and Challenges](https://doi.org/10.3390/info15080509), Section 4.7, provides the quality dimensions and methods used to select these checks. The corresponding preprint has its quality discussion in [Section 3.6](https://arxiv.org/html/2302.11509v2). The construction mapping and quality assessment are documented applications of that literature, not a claim to reproduce a particular construction system.

Kontokostas et al., [Test-driven Evaluation of Linked Data Quality](https://doi.org/10.1145/2566486.2568002) ([open paper](https://archives.iw3c2.org/www2014/proceedings/proceedings/p747.pdf)), motivates explicit domain-specific tests and reporting their coverage. This audit adapts that approach to the existing JSON representation; it does not use RDFUnit, SPARQL, SHACL or a full ontology reasoner.

Domain rules distinguish [MusicBrainz entity kinds](https://musicbrainz.org/doc/MusicBrainz_Entity), [artist credits](https://musicbrainz.org/doc/Artist_Credits) and explicit roles, and preserve [Wikidata statement context](https://www.wikidata.org/wiki/Wikidata:Data_model). In particular, a general artist credit never establishes an explicit vocal or composer role. Source snapshot comparisons are performed independently of `build-graph.py`; the audit does not import the builder or accept its observed endpoint lists as semantic constraints.

## Scope and measurements

The input has **19,061 nodes, 35,100 edges, 57 relationship types, 1,081 source records** and 68,192 source assertions. Multiple assertions may support one edge. Counts below have different denominators and must not be added together as an overall quality score.

| Check | Examined | Result |
| --- | ---: | --- |
| Structural integrity | 19,061 nodes; 35,100 edges | No missing required node fields, dangling endpoints, undefined relations, missing assertions or missing source-record links. No duplicate edge IDs or triples. |
| Snapshot integrity | 1,081 source records | All referenced archive members exist. All 1,058 recorded source checksums match. The 23 legacy records have no historical checksum; their current archived bytes are hashed in the audit output. |
| Source triple and context agreement | 68,192 assertions | 67,848 fully match the checked source fields; 202 legacy triples match but their context is not fully checked; 126 HTML assertions are uncheckable by this script; 16 legacy JSON assertions have no match under the supported response-field rules. |
| Edge-level support | 35,100 edges | 34,970 have at least one verified triple; 34,949 have at least one fully verified triple/context assertion; 130 have neither. |
| Domain/range consistency | 35,100 edges, covering 57 predicates | 34,969 pairs pass independently specified endpoint-family rules; 131 lack sufficient source typing. No violations among evaluable pairs. |
| Explicit type retention | 3,917 nodes | No missing types within the checked MusicBrainz artist/work types and Wikidata human-type assertions. Other Wikidata subclasses are not exhaustively checked. |
| Identity integration | 71 merged artist identifiers; 122 mapping-table rows | All match explicit archived identifiers; no provider ID is assigned to multiple graph nodes. This does not independently verify the providers' real-world identity claims. |
| Source-relative mapping coverage | 34,972 comparable unique triples | 34,970 represented; two absent. Denominator includes only checked mapping types with both source identities already represented. |
| Domain eligibility and bounded connections | 19,061 nodes | 452 artist eligibility records and 737 film evidence rows match their archived evidence/query context. 18,114 nodes have a connection under the bounded audit rule; 947 remain unresolved. |
| Question reference integrity | 2,001 unique questions | No answer/proof mismatches, qualifier-sensitive references or stale graph hashes; all 101 insufficient-evidence cases are empty in the graph. |
| Split integrity | 101 / 300 / 1,600 questions | Exact membership matches the manifest; no repeated question IDs or shared starting identities between stages under the documented identity rule. |
| Reconstruction | Six generated input files | All are byte-identical after an isolated rebuild. Original input hashes are unchanged after auditing. |

The 16 unverified JSON assertions are legacy `released`/`has_edition` assertions. The checker requires explicit relationship fields in the cited response; it does not treat an artist-filtered request URL or matching titles alone as proof. Lack of a match is not a demonstrated contradiction. Some of those edges also have a separate, fully verified expanded-source assertion. `audit.json` identifies each edge, assertion index and source so these cases can be resolved precisely.

For context checking, nonempty qualifiers, ranks, references, relationship direction, dates, credit fields, attributes and track/medium metadata must match the source. Invented nonempty context also fails. Old pilot assertions are never upgraded to full-context verification merely because their triple matches.

## Coverage limits and descriptive findings

Source-relative completeness is restricted to the collected snapshots and checked mappings between represented identities. It is not completeness of all Macedonian media, every response field, or the live upstream databases. The two omitted triples are:

- `n19166` → `composed_by` → `n19164`: Sonata no. 11 in A major, K. 300i/331 “Alla Turca”: III. Rondo alla Turca. Allegretto → Wolfgang Amadeus Mozart.
- `n19166` → `mb:work:51975ed8-bbfa-486b-9f28-5947f4370299:backward` → `n19163`: Sonata no. 11 in A major, K. 300i/331 “Alla Turca”: III. Rondo alla Turca. Allegretto → Sonata for Piano no. 11 in A major, K. 300i/331 “Alla Turca”: III. Rondo alla Turca. Allegretto.

They concern an already represented Mozart work. They are not added automatically: the collector/builder's intended expansion boundary and the consequences for dataset versioning should be reviewed first.

The domain check starts with explicit country/language/credit evidence and follows a fixed sequence of eligible-media connections. It does not use unrestricted reachability or classify people by nationality. The 947 unresolved nodes can include valid legacy material and connections outside that sequence; they are not declared out of scope. Node IDs are recorded for follow-up.

Other descriptive findings:

- 200 primary types remain unspecified. Keeping an unknown type is preferable to inferring a person or musical role without source evidence.
- There are 203 weakly connected components and no isolated nodes. Separate film or music catalogues may legitimately be disconnected.
- General recording artist credits account for 10,612 edges. This is measured concentration, not by itself a defect.
- 693 nodes have a documented Macedonian label or alias in the checked language-tagged source fields. There are 2,441 Cyrillic primary labels, which is a script count, not a language-quality score. Legacy untagged text is not counted as documented Macedonian by this measure.
- 1,525 case-insensitive label/alias strings have multiple owners. Homonyms and distinct recordings with the same title are valid; these are search ambiguities, not automatic duplicate-entity detections.
- Source retrieval dates are 2026-12-05, 2026-12-08. There was no live refresh or availability request. Retrieval dates do not establish when a fact was last checked or whether it remains current.

## Consequences for benchmark questions

The independent evaluator starts from each stored formal query and enumerates complete paths, including reverse directions and intersections. It compares both answers and proofs with the saved reference, checks unqualified/non-deprecated evidence separately, and checks the graph hash. It does not reuse the generator's query function or consult model outputs.

Although all 2,001 references are internally correct:

- **42 questions** contain an accepted proof involving an edge without verified source support: 11 development and 31 held-out questions.
- **46 questions** contain a proof without full source/context verification: the same 11 development questions and 35 held-out questions in total.
- **72 questions** involve a start or proof node unresolved by the conservative scope rule: 18 development and 54 held-out questions. These groups overlap the preceding groups.

This does not mean all affected answers are wrong; some questions have alternative proofs. It means we cannot describe all accepted reference proofs as fully source-validated. Per-question identifiers and reasons are in `audit.json`. Automated quality checks inspected held-out reference integrity, but no model was run or tuned on held-out answers.

Missing evidence remains **missing in this frozen graph**, not false in the real world or absent from every source. A correct graph query does not establish that the Macedonian question wording expresses it perfectly. No automatic Macedonian fluency or wording-accuracy claim is made.

## What was actually tested

The full audit ran locally with Python and standard-library modules. Seven in-memory checks passed: a real credit passes; relabelling that credit as vocal fails; fabricated attributes fail; reversing the edge fails; two-hop traversal, intersection and empty retrieval return their expected results. These tiny diagnostic examples never enter the graph, question sets or benchmark results.

The rebuild ran `build-graph.py`, `build-questions.py` and `prepare-evaluation.py` inside a temporary directory using the frozen archive. All six generated files matched the published inputs byte for byte. This is a reproducibility check, not an independent semantic validator of those builders.

No model calls, GPU sessions, fresh source collection, graph corrections, question regeneration in the project folder, or larger benchmark runs were performed. No relationships were invented to fill gaps. The JSON audit records source checksums, input hashes and the exact audit-script hash.

## Reproduce and read the code

From the project folder:

```powershell
python audit-graph.py
```

With the existing Windows environment:

```powershell
.venv\Scripts\python.exe audit-graph.py
```

The script writes `results/graph-quality/audit.json`. Rerunning replaces this generated audit JSON, not the input datasets or this dated narrative report. No additional packages are needed.

The graph's `nodes` is an ID-to-record dictionary; `edges` is a list of relationship dictionaries. The audit first reads those structures and hashes the inputs. It then builds a dictionary of expected facts from archived source records, checks assertions and identities, applies endpoint rules, profiles scope/language/distributions, evaluates references and splits, and rebuilds in isolation. Its three helpers record source facts, check one assertion, and follow reference paths. There are no classes, model clients or audit frameworks.

## Follow-up before the larger benchmark

1. Resolve the 130 edges lacking source-triple verification and legacy context gaps. Add explicit parsers or source-level evidence where feasible; retain unresolved status where verification is unavailable. Hashing an old file alone does not validate its facts.
2. Review the two omitted source relationships and the 947 unresolved domain connections. Correct demonstrated construction mistakes in a new graph version rather than silently editing the frozen data. Unknown types and legitimate foreign collaborators should not be removed just to increase a pass rate.
3. Recheck affected answer sets/proofs and publish any changes to graph hashes, questions or split membership. Preserve current data and earlier model results. Quality-driven dataset fixes must be applied uniformly, independently of model performance.
4. Share these results and limitations with Martina and settle the remaining quality scope before proceeding to the 101-question iteration, 300-question fresh check and 1,600-question held-out evaluation.

These checks establish measured consistency, traceability and source fidelity within their coverage. They do not independently certify every real-world fact or replace human adjudication for claims that cannot be resolved automatically.
