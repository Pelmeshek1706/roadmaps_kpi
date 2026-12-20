# StudyPath architecture and planning algorithm

StudyPath converts a university course catalog and a student's academic history into an ordered learning roadmap with a feasible semester schedule. The Data Science direction uses an evidence-backed knowledge graph, multilingual E5 retrieval, personalized annual elective selection and exact learning-order optimization. Web Development and Embedded Development continue to use the established topic-based planner and interface.

The system has four execution surfaces. A local Python API serves the website, a static site runs Python inside a browser Web Worker, a Jupyter notebook calls the Data Science planner directly, and a private HTTP API integrates Data Science roadmaps into FICE Space. All four consume the same catalog and planning code. The implemented Data Science target is `data-science-v1` and the skill normalization version is `ds-skills-v2`.

## 1. System overview

The left side of the diagram contains the inputs and entry points. The entry points share a catalog and dispatch according to the requested direction.

```mermaid
flowchart LR
    Catalog["University course JSON"] --> Reader["Drive catalog reader and taxonomy"]
    Reader --> Graph["Data Science knowledge graph"]
    Reader --> Legacy["Established topic-based planner"]
    Graph --> DS["Data Science planner"]
    E5["Local E5 model or validated cosine index"] --> DS
    Student["Student profile and direction"] --> Web["Web interface"]
    Web --> API["Local HTTP API or browser Worker"]
    API --> Dispatch{"Direction"}
    Dispatch -->|Data Science| DS
    Dispatch -->|Web or Embedded| Legacy
    Student --> NB["Notebook"]
    NB --> DS
    FICE["FICE Space academic profile"] --> Private["Private integration API"]
    Private --> DS
    DS --> Result["Ordered steps, semesters, evidence and projections"]
    Legacy --> Result
    Result --> View["Roadmap, course cards and comparison views"]
    Result --> Projection["FICE Space route projection"]
    Projection --> FICEView["Native FICE Space roadmap"]
```

| Component | Responsibility and source |
| --- | --- |
| Catalog | Reads JSON files, identifies program scope and academic timing, validates course records. [drive_catalog.py](../src/roadmaps_mvp/drive_catalog.py), [models.py](../src/roadmaps_mvp/models.py), [validate.py](../src/roadmaps_mvp/validate.py) |
| Shared taxonomy and established planner | Resolves the existing vocabulary, prepares the catalog, matches topics, and computes routes for other directions. [normalize.py](../src/roadmaps_mvp/normalize.py), [drive_roadmap.py](../src/roadmaps_mvp/drive_roadmap.py), [drive_topics.py](../src/roadmaps_mvp/drive_topics.py) |
| Data Science knowledge graph | Creates typed nodes, evidence facts, canonical requirements, provider indexes and the target competency model. [graph.py](../src/roadmaps_mvp/ds_planner/graph.py), [skill_normalization.py](../src/roadmaps_mvp/ds_planner/skill_normalization.py) |
| Data Science retrieval and planner | Retrieves courses, calculates utility, selects each year's courses, searches learning orders and projects skills. [retrieval.py](../src/roadmaps_mvp/ds_planner/retrieval.py), [planner.py](../src/roadmaps_mvp/ds_planner/planner.py) |
| Web entry point and presentation | Validates requests, dispatches the planner, enriches responses with display information and renders the roadmap. [web_server.py](../src/roadmaps_mvp/web_server.py), [web_plan.py](../src/roadmaps_mvp/web_plan.py), [app.js](../src/roadmaps_mvp/roadmap_web/app.js) |
| FICE Space integration | Authenticates internal requests, publishes versioned catalog metadata, calls the shared planner and projects the result into a career-specific route with lazy details. [planner_api.py](../src/roadmaps_mvp/planner_api.py), [integration.py](../src/roadmaps_mvp/integration.py) |
| Static build and notebook | Packages the shared Python code for client-side execution and exposes the same planner for interactive investigation. [static_site.py](../src/roadmaps_mvp/static_site.py), [student-roadmap.ipynb](../output/jupyter-notebook/student-roadmap.ipynb) |

## 2. Source catalog and knowledge graph

### Catalog identity and evidence

The current catalog contains 199 JSON records, including 61 electives and 192 usable structured course profiles. `DriveCourse.id` is the Unicode NFC-normalized, case-preserving JSON path relative to `data_drive/`. This ID is the stable join key for courses, history, fixed choices, exclusions, offerings and evaluation. Skill IDs occupy a separate namespace and use the canonical skill vocabulary.

The directory structure determines a mandatory course's specialty, department, year and semester span. Elective folders determine year and elective group. The planner supports specialty `121` with IPI (`іпі`) and OT (`от`) departments, specialty `123`, and specialty `126` with `F6.01`, `F6.02` and `F6.03` curriculum variants. The default 126 variant is `F6.01`. An elective's confirmed offering is scoped to a specialty and optionally a department.

| JSON fields | Role in planning |
| --- | --- |
| `course_name`, `course_names.uk`, `course_names.en` | Source and localized display titles, also used in E5 course passages. |
| `input_skills_normalized` | Entry skills with `skill_id`, `skill_label`, `min_level_required`, `importance`, `source`, `confidence`, `raw_mentions` and `evidence`. |
| `output_skills_normalized` | Documented outcomes with `result_level` and the corresponding source, importance, confidence and evidence fields. |
| `domain_scores`, `topic_tags` and teaching keyword signals | Subject relevance and supporting retrieval signals. |
| `learning_outcomes`, `practical_components` | Documented teaching and practical work, also used for semantic retrieval. |
| `source_coverage`, `confidence` and `evidence` | Source quality and traceability. |

Input importance is required, recommended or optional. Output importance is core, secondary or incidental. The skill scale runs from 0 to 4, with 0 representing absence and 4 the highest documented level. The reader retains unresolved records, including unavailable or malformed profiles, alongside issue codes. They remain visible as catalog entries with limited evidence. See [Drive catalog reader](../src/roadmaps_mvp/drive_catalog.py) and [raw schema](../src/roadmaps_mvp/models.py).

### Graph and index construction

The graph is a typed, directed in-memory Python structure using `Node`, `Edge`, `Fact`, `SkillBank` and indexed dictionaries. The graph is rebuilt from the catalog when a new planner instance is initialized. Course passages and the optional cosine index use the same stable course IDs.

