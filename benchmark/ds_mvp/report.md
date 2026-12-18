# StudyPath — ordered learning sequence and normalization v2

This evaluation compares the current planner on the unchanged catalog against the frozen results of the first graph + E5 MVP. The independent grades are joined by NFC course ID and SHA-256. Source judgments and relevance grades were used exclusively in evaluation; the normalization rules and ordering objectives use the course JSON, target competencies and source evidence.

## Reproduction

Run in the existing StudyPath environment with the pinned local E5-small model.

```bash
python benchmark/ds_mvp/audit_normalization.py --before benchmark/ds_mvp/normalization_before.json --publish-candidates
python benchmark/ds_mvp/run.py
python -m pytest -q
```

The published [normalization audit](normalization_audit.json) contains the frozen before statistics and per-skill results, current reviewed aliases and coverage rules with their source rationale, every raw required input ID and its lexical/E5 input-input candidates, every canonical requirement and its documented output candidates, and scoped curriculum coverage. The detailed before source comparison was executed before changing the rules; the frozen previous planner metrics are in [before-sequence-normalization.json](before-sequence-normalization.json), with the preceding [evaluation report](before-sequence-normalization-report.md). The [notebook](../../output/jupyter-notebook/student-roadmap.ipynb) re-runs the current planner and E5 model and displays the actual audit and sequence.

## 1. Normalization audit across all 199 JSONs

There are 192 usable structured records, 217 raw required skill identifiers and 526 original required-input occurrences. The catalog paths and source file bytes remain unchanged. The new normalization version is `ds-skills-v2`. Source labels, ID variants, confidence, evidence, importance and individual source levels remain visible. Aliases deduplicate equivalent input concepts; each requirement retains its greatest required level and the evidence of all source occurrences. A higher recommended level cannot promote a lower required level. Explicit coverage rules require all documented source outcomes and cap the target level at 2 or below. Only named cross-course rules combine sources, and the fact becomes available when all required courses have completed.

| Metric | Before | After | Change |
|---|---:|---:|---:|
| Raw required IDs | 217 | 217 | 0 |
| Canonical required IDs | 206 | 183 | −23 |
| Canonical requirements with a global provider at minimum required level | 93 | 111 | +18 |
| Canonical requirements without a global provider at minimum level | 113 | 72 | −41 |
| Raw input occurrences with a distinct documented provider at their required level | 353 / 526 | 414 / 526 | +61 |

The audit used actual local E5 embeddings for all 206 original canonical required skills, reran the analysis with the new 183 canonical skills and compared all 217 raw input IDs against other raw input names. It also used lexical similarity and inspected the original input and documented output labels, raw mentions, evidence and levels. The ruleset adds 17 reviewed alias groups and 52 reviewed directional conjunctions. Many candidates were deliberately left separate. The audit represents each unresolved candidate as a diagnostic suggestion with source evidence and similarity, never as automatic mastery.

### Examples of reviewed normalization

| Original IDs or concept | Canonical concept or direction | Evidence / limit |
|---|---|---|
| `algorithms_and_computation`, `algorithms_computation_methods`, `algorithms_and_computation_methods` | `algorithms_and_computation_methods` — Алгоритми та методи обчислень | AI methods lists the Ukrainian phrase explicitly; Computer Systems asks for basic numerical methods and analysis of algorithms. |
| `computer_networks_basics`, `computer_networking_basics`, `computer_networks_fundamentals` | `computer_networks_fundamentals` | Prerequisite sections explicitly name computer networks; the rule does not infer a full networking curriculum from one specific protocol. |
| `operating_systems_basics`, `operating_systems_fundamentals` | `operating_systems_fundamentals` | The requirements refer to operating systems. Architecture/process/memory/filesystem outcomes supply the documented level only. |
| `school_mathematics`, `high_school_mathematics`, `secondary_school_mathematics` | `school_mathematics` | Syllabi identify the school mathematics foundation. It remains external preparation unless the student supplies evidence. |
| `algorithms_complexity` | `algorithm_complexity_analysis` | Explicit time and space complexity requirement and documented Big-O outcome. |
| `algorithm_theory`, `algorithms_basics`, `algorithms_and_complexity_basics` | `algorithm_theory_basics` | The source requirements explicitly reference Theory of Algorithms; the coverage rule requires design/structures plus complexity. |
| `function_definition_and_calling` / `function_definition_and_calls` | `function_definition_and_calls` | Programming Part 1 lecture 6 documents definition, parameters and calls, required in Part 2. |
| `algorithms_and_data_structures` | Directional coverage from documented core algorithms and data structures | ІПІ ASD 1 requires arrays, searching, sorting, stack/queue/deque, linked lists and complexity together. Separate conjunctions cover ІПІ ASD 2, ОТ ASD 1 (cap 1), ОТ ASD 2 and 126 Theory of Algorithms. |
| `multivariable_calculus` | Differentiation + double/multiple integration | ІПІ and ОТ Mathematics Part 2 have specific documented combinations. |
| `numerical_methods` | Root-finding + numerical differential equation methods | 123 and 126 have the required documented combinations at different evidenced levels. |

