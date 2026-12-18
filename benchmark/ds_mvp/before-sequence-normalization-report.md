# StudyPath Data Science MVP — evaluation

## Reproduction

Run from the root of the checkout with Python 3.11+.

```bash
python -m pip install -e '.[dev,hybrid,notebook]'
python benchmark/ds_mvp/run.py
python -m pytest -q
```

The [new planner](../../src/roadmaps_mvp/ds_planner/) is an additive Python package. The [student notebook](../../output/jupyter-notebook/student-roadmap.ipynb) uses it by default and includes expandable evidence cards, a course graph, the E5 diagnostics, the planning scenario and the complete seven-profile comparison. This evaluation captures the planner-first experiment. The subsequent web integration uses this planner for Data Science, including the portable E5 cosine index in the browser.

The reference file is [reference.csv](reference.csv). It contains the earlier independent Data Science judgment for every catalog file, the corresponding SHA-256, the assessment rationale and judge confidence. A grade of 2 means substantive technical preparation for DS; 3 means direct substantial training in DS or one of its specializations. Grade 0–1 records are outside the relevant class. An absent grade is unknown. The reference is loaded exclusively by the evaluation module. Planner scoring, target construction and semester allocation do not read judgments.

The current catalog has 199 JSONs, 192 usable structured records and 61 electives (9 in year 2, 41 in year 3, 11 in year 4). The typed graph has 1,983 nodes and 4,284 edges, including curriculum, provider, directional and target relations. The NFC course ID and SHA-256 join found 193 assessed records, 6 unknown judgments, 0 changed files, 0 missing and 0 unmatched records. There are 70 relevant assessed courses, including 17 grade-3 core courses. The source rubric counts broad computing foundations as grade 2, including certain operating systems and parallel-computing courses. The target profile is intentionally narrower and prioritizes verified competencies in the fixed DS role.

The original supplied prototype was executed against its historical `2970d54` catalog snapshot and external study artifacts. [historical.json](historical.json) records the reproduced DS search and route summary. Its graph contained 1,560 raw skill IDs, 221 domains, 226 DS provider edges (214 distinct pairs). The historical F1 values are dictionary 0.7500, domain 0.8571 and graph 0.8696. Historical pedagogical ordering improved from 25/39 to 28/39 in the dictionary sequence and from 21/35 to 28/35 in the graph sequence. Those routes used the former planner and are a separate historical comparison. The current annual experiment enforces a 3+4 elective split and evaluates all methods with the same evidence and timing model.

## Current retrieval — 193 assessed records

All ranks cover the catalog. Dictionary, domain and graph use the historical cutoff 0.15. Domain weights direct topics at 1.0 and foundations at 0.52; graph adds one-step support from verified providers of required skills. Graph-only and hybrid admit courses through the documented-contribution gate. Dense selects the dictionary-sized top 42. Every method's NDCG@20 uses graded gains with averaged tied ranks. The equal-budget column counts relevant results in the top 42, without labels affecting the ranking.

| Method | Retrieved | TP | FP | FN | Core / 17 | Precision | Recall | F1 | NDCG@20 | Relevant @ 42 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Dictionary | 42 | 42 | 0 | 28 | 17 | 1.0000 | 0.6000 | 0.7500 | 0.9786 | 42 |
| Domain | 63 | 57 | 6 | 13 | 17 | 0.9048 | 0.8143 | 0.8571 | 0.9993 | 42 |
| Graph | 68 | 60 | 8 | 10 | 17 | 0.8824 | 0.8571 | 0.8696 | 0.8922 | 42 |
| Graph-only personalized retrieval | 52 | 50 | 2 | 20 | 17 | 0.9615 | 0.7143 | 0.8197 | 0.8853 | 42 |
| Dense E5 | 42 | 30 | 12 | 40 | 12 | 0.7143 | 0.4286 | 0.5357 | 0.6866 | 30 |
| Hybrid graph + dense + domain RRF | 52 | 50 | 2 | 20 | 17 | 0.9615 | 0.7143 | 0.8197 | 0.9099 | 39 |