```mermaid
flowchart TD
    Files["Course JSON files and source evidence"] --> Parse["read_drive_catalog"]
    Parse --> Prepare["prepare_catalog: taxonomy, keywords, profiles"]
    Prepare --> Canon["Canonical skills and reviewed coverage rules"]
    Canon --> Graph["Typed KnowledgeGraph"]
    Graph --> Out["Evidence-backed output SkillBanks"]
    Graph --> Req["Canonical requirements"]
    Out --> Providers["Provider index by skill and required level"]
    Req --> Providers
    Graph --> Domains["Domain and topic scores"]
    Files --> Passages["Bilingual titles, outcomes and practical tasks"]
    Passages --> Embed["Pinned local E5 embeddings"]
    Target["Fixed target query texts"] --> Embed
    Embed --> Cosines["Query-by-course cosine index"]
    Graph --> Planner["Shared planning engine"]
    Providers --> Planner
    Domains --> Planner
    Cosines --> Planner
```

The following graph example shows the edge types and what their directions mean.

```mermaid
flowchart LR
    Goal["CareerGoal"] -->|TARGETS| Competency["Competency"]
    Competency -->|REQUIRES| SkillB["Skill B"]
    Provider["Provider course"] -->|TEACHES| SkillA["Skill A"]
    SkillA -->|COVERS| SkillB
    Consumer["Dependent course"] -->|REQUIRES| SkillB
    Provider -->|PREPARES_FOR| Consumer
    Provider -.->|PREFER_BEFORE| Consumer
    Consumer -->|BELONGS_TO| Domain["Domain"]
```

Edges preserve their relevant level, importance, confidence, weight, course ID, raw IDs, rule ID and evidence. A visual `COVERS` edge is one component of an explicit coverage rule. The rule evaluator checks all of its source skills before granting credit. `PREPARES_FOR` is derived from verified required inputs and output levels that meet them. Its global provider index is filtered by the student's program and actual course completion dates during planning. `PREFER_BEFORE` expresses documented foundational teaching before specialization as a pedagogical preference. See [KnowledgeGraph](../src/roadmaps_mvp/ds_planner/graph.py).

## 3. Skill normalization and prerequisite credit

### Canonical identity and directional coverage

`canonical()` normalizes spelling keys by trimming, lowercasing and converting spaces, hyphens and slashes into underscores. It applies the existing alias vocabulary and the versioned Data Science additions. Manual skill entry also uses the shared `SkillResolver` for exact labels and known aliases. An input synonym is accepted when the catalog evidence establishes the same concept. A more specific skill can cover a broader requirement through a directional rule with an explicit level cap.

```mermaid
flowchart TD
    Raw["Input or output skill: raw ID, label, level and evidence"] --> Key["Normalize key and apply reviewed aliases"]
    Key --> Canon["Canonical skill identity"]
    Canon --> Input["Group equivalent input requirements"]
    Canon --> Output["Check explicit, evidenced output"]
    Output --> Fact["Direct skill fact"]
    Fact --> Rule{"All sources of a reviewed coverage rule present?"}
    Rule -->|Yes| Scope{"Source scope permits combination?"}
    Rule -->|No| Keep["Retain direct facts and remaining gaps"]
    Scope -->|Yes| Derived["Derived fact with capped level and full provenance"]
    Scope -->|No| Keep
    Derived --> Bank["SkillBank with conditions and completion term"]
    Keep --> Bank
    Input --> Compare["Compare required level with entry SkillBank"]
    Bank --> Compare
    Compare --> Status["Readiness or preparation requirement"]
    Compare -.-> Review["Diagnostic semantic candidates for review"]
```

Equivalent requirements are grouped by canonical ID, taking the strongest importance and the greatest level within that importance. Original input records are retained, so a recommended level cannot promote a lower required level. A required input is verified when a source at the selected level and importance is explicit, has evidence and has confidence above low.

Direct output credit requires an explicit, evidenced, non-incidental outcome with positive level and acceptable course and outcome confidence. One explicit EDA artifact rule additionally recognizes documented exploratory analysis practice at a cap of 2 when supported by a documented preprocessing or visualization outcome.

For a multi-source coverage rule, the derived level is `min(rule.cap, source_1.level, ..., source_n.level)`. All named source facts must exist. The default scope requires evidence from a single course. Selected rules explicitly allow different completed courses to contribute; the derived fact appears at the latest source completion term. Multi-source rules exclude independent self-reports from these course combinations. Evidence, source course IDs, raw outcome IDs and their individual levels, rule IDs and all conditions remain attached to the derived `Fact`. The bank retains both strict and conditional alternatives and combines levels by maximum.

`ds-skills-v2` adds 17 reviewed equivalence groups and 52 reviewed directional rules to the existing vocabulary. The new rules cover cases such as algorithms and data structures, basic computation, network and operating-system foundations, calculus, set theory and SQL. See [skill normalization rules](../src/roadmaps_mvp/ds_planner/skill_normalization.py) and [SkillBank closure](../src/roadmaps_mvp/ds_planner/graph.py).

### Worked example: algorithms and methods of computation

The AI Methods and Technologies elective specifies `algorithms_and_computation` at level 2. The canonical ID is `algorithms_and_computation_methods`, shared with `algorithms_computation_methods`. The original evidence requests basic knowledge of algorithms and computational methods.

For a 121 IPI student starting S3, the completed S1 Algorithms and Data Structures, Part 1 course contributes the following outcomes.

| Raw outcome ID | Documented level |
| --- | ---: |
| `fundamental_algorithm_structures` | 3 |
| `algorithm_complexity_analysis` | 2 |
| `iterative_approximate_algorithms` | 2 |

The reviewed rule yields `min(2, 3, 2, 2) = 2`. The AI Methods elective in S5 therefore has strict and scenario entry levels of 2/4 for this requirement and a gap of zero. If the S1 course is reported unfinished, the source is removed and the requirement has a gap of 2. The 123 curriculum has its own S4 Algorithms and Methods of Computation course, with a different conjunction of documented outcomes. The resulting level is available after S4 for that curriculum.

Source records and regression evidence are available in [AI elective](<../data_drive/вибіркові/3 курс/3Ф/Методи та технології штучного інтелекту/Методи_та_технології_штучного_інтелекту.json>), [IPI S1 Algorithms and Data Structures](<../data_drive/121/іпі/1й курс/1 семестр/Алгоритми та структури даних/Алгоритми_та_структури_даних_частина_1.json>), [123 S4 Algorithms and Methods of Computation](<../data_drive/123/2й курс/2 семестр /Алгоритми та методи обчислень/Алгоритми_та_методи_обчислень.json>), and `test_ai_algorithms_canonical_and_scoped_source` in [test_ds_planner.py](../tests/test_ds_planner.py).