Additional reviewed combinations address set theory, relational SQL, operating-system administration, virtual-machine management, derivative/gradient calculus, optimization and procedural programming. Numerical methods and general algorithm design remain distinct unless a conjunction establishes the required shared foundation. B1, B1+ and B2 language preparation, general and specialist computer architecture, and school preparation remain differentiated where the source scope differs. The audit lists all remaining IDs and possible lexical and semantic alternatives in [normalization_audit.json](normalization_audit.json).

### Specific AI prerequisite correction (121 ІПІ)

The AI methods source file names `algorithms_and_computation`, required level 2, with evidence «Пререквізити: базові знання з алгоритмів та методів обчислень». The displayed canonical Ukrainian label is **Алгоритми та методи обчислень**. The student's completed mandatory S1 course **Алгоритми та структури даних. Частина 1. Основи алгоритмізації** supplies three documented outcomes:

| Raw output | Level | Evidence |
|---|---:|---|
| `fundamental_algorithm_structures` | 3 | Lectures 3–5 and practical work 1–3, construction of linear, branching and cyclic algorithms. |
| `algorithm_complexity_analysis` | 2 | O-notation and complexity estimation applied to search, sorting and data structures. |
| `iterative_approximate_algorithms` | 2 | Lecture 7 and self-study topic 10, numerical methods and approximation error criteria. |

The conjunction yields `min(2, 3, 2, 2) = 2`. The current default plan places AI methods in S5, with a strict entry level of 2/4, conditional level of 2/4, and gap 0. The whole course is now ready. The 123 curriculum has a separately documented Algorithms and Methods of Computation S4 course; its conjunction is algorithm design, complexity, root finding and numerical linear systems. Its results can enter the 123 profile at the end of S4. The 121 profile receives its own documented S1 outcomes; it never pools the 123 curriculum.

### Global provider coverage versus academic scope

Global matching only establishes a possible source somewhere in the catalog. The following audit separately counts verified requirements of mandatory courses whose same-program prior mandatory outcomes suffice at course entry. It assumes already completed mandatory courses for this curricular comparison and excludes same-term and other-program sources, without assuming any electives.

| Programme | Verified mandatory requirements | Covered before entry | Remaining verified gaps |
|---|---:|---:|---:|
| 121 ІПІ | 83 | 47 | 36 |
| 121 ОТ | 74 | 51 | 23 |
| 123 | 66 | 35 | 31 |
| 126 F6.01 | 22 | 6 | 16 |
| 126 F6.02 | 18 | 4 | 14 |
| 126 F6.03 | 15 | 6 | 9 |

Those are different denominators from the 526 globally referenced input occurrences; sparse curriculum data and prior-school prerequisites contribute to the remaining gaps. For the actual seven planned elective routes, strict and conditional coverage are compared separately in section 3.

## 2. Learning sequence and academic placement

The fixed annual set remains capped at seven useful electives, with at most three in the autumn and four in the spring. The planner enumerates all permutations that have at least one chronological placement respecting availability, confirmed dates and fixed choices. A semester simulation is cached once per distinct legal placement; its frozen term-entry skill profile is shared by every order using that placement. The objective first preserves known requirements and minimizes unresolved entry gaps and late sources, then prefers documented provider-before-dependent order, missing foundations before specialization, pedagogical preferences, readiness and deterministic utility ordering. Both the original ranked order and optimized order refer to the same selected course IDs. `order_count` counts feasible learning orders, `split_count` is the internal number of academic simulations. They have separate meanings.

Default year 2 contains exactly two chosen courses. The feasible learning orders are Python → Applied ML and Applied ML → Python. The optimizer chooses Python as step 1 (S3) and Applied ML as step 2 (S4). The second step explicitly depends on the mandatory Theory of Probability course completing in S3, which supplies the required probability level 2. The chronology respects that source. Python is also a foundational learning preference. Assigning both courses to S3 leaves the probability gap unresolved; a pedagogical order inside that semester cannot create entry credit. Confirmed offerings and fixed choices can restrict the two possible orders to one. The 3-, 5-, and 7-free-course regression checks verify 6, 120 and 5,040 feasible orders respectively, subject to the 3/4 academic capacity. Ordered course steps have preceding step IDs, actual sources or pedagogical reasons, dates and explicitly identified independent same-semester peers.

## 3. Controlled comparison against the frozen prior MVP

Independent labels cover 193 assessed catalog records, including 70 relevant and 17 core Data Science records. Six unknown grades were excluded; all catalog SHA joins match. The grade fixture remained outside planning logic.

| Retrieval | Previous F1 | Current precision | Current recall | Current F1 | Current NDCG@20 | Current core |
|---|---:|---:|---:|---:|---:|---:|
| Dictionary | 0.7500 | 1.0000 | 0.6000 | 0.7500 | 0.9786 | 17 |
| Domain | 0.8571 | 0.9048 | 0.8143 | 0.8571 | 0.9993 | 17 |
| Graph | 0.8696 | 0.8611 | 0.8857 | 0.8732 | 0.8922 | 17 |
| Graph-only personalized | 0.8197 | 0.9333 | 0.8000 | 0.8615 | 0.8853 | 17 |
| Dense E5 | 0.5357 | 0.7143 | 0.4286 | 0.5357 | 0.6866 | 12 |
| Hybrid graph + dense | 0.8197 | 0.9333 | 0.8000 | 0.8615 | 0.9099 | 17 |