The graph baseline reproduces the historical retrieval numbers. Hybrid improves NDCG@20 over that graph by 0.0177 and over personalized graph-only by 0.0246. Its F1 is lower by about 0.0499 than the graph baseline and its equal-budget recall is lower. The same evidence gate admits the same 52 courses for graph-only and hybrid. Dense affects rank and annual utility. The gate relies on documented teaching claims. Dense alone retrieved only 12 of 17 core records. The 20 hybrid omissions are all grade 2; examples include math analysis, discrete math, algorithms, Linux practice, parallel computing and digital signal/image processing. Several lack a documented outcome at a fixed target skill ID or strong, scoped prerequisite support. The two grade-1 false positives are the software-engineering requirements course and the introductory software development elective, where generic documented outcomes contribute to provider-related relevance. The full omitted IDs, false positives and core retention are in [results.json](results.json), with rationales in the reference fixture.

E5-small uses the pinned revision `c007d7ef6fd86656326059b28395a7a03a7c5846`, float32 masked mean pooling and L2-normalized embeddings of up to 512 tokens. Passages include bilingual titles, documented outcomes, implementation tasks and expected artifacts; queries are formed per unmet target skill and weighted by priority and remaining level. A max weighted cosine score (centered at 0.75) ranks courses across gap queries. RRF sums `1/(60+rank)` for available channels. The notebook's separate diagnostic skill-to-skill index returns actual source outcome labels and evidence for probable matches. Skill equivalence and prerequisite credit depend on exact documented IDs and reviewed directional rules.

## Current annual planning — seven student profiles

The seven profiles are 121 ІПІ, 121 ОТ, 123, 126 F6.01, 126 F6.02, 126 F6.03 and 123 with manually reported `python_basics` and `probability_theory`. Every profile starts in year 2, semester 3. Dictionary/domain/graph choose electives by their respective thresholded rank within the same year and slot limits. Graph optimized keeps the exact graph baseline sets and enumerates legal splits. Graph-only and hybrid personalize annual selection with the same beam width (32) and 35/20/20/15/10 utility. The initial year-precedence split is retained in each result for inspection.

| Method | Electives | Relevant ≥2 | Core | Strict ready | Conditional ready | Needs prep | Unknown | Scenario gaps | Strict gaps | Same-term suppliers | Later suppliers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Dictionary | 84 | 84 | 70 | 17 | 3 | 57 | 7 | 113 | 163 | 3 | 3 |
| Domain | 77 | 70 | 70 | 10 | 0 | 60 | 7 | 149 | 169 | 3 | 3 |
| Graph | 91 | 77 | 70 | 17 | 3 | 64 | 7 | 122 | 176 | 7 | 5 |
| Graph + fixed-set order | 91 | 77 | 70 | 18 | 7 | 59 | 7 | 115 | 175 | 0 | 5 |
| Graph-only | 79 | 77 | 70 | 20 | 5 | 47 | 7 | 89 | 142 | 0 | 3 |
| Hybrid | 79 | 77 | 70 | 20 | 5 | 47 | 7 | 93 | 146 | 0 | 3 |

Counts are aggregated across independent elective positions in the seven profiles. The mandatory plan is evaluated and projected separately. Strict readiness requires documented input coverage from starting skills and unconditioned mandatory projections. Conditional readiness requires completion of listed prior recommendations or other explicitly recorded assumptions. Preparation means at least one hard requirement remains uncovered in the conditional entry profile. Unknown includes missing or insufficiently supported prerequisite evidence. A same-term or later supplier means a candidate has a remaining hard gap with a provider scheduled in that term or later. These provider counts are diagnostic; no same-term outcomes were credited. The fixed-set optimizer improved gaps from 122 to 115 and removed the 7 same-term supplier conflicts while retaining the same selected courses. The personalized plans improved readiness and reduced the volume of selection. Hybrid has four more unresolved scenario gaps than graph-only, even though its retrieval NDCG is higher.