### Vocabulary audit and review workflow

The catalog-wide audit collects all required input IDs, raw labels and source evidence. It computes lexical similarity and actual E5 skill-to-skill nearest neighbors using documented outputs. A separate input-to-input comparison finds alternate prerequisite formulations even when normalized outcomes are absent. A maintainer reviews the candidate pairs, selects evidence-backed equivalences or directional coverage rules, and records the rationale in `skill_normalization.py`. Unreviewed semantic matches remain suggestions for inspection. The planner never assigns prerequisite credit from cosine similarity alone.

The full audit is saved in `benchmark/ds_mvp/normalization_audit.json`. A compact diagnostic candidate table is packaged with the application and displayed for unresolved requirements, including the candidate's source title, similarity and whether the skill appears in the student's entry profile. The table is accepted only when its catalog and normalization fingerprints match the running catalog and rules. See [audit script](../benchmark/ds_mvp/audit_normalization.py), [audit results](../benchmark/ds_mvp/normalization_audit.json) and [published candidate table](../src/roadmaps_mvp/ds_planner/normalization_candidates.json).

## 4. Student profile and Data Science target

The planning request establishes the selected program, starting academic year and semester, prior elective history, unfinished mandatory courses, reported skills, confirmed offerings, fixed choices and exclusions. Absolute semesters are numbered S1 through S8. The start term is `2 * (year - 1) + semester`, where the request's `semester` is 1 or 2 within the year.

The starting `SkillBank` consumes prior mandatory courses in the selected curriculum and reported completed electives from the proper year and term. Unfinished mandatory courses supply no outcomes. Recognized self-reported skills default to level 2, and the Python `PlanRequest.manual_levels` field accepts levels 1–4. Unknown manual skills and courses lacking usable profiles are reported separately. Explicit self-report is treated as an unconditional assumption in the starting profile and retains its separate source marker.

The fixed Data Science target uses required competencies, a choice of one specialization, and a desirable engineering competency. Each competency defines one or more acceptable tracks composed of canonical skills and levels. Alternatives are scoped to this target. For example, an alternative ML skill can count toward the ML competency without becoming a general prerequisite alias.

| Target competency | Required skill level | Priority |
| --- | ---: | ---: |
| Python and programming | 3 | 1.3 |
| Linear algebra | 2 | 1.0 |
| Calculus and optimization | 2 | 1.0 |
| Probability | 2 | 1.0 |
| Statistics and inference | 2 | 1.2 |
| SQL and data acquisition | 2 | 1.0 |
| Data preparation | 3 | 1.3 |
| Exploratory analysis and visualization | 3 | 1.2 |
| Classical machine learning | 3 | 1.3 |
| Model evaluation | 3 | 1.2 |
| Reproducible experiments | 2 | 1.0 |
| End-to-end data-science project | 2 | 1.0 |
| One specialization (DL, NLP, CV or forecasting) | 2 | 0.7 |
| Engineering application | 2 | 0.5 |

For current skill levels `L` and a target track `T` containing `(skill, required_level)` pairs, coverage is calculated as the average of `min(L[skill], required_level) / required_level` across the track. The competency coverage is the maximum across its alternative tracks. Total goal value `V` is the sum of each competency coverage multiplied by its priority. Missing target levels are `max(0, required_level - L[skill])`. The function `gaps()` lists the missing target levels and flags the best active track.

Target coverage measures progress toward the career goal. A course's mandatory entry requirements are evaluated independently using the evidence bank and its required levels. See [TARGET, coverage and gaps](../src/roadmaps_mvp/ds_planner/graph.py) and [profile construction](../src/roadmaps_mvp/ds_planner/planner.py).

## 5. Hybrid course retrieval and personalized utility

### Retrieval signals and eligibility

The retrieval stage scores the catalog, then repeats the ranking over candidates in each remaining academic year and at each new semester entry. The current student's scenario levels determine competency gains and active semantic gap queries.

```mermaid
flowchart TD
    Profile["Current skill levels"] --> Gaps["Target competency gaps"]
    Gaps --> G["Graph score and potential goal gain"]
    Gaps --> Q["Active weighted E5 gap queries"]
    Index["E5 course cosine table"] --> Dense["Dense ranking"]
    Q --> Dense
    Domain["Structured domain relevance"] --> Fusion["Reciprocal Rank Fusion"]
    G --> Fusion
    Dense --> Fusion
    Graph["Documented outcomes and prerequisite provider index"] --> Gate{"Evidence gate"}
    Domain --> Gate
    Gaps --> Gate
    Fusion --> Utility["Personalized candidate utility"]
    Gate -->|Eligible| Utility
    Gate -->|Ineligible| Reasons["Candidate exclusion explanation"]
    Topic["Teaching keyword relevance"] --> Utility
    Utility --> Selection["Annual marginal set selection"]
```

- **Domain score.** The maximum relevant `domain_scores` value is used, with full weight for core Data Science domains and a factor of 0.52 for related foundations. The topic dictionary separately uses structured teaching evidence and `TopicMatcher`.
- **Graph score.** For static domain value `D`, the historical graph score is `D + 0.5 * (1 - D) * support`. The support term accumulates relevant downstream courses whose verified hard prerequisites this provider supplies, discounting skills with many alternative providers. It equals `1 - exp(-0.6 * sum(weights))`, with the maximum weight per downstream course equal to its domain score divided by the square root of the number of providers for the prerequisite. Only downstream courses with domain score at least 0.5 contribute. Personalized retrieval adds `0.25 * min(1, marginal_goal_gain)` and caps the score at 1.
- **Dense E5 score.** `intfloat/multilingual-e5-small` is pinned to revision `c007d7ef6fd86656326059b28395a7a03a7c5846`. Course passages include bilingual titles, qualifying output skills, documented learning outcomes, implementation tasks and expected artifacts. E5 uses `passage:` and `query:` prefixes, a 512-token limit, attention-masked mean pooling and L2-normalized embeddings. For each missing skill in the best-scoring target tracks, its query weight is `competency_priority * (target_level - current_level) / target_level`. A course's dense score is the largest `(cosine - 0.75) * query_weight` over current gap queries. No dense channel is added when there are no active queries.
- **Rank fusion.** Graph, domain and available dense scores produce deterministic rankings with course-ID tie breaks. Reciprocal Rank Fusion is `RRF = sum(1 / (60 + rank))` across channels. The result carries each rank, contribution, winning semantic query and cosine, and the separate dictionary score.