The hybrid gate admits 60 courses instead of 52 (+6 true positives, +2 false positives). The gain in recall from 0.7143 to 0.8000 raises F1 by 0.0419; precision declines from 0.9615 to 0.9333. The graph baseline still has the higher F1. The hybrid NDCG@20 remains 0.9099, and the same top-42 budget returns 39 relevant results. All 17 core judgments remain included. The evidence gate and normalization were adjusted by course evidence, not by the relevance grades.

### Actual annual routes on the seven catalog profiles

Same profiles and selection constraints as the frozen experiment: 121 ІПІ, 121 ОТ, 123, 126 F6.01 / F6.02 / F6.03, and 123 with manually reported Python and probability. All profiles start in S3. Graph baseline and graph optimized retain identical annual sets. All 42 current route runs pass sequence, year scope, capacity, and uniqueness checks.

| Method | Selected | Relevant | Core | Strict ready | Conditional ready | Needs preparation | Unknown | Scenario gaps | Strict gaps | Same-term suppliers | Later suppliers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Dictionary | 84 | 84 | 70 | 19 | 15 | 43 | 7 | 72 | 128 | 3 | 3 |
| Domain | 77 | 70 | 70 | 13 | 3 | 54 | 7 | 116 | 145 | 3 | 3 |
| Graph | 91 | 77 | 70 | 20 | 17 | 47 | 7 | 89 | 152 | 7 | 5 |
| Graph + exact order | 91 | 77 | 70 | 22 | 20 | 42 | 7 | 82 | 150 | 0 | 5 |
| Graph-only | 79 | 77 | 70 | 24 | 18 | 32 | 5 | 56 | 119 | 0 | 3 |
| Hybrid | 79 | 77 | 70 | 24 | 18 | 32 | 5 | 56 | 119 | 0 | 3 |

The hybrid retains 79 elective recommendations, 77 relevant and 70 core. Scenario gaps decrease from 93 to 56 (37 fewer); strict gaps decrease from 146 to 119 (27 fewer). Strict-ready courses increase from 20 to 24 and conditional-ready courses from 5 to 18. Unknown readiness decreases from 7 to 5. The same-term supplier conflict count remains zero. Mean strict target coverage rises from 10.5% to 11.9%; conditional forecast changes from 74.0% to 73.0%, and overlapping chosen outcome mentions increase from 16 to 20. The graph-only and hybrid route readiness metrics now match; their rank scores and retrieval NDCG continue to differ. The [full benchmark results](results.json) and notebook show each profile, order counts, coverage and omissions. The fixed-set optimizer and personalized plans retain the annual selection constraints and leave empty elective slots where useful.

### Remaining requirements across the seven hybrid routes

The 56 scenario gaps are unmet required-skill occurrences at course entry. They include discrete mathematics (12), linear algebra (9), higher mathematics (8), mathematical analysis (6), calculus/derivatives/gradients (6), fundamentals of mathematics (4), calculus/optimization (4), calculus (4) and probability theory (3). The 119 strict gaps additionally include 24 probability-and-statistics, 15 Python programming and 14 Python basics occurrences which may be supplied by projected coursework. Ten input-skill occurrences have unverified requirement evidence (five linear algebra and five calculus/optimization); their readiness remains unknown. Counts reflect individual program profiles and course entry dates. The full breakdown is recorded in `hybrid_remaining_gaps` in [results.json](results.json).

## 4. Local implementation and validation

The planner evaluates the real fixed annual order; assignments use the same formal start/end availability and projections. The local E5 model remains pinned to `c007d7ef6fd86656326059b28395a7a03a7c5846`. Native and the browser use the same 49 gap-query/course cosine table. The static index is bound to the catalog SHA, target version, model revision and normalization fingerprint; the diagnostic skill-neighbor table is likewise hash/version bound. The browser continues to calculate profiles, RRF, prerequisites, sequence and academic placement in its own worker. Native and browser UI display verified canonical labels, original aliases, documented source outcome levels and scoped preparation; semantic candidates require manual evidence review.

The local API and the actual static Pyodide worker were compared on the default 121 ІПІ profile, its Python-excluded alternative, 123, 126 F6.02, and the legacy web development and embedded directions. All six matched on selected courses and assigned semesters. The four Data Science cases also matched on order counts and steps, prerequisite levels and sources, preparation deadlines, projected profiles and rank positions. Across 88 matching utility and RRF scores the largest absolute difference was 2.22 × 10⁻¹⁶. The updated notebook ran all 16 code cells with no errors. The test suite passed all 37 tests. The desktop and 390-pixel mobile browser views were checked on the actual roadmap and AI source-evidence card. The mobile document had no horizontal overflow.