| Method | Mean strict target coverage | Mean conditional target coverage | Repeated skill mentions* | Foundations before specialization | Empty elective terms | Matched budget relevant / selected |
|---|---:|---:|---:|---:|---:|---:|
| Dictionary | 10.5% | 74.0% | 21 | 35/35 | 14 | 70/70 |
| Domain | 10.5% | 66.0% | 21 | 35/35 | 14 | 70/70 |
| Graph | 10.5% | 74.0% | 21 | 35/35 | 14 | 70/70 |
| Graph + fixed-set order | 10.5% | 74.0% | 21 | 35/35 | 9 | 70/70 |
| Graph-only | 10.5% | 74.0% | 21 | 32/32 | 9 | 70/70 |
| Hybrid | 10.5% | 74.0% | 16 | 28/28 | 9 | 70/70 |

*Repeated skill mentions count occurrences beyond the first in the union of each profile's chosen documented course outcomes. This measures overlapping catalog coverage by ID. The matched budget takes the smallest number of electives selected by any method in each profile/year and takes the corresponding number from every method's own pre-judgment rank. All methods retrieved 70/70 relevant in the shared route budget. All 42 runs passed year scope, term capacity and uniqueness checks.

The conditional DS goal score reaches roughly 74% across profiles, whereas the starting mean is 9.1% and strict forecast is 10.5%. The gap reflects conditional prerequisites and the completion of future electives. Conditional coverage forecasts outcomes under explicitly stated conditions. Every hybrid route omits two of the available grade-3 electives, including industrial robot information systems and either Methods and Systems of Artificial Intelligence or Computer Vision depending on the selected set. The robot information systems course is considered a DS specialization by the broad judge rubric; it competes with the fixed general DS target. The annual candidate cards show the actual ranking, evidence gate, marginal contribution and capacity reason for every candidate.

The target tracks credit documented alternatives for SQL, statistics, visualization, model evaluation and other competencies at their evidenced levels. Compound directional facts are capped at 2; they require documented source outcomes from the same course except the explicit cross-course rules for broader mathematics/statistics. The graph also records EDA practice conservatively from an explicit EDA artifact and supporting documented output. The catalog does not have a sufficiently explicit standalone end-to-end DS project outcome or generic reproducible experiment configuration; the specific RL reproducibility outcome is an alternative for the latter competency. The notebook displays these residual target gaps instead of inventing source outcomes.

## Example dependency and replan

Default 121 ІПІ, starting S3: Python software development is suggested in S3, Applied ML in S4 and Data Analysis using Python in S5. Data Analysis requires `python_basics` level 2. At entry, strict Python basics is 0 and conditional Python basics is 2 with provenance from the S3 Python course. The directional rule caps the level at 2, and the course completion condition is propagated. After excluding the S3 Python elective, the same later Data Analysis course remains in S5 with status preparation, `python_basics` gap 2 and deadline end of S4. The year-2 annual set is recomputed, leaving the vacant slot empty. The notebook's first-cell controls allow the same experiment for an explicit offering, prior history, manual skill or fixed choice.

## Runtime and compatibility

The model ran locally on Apple Silicon MPS using Torch 2.8.0 and Transformers 4.57.6. A cold vector run with the final preprocessing encoded 199 course passages in 3.98 seconds; the full cold retrieval run encoded 248 passage/query vectors, with model loading 2.23 seconds. The final warmed benchmark loaded the model in 1.65 seconds, reused 983 cached vectors and completed retrieval plus 42 roadmap plans in 33.95 seconds. All inference and student profile processing stayed local. The optional local embedding cache stores keys made from content, model revision, preparation configuration, device and Torch version; the declared local model fallback remains explicit in the plan result.

The existing notebook ran top to bottom on the registered `studypath-ds` kernel using the actual model, including skill-equivalence diagnostics and all seven profiles. The established native HTTP `POST /api/roadmap` returned 200 with six semesters and 34 course cards for an actual 123 Data Science request; the existing browser bundle round-trip test covers the shared legacy API path. The current tests also exercise course scope, history and unfinished courses, manual levels, offering precedence, fixed same-group selections, conditional replan, no same-term credit, unknown input, compound facts, deterministic selection, empty terms and hash-joined reference integrity.