The eligibility gate requires a usable raw course profile and documented output levels. It accepts at least one of the following evidence reasons.

1. A positive documented competency gain, accompanied by a domain or dictionary score of at least 0.15 or a named direct Data Science outcome such as data cleaning.
2. A verified provider for an unmet hard prerequisite of a downstream course with domain score at least 0.5.
3. Domain score at least 0.30 with teaching-field evidence of sufficient strength and documented outcomes.

These gates use graph and structured teaching evidence. Semantic retrieval influences rank and utility through RRF. At the annual stage, the unlock utility is further restricted to future candidates or mandatory courses available to the student's selected curriculum. See [retrieve and E5 implementation](../src/roadmaps_mvp/ds_planner/retrieval.py).

### Candidate utility

Each personalized candidate receives a weighted sum of five normalized factors. The score is recalculated against the union of skills already included in a candidate set, making redundant outcomes yield diminishing marginal benefit.

| Factor | Weight | Current calculation |
| --- | ---: | --- |
| Competency coverage | 0.35 | `min(1, marginal_goal_gain / 1.4)`. |
| Thematic relevance | 0.20 | Hybrid uses 60% of the maximum dictionary/domain score and 40% of `RRF * 61 / active_channel_count`. Graph-only uses the maximum of dictionary, domain and personalized graph score. |
| Unlocks | 0.20 | `min(1, distinct_scoped_future_courses_unlocked / 3)`. The current profile must lack the verified prerequisite. |
| Readiness | 0.15 | `max(0, 1 - (missing + 0.4 * (strict_missing - missing)) / max(1, hard_requirement_count))`. Unknown readiness receives 0. Annual selection uses the best candidate readiness across its available dates using mandatory-only projections. |
| Evidence quality | 0.10 | The current quality heuristic combines course extraction confidence and source coverage of syllabi, laboratory work, lectures and supporting materials. |

A candidate is useful when it passes the gate and improves the goal by more than 0.001, unlocks a scoped future course, or adds at least three new documented skills in a core domain with score at least 0.65. The personalized minimum marginal utility is 0.29. Missing input profiles are excluded from automatic selection. Fixed student choices are included when academically valid and retain their assessed readiness. See [utility and annual selection](../src/roadmaps_mvp/ds_planner/planner.py) and [evidence quality heuristic](../src/roadmaps_mvp/course_profiles.py).

## 6. Annual selection, learning order and academic placement

Data Science planning starts at the student's remaining semester of the current year, then moves forward one year at a time. Mandatory courses retain the dates in the curriculum. Elective slots allow up to three in autumn and up to four in spring, for at most seven per academic year. An elective is considered in its source catalog year. Confirmed offerings and fixed student choices constrain the dates. If a course has any official offering records, only the dates matching the student's program and department are considered. Duplicate electives, completed electives, explicitly excluded courses and unavailable dates are removed before selection.

```mermaid
flowchart TD
    Start["Starting SkillBank and request constraints"] --> Year["Next remaining academic year"]
    Year --> Available["Scoped electives, fixed choices and dates"]
    Year --> Mandatory["Simulate mandatory courses for date-specific readiness"]
    Available --> Retrieve["Retrieve and score eligible candidates"]
    Mandatory --> Beam["Beam search: choose up to seven useful electives"]
    Retrieve --> Beam
    Beam --> Fixed["Fixed annual course set"]
    Fixed --> Splits["Enumerate legal semester assignments"]
    Splits --> Sim["Simulate each unique assignment once"]
    Fixed --> Permutations["Enumerate feasible learning orders"]
    Sim --> Objective["Lexicographic assignment and order objective"]
    Permutations --> Objective
    Objective --> Steps["Chosen ordered steps and academic dates"]
    Steps --> Explain["Entry and exit profiles, candidate reviews, preparation"]
    Explain --> More{"More academic years?"}
    More -->|Yes| Year
    More -->|No| Final["Full remaining roadmap and final skill gaps"]
```

The algorithm separates set selection from order optimization.

1. **Select the annual set.** Beam search starts with the valid fixed choices, expands feasible sets one candidate at a time and retains up to 32 states per depth. Each added candidate contributes its recalculated utility minus the 0.29 minimum. States carry the union of selected documented outcome levels only for the marginal utility calculation. The best feasible state is returned. A year may contain fewer than seven electives or none. Mandatory courses occupy their own schedule.
2. **Enumerate orders of the selected set.** For `n` selected electives, the search considers the `n!` permutations that admit at least one chronological assignment. For a chosen permutation, the legal academic placements are possible cuts between the autumn and spring portions, checked against each course's dates and the 3/4 capacities. Every distinct placement is simulated once and cached for all orders that use it. A full seven-course freely movable set has at most `7! = 5,040` orders and `C(7,3) = 35` legal placements.
3. **Choose the winning order and assignment.** The objective first minimizes unknown elective entry requirements, total unmet hard requirements across scheduled courses and late or same-term providers for missing inputs. It then minimizes order inversions for verified missing prerequisites with selected providers, unmet foundations before specialization, and explicit pedagogical preferences. Remaining criteria are academic pedagogical timing, maximizing strict-ready electives and projected goal value, followed by utility ordering, chronological assignment and stable course IDs as deterministic tie breakers.
4. **Emit the roadmap and advance the profile.** The selected annual set stays fixed while its chronological order and dates are optimized. Each semester entry recalculates retrieval and candidate scores using its actual projected bank. The next annual selection uses the previous year's resulting profile.

`years[].order_count` counts feasible permutations. `split_count` records the separately enumerated academic assignments. `before_order` and `order` refer to the same set of course IDs. Fixed dates may make some permutations infeasible. Within a semester, independently teachable topics can proceed in parallel, and the ordered learning steps still express pedagogical progression. The next section explains when the corresponding outcomes enter the academic profile.

For baseline comparisons, the dictionary and domain methods use their fixed ranking, while `graph` and `graph_optimized` use the same fixed graph-score selection and threshold of 0.15. The exact optimizer is enabled for `graph_optimized`, `graph_only` and `hybrid_graph`. See [ordered_splits, order_for_year and select_annual](../src/roadmaps_mvp/ds_planner/planner.py).

### Worked example: Python before Applied Machine Learning

The default 121 IPI student starts in Year 2, S3 with no manual skills. In this example the planner chooses two electives, Fundamentals of Software Development in Python and Applied Machine Learning. There are exactly two possible learning orders, Python followed by ML or ML followed by Python. The selected order is Python in S3, then ML in S4.

The diagram distinguishes the learning steps, academic periods and the mandatory probability prerequisite. The probability course supplies a documented entry level of 2 at the end of S3.

```mermaid
flowchart LR
    subgraph S3["Semester 3"]
        Python["Step 1: Python elective"]
        Probability["Mandatory Probability Theory"]
    end
    End3["End of S3: update skill profiles"]
    subgraph S4["Semester 4"]
        ML["Step 2: Applied Machine Learning"]
    end
    subgraph S5["Semester 5"]
        Analysis["Data Analysis using Python"]
    end
    Python -->|Conditional Python outcomes| End3
    Probability -->|Probability foundation| End3
    End3 -->|Verified prerequisite level 2| ML
    Python -.->|Learning preference| ML
    End3 -->|Python basics after completion| Analysis
```

In S5, Data Analysis using Python has strict `python_basics = 0`, scenario `python_basics = 2` and a conditional source from the S3 Python elective. Excluding that elective triggers a complete recalculation. The S5 requirement then has current level 0 and gap 2, generating a preparation task due before S5. This scenario is covered by `test_python_exclusion_removes_conditional_dependency` and the learning-order tests in [test_ds_planner.py](../tests/test_ds_planner.py).

## 7. Skill projection, readiness and roadmap explanations

At the start of each semester the planner freezes the entry `SkillBank`. All mandatory and elective courses that start then are assessed against this same snapshot. A multi-semester mandatory course retains its original entry assessment and supplies its documented outcomes after its final semester. Courses finishing in the current semester contribute after every entry assessment has been computed.

```mermaid
sequenceDiagram
    participant B as SkillBank
    participant P as Semester planner
    participant C as Course cards
    B->>P: Freeze strict and scenario entry profiles
    loop Every course entering the semester
        P->>B: Find evidence for each required skill and level
        B-->>P: Support, gap and conditions
        P->>C: Record readiness and preparation deadline
    end
    loop Every course ending the semester
        P->>B: Add documented outcomes with completion conditions
    end
    P->>B: Close reviewed coverage rules
    B-->>P: Strict and scenario exit profiles
    P->>C: Attach before and after levels and provenance
    P->>P: Advance entry profile to next semester
```

Strict coverage includes unconditional facts from completed courses, recognized self-reports and future mandatory projections whose entry requirements carry no conditions. The scenario includes those facts and conditional projections. Every proposed elective adds a completion condition, and courses carry forward unresolved prerequisites and evidence-verification assumptions. Future readiness and strict projections represent the catalog-based planning model and still depend on successful actual study.

| Readiness | Meaning at course entry |
| --- | --- |
| `ready` | The required input evidence is verified and all required levels are supported without conditions. |
| `conditional` | All required levels can be supplied under recorded prior-course or other planning assumptions. |
| `preparation` | At least one required skill is below its needed level in the scenario. |
| `unknown` | A required input is unverified, the input profile is absent, course evidence is low-confidence, or entry readiness predates the planning window. |

Unknown readiness takes precedence over preparation and conditional states. Recommended and optional inputs are displayed alongside hard requirements. Preparation tasks identify a canonical skill, current and required levels, a concrete exercise or verification action, the dependent course and the deadline. A same-term or later provider may appear as supporting preparation information; it cannot satisfy the course's entry requirements. The suggested work is itself conditional and creates no automatic credit.

The Data Science response is structured so the web UI and notebook can trace the reasoning.

| Response field | Consumer-visible information |
| --- | --- |
| `profile`, `final` | Starting and final strict/scenario levels, sources, target coverage, gap rows and unresolved catalog or manual-skill entries. |
| `profile.preparation_before_start` | Tasks due before the first planned semester. |
| `terms[]` | Mandatory courses, ordered electives, frozen entry and exit profiles, candidate scores, preparation due before the next term and reasons for empty elective semesters. |
| `years[]` | Annual selected IDs, original and optimized orders, assignments, counts, objectives and candidate reviews. |
| `learning_step` and `years[].sequence` | Global and annual step number, previous step, semester, prerequisite sources, pedagogical relationships, parallel peers and placement reason. |
| Course `requirements`, `outcomes` | Required and reported levels, strict and conditional support, source IDs, evidence, coverage rules, raw outcome levels, and before/after projections. |
| `retrieval`, `annual_review`, `term_utility` | Graph, dictionary, domain, E5 and RRF information, eligibility reasons, utility weights and skill gain. |
| `excluded`, `course_graph` | Reasons for unavailable or excluded electives and evidence for inspecting unselected alternatives. |
| `mode`, `requested_mode`, `fallback_reason`, `semantic_source` | Effective retrieval mode and whether the local model or a precomputed semantic index is in use. |

The Ukrainian web interface presents year and semester maps, numbered learning steps, readiness and date certainty, and expandable explanatory course cards. Students can exclude and restore Data Science electives and the same request is recomputed with the updated constraint. The browser stores profile settings locally under `studyPath.profile.v2`. See [simulation and result construction](../src/roadmaps_mvp/ds_planner/planner.py), [web response](../src/roadmaps_mvp/web_plan.py) and [Data Science UI rendering](../src/roadmaps_mvp/roadmap_web/app.js).

## 8. Request and execution contracts

### Python and HTTP entry points

The public typed Python entry point accepts `KnowledgeGraph`, `PlanRequest` and an optional dense ranker.

```python
from pathlib import Path
from roadmaps_mvp.drive_catalog import read_drive_catalog
from roadmaps_mvp.drive_roadmap import prepare_catalog
from roadmaps_mvp.ds_planner import KnowledgeGraph, PlanRequest, load_dense, plan_data_science

catalog = prepare_catalog(read_drive_catalog(Path("data_drive")))
graph = KnowledgeGraph(catalog)
dense, error = load_dense(graph, Path(".studypath-cache/e5"))
plan = plan_data_science(graph, PlanRequest(), dense=dense, fallback_reason=error)
```

The web adapter accepts a strict `RoadmapRequest` via `POST /api/roadmap` or its browser equivalent. The default example is valid with the following JSON. The `department` value is the exact catalog key for IPI.

```json
{
  "specialty": "121",
  "department": "іпі",
  "year": 2,
  "semester": 1,
  "topic": "data-science",
  "manual_skills": [],
  "completed_by_term": {},
  "completed_electives": [],
  "unfinished": [],
  "choices": {},
  "excluded_electives": []
}
```

`curriculum_variant` is optional and relevant to specialty 126. History and choices use absolute semester keys mapped to lists of course IDs. The HTTP adapter accepts legacy, undated `completed_electives`, assigns feasible earlier dates and reports which dates were inferred. Confirmed offerings come from the server or build's `--schedule` JSON file and contain an elective ID, specialty, optional department and absolute semester. The local API caps request bodies at 32 KB and returns HTTP 400 for invalid profiles or planning constraints. A successful response is HTTP 200 with the result object. See [PlanRequest and PlanResult](../src/roadmaps_mvp/ds_planner/planner.py), [RoadmapRequest and dispatcher](../src/roadmaps_mvp/web_plan.py), and [HTTP handler](../src/roadmaps_mvp/web_server.py).

### Native API and static browser request flow

```mermaid
sequenceDiagram
    actor Student
    participant UI as JavaScript roadmap UI
    participant Native as Native HTTP handler
    participant Worker as Static Pyodide Worker
    participant Adapter as Shared web_plan dispatcher
    participant Engine as Shared Python planner
    Student->>UI: Select profile or change elective exclusion
    alt Native local site
        UI->>Native: POST /api/roadmap with JSON
        Native->>Adapter: Validated RoadmapRequest
    else Static site
        UI->>Worker: postMessage with request ID and profile
        Worker->>Worker: Load runtime and studypath.zip on first request
        Worker->>Adapter: Validate JSON in embedded Python
    end
    Adapter->>Engine: Dispatch by topic and calculate
    Engine-->>Adapter: Plan result or validation error
    alt Native local site
        Adapter-->>Native: Enriched result
        Native-->>UI: HTTP 200 JSON or HTTP 400 error
    else Static site
        Adapter-->>Worker: JSON result or error
        Worker-->>UI: postMessage with request ID
    end
    UI-->>Student: Render roadmap or localized error
```

Both web paths use `make_roadmap_response()`. The Data Science graph and semantic source are initialized lazily once per dispatcher instance and reused. The native dispatcher serializes Data Science requests with a lock, covering local model initialization and ranking. The browser worker initializes its embedded Python runtime and callable from the static bundle. When initialization fails, the worker clears its initialization promise so a subsequent request can retry. See [native client](../src/roadmaps_mvp/roadmap_web/roadmap-client.js), [worker client](../src/roadmaps_mvp/roadmap_web/roadmap-worker-client.js), [worker](../src/roadmaps_mvp/roadmap_web/roadmap-worker.js) and [web adapter](../src/roadmaps_mvp/web_plan.py).

### FICE Space integration API

FICE Space owns authentication, academic identity, official elective records, student preferences and the roadmap UI. Its backend provides the academic inputs to the private Python service. The pilot uses the existing Data Science roadmap card when available. It supports `121-ipi`, `121-ot`, `123`, `126-f601`, `126-f602` and `126-f603`. When a programme cannot be derived from a student's group, the student selects one. The guest roadmap uses an explicitly selected academic profile.

```mermaid
flowchart LR
    Academic["Group, curriculum and elective records"] --> Profile["FICE Space profile adapter"]
    Preferences["History corrections, skills and choices"] --> Profile
    Offerings["Confirmed semester offerings"] --> Profile
    Profile --> Request["Academic inputs and expected version"]
    Request --> API["Private StudyPath API"]
    Catalog["Catalog, graph and validated E5 index"] --> Planner["Shared Data Science planner"]
    API --> Planner
    Planner --> Full["Full curriculum calculation and skill evidence"]
    Full --> Projection["Career-specific route projection"]
    Projection --> Cache["FICE Space plan and course-detail cache"]
    Cache --> UI["Semester map, course cards, preparation and progress"]
```

| Endpoint | Contract |
| --- | --- |
| `GET /health` | Readiness, effective retrieval mode and version fingerprints. |
| `GET /v1/catalog` | Six programme identities, stable course IDs and short keys, localized titles, skills and target competencies. |
| `GET /v1/directions/data-science` | Data Science target and 14 competencies. |
| `POST /v1/data-science/plan` | Validated `RoadmapRequest` with per-request `offerings` and optional `expected_version`. Returns `summary`, `course_details` and `skill_sources`. |

The `/v1` endpoints require a service bearer token and send `Cache-Control: no-store`. The combined version incorporates algorithm, catalog, normalization, target and semantic-index fingerprints. A mismatched `expected_version` returns HTTP 409, invalid academic inputs return 422 and an occupied calculation slot returns 503. The backend can refresh the catalog and retry after a version mismatch. FICE Space handles user-specific storage, access and cached results.

The shared planner always runs on the applicable full curriculum. The integration derives the student-facing route after the calculation using `direction_courses()` and the following rules.

1. Retain all selected electives. For completed and mandatory academic subjects, include courses with documented outputs that contribute to one or more target competencies or have a strong Data Science domain score (`>= 0.5`) and documented outcomes.
2. Recursively include courses that supply verified required skills for these courses or selected electives, when the provider completes before the dependent course begins. Record `competencies`, `foundation` and `prerequisite_for` in `summary.course_relevance`.
3. Keep all completed academic courses as sources of starting skills. Credit the documented learning outcomes of prior courses directly, including previous electives taken as completed in the student's academic profile. A student can amend that history or report an unfinished course in FICE Space.
4. Include preparation only for a displayed route course with a verified requirement and a positive entry-level gap. Past deadlines before the planning window and uncertain inferred requirements are excluded from student preparation. The integration exposes the skill, required level, current level and deadline for grouping in the UI.
5. Provide `student_status` for course cards, the current and projected target coverage, course details and the supporting skill sources. FICE Space translates proficiency levels into Ukrainian descriptions and displays the starting knowledge and expected result of completing the route. The algorithm retains strict and scenario projections for calculation and diagnostics.

For example, the IPI S3 pilot shows Databases, Algorithm Design and Probability Theory among the mandatory courses. The full academic calculation also includes the other mandatory subjects. Their unrelated entry requirements are outside the displayed Data Science preparation. The Python elective's programming requirement is satisfied by documented outcomes from Fundamentals of Programming in the earlier semester.

See [IntegrationPlanner](../src/roadmaps_mvp/integration.py), [private HTTP API](../src/roadmaps_mvp/planner_api.py) and [integration tests](../tests/test_integration_api.py). The tests compare the selected electives, learning order and coverage with the shared planner for all six programmes and exercise the IPI route and actual prior-course credit.

## 9. Deployment and semantic artifacts

The native server is bound to the local loopback interface. The static host publishes HTML, JavaScript, the archived catalog and planner code, and the pinned Pyodide runtime. Student inputs and planning in static mode remain within the browser. The separate notebook executes Python in the selected local kernel.

For FICE Space, the [Dockerfile](../Dockerfile) packages the shared planner, JSON catalog and precomputed index in `integration/ds-e5-index.json`. It validates the index during the image build and runs the authenticated API on port 8765. The index is usable without the neural model at runtime. Regenerate it after catalog or normalization changes with `studypath-index` and verify it with `studypath-index --check`. The [planner CI](../.github/workflows/planner-ci.yml) checks the index, executes tests and builds the image.

```mermaid
flowchart TD
    Catalog["Catalog and reviewed normalization"] --> Build["static_site.py"]
    Model["Optional pinned local E5 model"] --> Index["Export ds-e5-index.json"]
    Index --> Build
    Build --> Host["Static file host: assets, runtime, studypath.zip"]
    subgraph Browser["Browser execution boundary"]
        UI["Roadmap UI and local profile"] <--> Worker["Web Worker and embedded Python"]
        Worker --> Graph["In-memory graph and local gap ranking"]
    end
    Host -->|Relative static asset requests| Worker
    Host --> UI
    Catalog --> Native["Native Python process"]
    Model --> Native
    Native <--> LocalUI["Local browser over loopback HTTP"]
    Catalog --> Notebook["Local Jupyter kernel"]
    Model --> Notebook
```

| Execution variant | Semantic source and fallback |
| --- | --- |
| Local API with model | Local E5 inference and cached embeddings. Its effective mode is `hybrid_graph`, with `semantic_source = local-model`. Missing dependencies, weights or model-loading errors select `graph_only` and report a reason. `--graph-only` explicitly selects graph-only mode. |
| Static site without optional model build | The shipped graph and Python planner calculate graph-only recommendations. The interface displays the effective mode. |
| Static site with `--with-e5` | Build-time native E5 inference exports actual cosine values for the fixed 49 target query strings and all catalog course passages. `CosineTable` evaluates the student's active weighted gap queries inside Pyodide and feeds the same RRF logic. Incompatible or missing indexes select graph-only mode. Explicit E5 build requests fail visibly if the model cannot be loaded. |
| Notebook | Direct local model or graph-only execution through the editable planner-mode setting, with evaluation and diagnostic comparisons. |

The E5 cache under `.studypath-cache/e5/` stores normalized embeddings in `.npy` files. Its keys include model identity and revision, preprocessing version, device, Torch version, text, and a course file SHA-256 for course embeddings. The runtime validates cached shape and finite values and writes new vectors atomically. The local model uses MPS when available and CPU otherwise. It loads from the local Hugging Face model cache by default. See [E5Retriever](../src/roadmaps_mvp/ds_planner/retrieval.py).

The static semantic index includes an index format version, ordered course IDs, ordered target query texts, target version and hash, catalog fingerprint, normalization version and hash, model revision, preprocessing version and a matrix SHA-256. The loader also validates the matrix shape, finite numeric values and cosine range. A mismatch prevents use of the index. The versioned diagnostic skill-neighbor table has its own catalog and normalization fingerprint checks. The static application bundles the Python modules and course JSON files, excludes the evaluation module from the planner bundle and verifies pinned runtime and Python dependency downloads. See [index metadata and loader](../src/roadmaps_mvp/ds_planner/retrieval.py), [normalization fingerprints](../src/roadmaps_mvp/ds_planner/skill_normalization.py) and [static builder](../src/roadmaps_mvp/static_site.py).

The repository's GitHub Pages workflow currently triggers on pushes to `new-look` or manual dispatch and runs the graph-compatible default static build. A local or manually built E5-enabled preview uses the `--with-e5` option. See [Pages workflow](../.github/workflows/studypath-pages.yml).

## 10. Catalog maintenance and reproducibility

Use the following workflow when adding a discipline, improving source evidence or changing reviewed rules.

1. Add or update the course JSON in the program, year, semester or elective-group folder. Preserve the course ID where possible. Record changed top-level fields in `modified.attributes` and supporting files, pages or sections in `modified.sources` when enriching from a syllabus. Local PDF source documents stay outside the Git-tracked JSON catalog convention. Supply actual input and output evidence, distinct levels and bilingual course titles.
2. Run the normalization audit against the updated catalog. Inspect newly missing requirements, input-to-input lexical and E5 candidates, available documented providers, source levels and program-scoped coverage. Evaluate uncertain pairs in the source materials.
3. Add a reviewed alias only where the concepts are equivalent, or add a directional coverage rule with all necessary source outcomes, level cap and explicitly selected source-combination scope. Record the evidence rationale. Update the normalization version when changing its compatibility contract. The fingerprint changes automatically when aliases or rules change.
4. Regenerate the diagnostic candidate table after editing the catalog or normalization. Re-run the independent benchmark and tests. Build a fresh static package so its catalog and E5 index fingerprints match. A previous bundle remains a snapshot of its original catalog and code.
5. Re-run the notebook and check an actual roadmap plus a course card in the native site and static browser build. Verify the absolute term, input levels and provider evidence for changed courses.

Run from the repository root with Python 3.11 or later.

```bash
python -m pip install -e '.[dev,hybrid,notebook]'
python -m ipykernel install --user --name studypath-ds --display-name "StudyPath DS"

python benchmark/ds_mvp/audit_normalization.py \
  --before benchmark/ds_mvp/normalization_before.json --publish-candidates
python benchmark/ds_mvp/run.py
python -m pytest -q

python -m roadmaps_mvp.web_server --port 8765
```

With a local copy of the pinned E5 model, the audit and benchmark run offline using real embeddings. On first setup, the notebook's `MODEL_OFFLINE = False` option enables the model download. A lexical-only audit is available via `--graph-only`, and the benchmark accepts `--graph-only --output /tmp/studypath-graph-only.json`. The executable notebook can run in that mode by setting `PLANNER_MODE = "graph_only"` and `COMPARE_METHODS = False`.

To reproduce the E5-enabled static preview in a separate, empty output folder, use a second terminal and start a static server after the build completes.

```bash
python -m roadmaps_mvp.static_site --with-e5 --output dist/ds-preview/studypath
python -m http.server 8778 --bind 127.0.0.1 --directory dist/ds-preview
```

Open the native site at [localhost:8765](http://127.0.0.1:8765/) or the static preview at [localhost:8778/studypath/](http://127.0.0.1:8778/studypath/). `--output` requires an empty directory. `--data-dir` and `--schedule` select alternate catalog and confirmed offering inputs. The build downloads and checks the pinned Pyodide runtime and dependencies.

### Locating a planning problem

| Symptom | First check and implementation owner |
| --- | --- |
| Course missing from the catalog | Inspect `DriveCourse.id`, `raw` and `issues` in the notebook's catalog audit. Confirm folder scope and `RawCourse` validation in [drive_catalog.py](../src/roadmaps_mvp/drive_catalog.py). |
| Expected prerequisite still missing | Inspect the canonical requirement, source records and raw levels, then its entry profile, actual completion term and coverage rule. Check [graph.py](../src/roadmaps_mvp/ds_planner/graph.py) and the [normalization audit](../benchmark/ds_mvp/normalization_audit.json). |
| Unexpected elective or term | Inspect `years[].candidates`, gate reason, `marginal_after_set`, available dates, the before/after order and `learning_step.dependencies`. Check [planner.py](../src/roadmaps_mvp/ds_planner/planner.py). |
| Semantic retrieval unavailable | Inspect `mode`, `semantic_source` and `fallback_reason`. Confirm weights exist locally or rebuild the static index with matching hashes. Check [retrieval.py](../src/roadmaps_mvp/ds_planner/retrieval.py). |
| Static preview fails to initialize | Confirm the relative runtime and bundle URLs work under `/studypath/`, then inspect the worker's error and bundle contents. Check [static_site.py](../src/roadmaps_mvp/static_site.py) and [roadmap-worker.js](../src/roadmaps_mvp/roadmap_web/roadmap-worker.js). |

## 11. Evaluation and known limitations

The independent reference fixture covers 199 catalog records. Of these, 193 have usable grades, 70 are relevant at grade 2 or above, and 17 are core at grade 3. Six unknown grades are excluded. The evaluator joins by NFC course ID and SHA-256 of the course file, reports mismatched or ungraded records, and keeps labels outside production planning. The comparison covers seven student profiles starting at S3 and six planning methods, for 42 routes. The profiles are 121 IPI, 121 OT, 123, the three 126 variants, and 123 with manually reported Python and probability.

| Measurement | Previous MVP | Current architecture |
| --- | ---: | ---: |
| Canonical required skill IDs | 206 | 183 |
| Canonical requirements with a global documented provider at minimum required level | 93 | 111 |
| Required input occurrences with a distinct documented provider at their required level | 353 / 526 | 414 / 526 |
| Canonical requirements without a provider at the minimum level | 113 | 72 |
| Hybrid retrieval F1 | 0.8197 | 0.8615 |
| Hybrid retrieval precision | 0.9615 | 0.9333 |
| Hybrid retrieval recall | 0.7143 | 0.8000 |
| Hybrid retrieval NDCG@20 | 0.9099 | 0.9099 |
| Hybrid elective recommendations / relevant / core | 79 / 77 / 70 | 79 / 77 / 70 |
| Strict-ready / conditional-ready elective recommendations | 20 / 5 | 24 / 18 |
| Scenario prerequisite gaps across seven profiles | 93 | 56 |
| Strict prerequisite gaps across seven profiles | 146 | 119 |
| Mean strict target coverage | 10.5% | 11.9% |
| Mean conditional target coverage | 74.0% | 73.0% |

The normalization audit's 414 of 526 provider occurrences measure global catalog coverage. They establish potential documented providers somewhere in the catalog. Actual timeline coverage requires the correct program, date and source completion. For example, before-entry mandatory curriculum coverage in the IPI audit is 47 of 83 verified requirements. The full audit includes the other curricula and the remaining unsatisfied requirements.

The current fixed graph retrieval baseline reaches F1 0.8732, above the hybrid score. The graph-only personalized and hybrid gates both admit 60 courses, with the same coverage and route readiness metrics across the seven profiles. Fusion changes rank scores and improves NDCG@20 from 0.8853 to 0.9099 relative to personalized graph-only. The main remaining scenario gaps involve discrete mathematics, linear algebra, higher mathematics and calculus. Conditional target coverage has declined by one percentage point and duplicate selected outcome mentions have increased from 16 to 20.

The current planner supports a fixed Data Science target and source-extracted skill levels. Catalog sparsity and differences in documented terminology limit coverage, while E5 retrieves related material and supplies diagnostic candidates. Elective set selection uses a bounded beam search, so exact optimality applies to order and placement within the chosen set. The test corpus and the seven sample profiles establish repeatable comparison evidence. Future grades, actual student proficiency and timetable conflicts beyond semester offerings remain outside the modeled inputs.

### Executed checks

The recorded validation run for this architecture passed all 37 tests. The notebook executed all 16 code cells using the local E5 model with no cell errors. The 42-route benchmark passed year scope, capacity, uniqueness and learning-order checks. An actual local HTTP API and static Pyodide Worker returned matching results for four Data Science cases (121 IPI default, Python excluded, 123 and 126 F6.02) and matching legacy course selections for Web and Embedded. Across 88 compared utility and RRF scores the largest absolute numerical difference was `2.22e-16`. The browser roadmap and evidence card were checked at desktop and 390-pixel mobile widths.

- [Data Science planner tests](../tests/test_ds_planner.py) cover exact order counts, confirmed dates, program boundaries, manual and prior skills, unfinished courses, compound rules, unknown profiles, same-term credit and exclusion replanning.
- [Web and E5 parity tests](../tests/test_web_ds.py) cover native dispatch, history, schedule and variants, optional local inference and shared precomputed retrieval. [Static bundle tests](../tests/test_static_site.py) cover packaging and round-trip execution. [Established planner tests](../tests/test_drive_learning_path.py) exercise the other directions.
- [FICE Space integration tests](../tests/test_integration_api.py) verify service authentication, versioning, parity with the shared planner across all six programme configurations, confirmed offerings, course relevance and preparation based on actual skill gaps.
- [Evaluation report](../benchmark/ds_mvp/report.md), [benchmark JSON](../benchmark/ds_mvp/results.json), [normalization audit](../benchmark/ds_mvp/normalization_audit.json) and [executed notebook](../output/jupyter-notebook/student-roadmap.ipynb) contain the measured results and evidence inspection details. Reproduction commands are in the previous section.
