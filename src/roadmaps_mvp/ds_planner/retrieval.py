"""Local, cached skill-gap retrieval. Dense scores never grant skill credit."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter
from typing import Protocol

from .graph import (
    TARGET,
    TARGET_VERSION,
    KnowledgeGraph,
    Relation,
    canonical,
    coverage,
    goal_value,
)
from .skill_normalization import (
    NORMALIZATION_VERSION,
    catalog_fingerprint,
    normalization_fingerprint,
)

MODEL = "intfloat/multilingual-e5-small"
REVISION = "c007d7ef6fd86656326059b28395a7a03a7c5846"
PREPROCESSING = "v2-bilingual-title-outcomes-practice-512-fp32"


def merge_levels(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    return {**a, **{s: max(a.get(s, 0), level) for s, level in b.items()}}


def passage(row) -> str:
    if row.raw is None:
        return row.title
    raw = row.raw
    titles = raw.course_names
    parts = [row.title, titles.uk if titles else "", titles.en if titles else ""]
    verified = [
        s
        for s in raw.output_skills_normalized
        if s.source == "explicit" and s.confidence != "low" and s.evidence
    ]
    parts.extend(f"{s.skill_label} ({s.skill_id})" for s in verified)
    parts.extend(raw.practical_components.implementation_tasks)
    parts.extend(raw.practical_components.expected_artifacts)
    parts.extend(
        x for values in raw.learning_outcomes.model_dump().values() for x in values
    )
    parts.extend(f"{s.skill_label}: {s.evidence[0]}" for s in verified)
    return "\n".join(dict.fromkeys(filter(None, parts)))


INDEX_VERSION = 2
INDEX_FILENAME = "ds-e5-index.json"


def query_text(competency, skill: str, level: int) -> str:
    return f"query: Data Science training in {competency.title}: {skill.replace('_', ' ')} practical skill level {level}"


def target_query_texts() -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            query_text(c, s, l)
            for c in TARGET
            for s, l in sorted({item for track in c.tracks for item in track})
        )
    )


def gap_queries(bank: dict[str, int]) -> list[tuple[str, float]]:
    scores = coverage(bank)
    queries = []
    for c in TARGET:
        if scores[c.id] >= 1:
            continue
        best = max(
            sum(min(bank.get(s, 0), l) / l for s, l in t) / len(t) for t in c.tracks
        )
        alternatives = {
            item
            for t in c.tracks
            if sum(min(bank.get(s, 0), l) / l for s, l in t) / len(t) == best
            for item in t
        }
        for s, l in sorted(alternatives):
            if bank.get(s, 0) < l:
                queries.append(
                    (query_text(c, s, l), c.priority * (l - bank.get(s, 0)) / l)
                )
    return queries


def hash_json(value) -> str:
    return sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def index_metadata(graph: KnowledgeGraph) -> dict:
    ids = sorted(graph.records)
    return {
        "version": INDEX_VERSION,
        "target_version": TARGET_VERSION,
        "target_sha256": hash_json([asdict(c) for c in TARGET]),
        "catalog_sha256": catalog_fingerprint(graph.records),
        "normalization_version": NORMALIZATION_VERSION,
        "normalization_sha256": normalization_fingerprint(),
        "model": MODEL,
        "revision": REVISION,
        "preprocessing": PREPROCESSING,
        "course_ids": ids,
        "queries": list(target_query_texts()),
    }


class DenseRanker(Protocol):
    def rank(
        self, bank: dict[str, int]
    ) -> tuple[dict[str, float], dict[str, dict]]: ...


class CosineTable:
    """Fixed query/course cosine matrix; ranking remains dependent on the local profile."""

    def __init__(self, ids, queries, matrix):
        self.ids = tuple(ids)
        self.rows = dict(zip(queries, matrix))

    def rank(self, bank: dict[str, int]):
        active = gap_queries(bank)
        if not active:
            return {}, {}
        scores = [-float("inf")] * len(self.ids)
        traces = [None] * len(self.ids)
        for query, priority in active:
            for i, similarity in enumerate(self.rows[query]):
                weighted = (similarity - 0.75) * priority
                if weighted > scores[i]:
                    scores[i] = weighted
                    traces[i] = {"query": query, "similarity": similarity}
        return dict(zip(self.ids, scores)), dict(zip(self.ids, traces))

    @classmethod
    def load(cls, graph: KnowledgeGraph, path: Path):
        payload = json.loads(path.read_text(encoding="utf-8"))
        expected = index_metadata(graph)
        if any(payload.get(k) != v for k, v in expected.items()):
            raise ValueError(
                "Semantic index version, catalog, target or model mismatch"
            )
        matrix = payload.get("cosine")
        if (
            not isinstance(matrix, list)
            or len(matrix) != len(expected["queries"])
            or any(
                not isinstance(row, list)
                or len(row) != len(expected["course_ids"])
                or any(
                    type(v) not in (int, float) or not isfinite(v) or abs(v) > 1.00001
                    for v in row
                )
                for row in matrix
            )
            or payload.get("cosine_sha256") != hash_json(matrix)
        ):
            raise ValueError("Invalid semantic index matrix or checksum")
        return cls(expected["course_ids"], expected["queries"], matrix)


class E5Retriever:
    def __init__(
        self,
        graph: KnowledgeGraph,
        cache_dir: Path,
        device: str | None = None,
        offline: bool = True,
    ):
        import numpy as np
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.np, self.torch = np, torch
        self.device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ids = tuple(sorted(graph.records))
        self._rank_cache = {}
        self._cosines = None
        self._skill_index = None
        self.stats = dict(
            model=MODEL,
            revision=REVISION,
            device=self.device,
            hits=0,
            encoded=0,
            seconds=0.0,
            preprocessing=PREPROCESSING,
        )
        started = perf_counter()
        self.tokenizer = AutoTokenizer.from_pretrained(
            MODEL, revision=REVISION, local_files_only=offline
        )
        self.model = (
            AutoModel.from_pretrained(
                MODEL, revision=REVISION, local_files_only=offline, use_safetensors=True
            )
            .to(self.device)
            .eval()
        )
        self.stats["load_seconds"] = perf_counter() - started
        texts = ["passage: " + passage(graph.records[i]) for i in self.ids]
        keys = [
            sha256(graph.records[i].path.read_bytes()).hexdigest() for i in self.ids
        ]
        self.documents = self.encode(texts, keys)

    def encode(self, texts: list[str], source_hashes: list[str] | None = None):
        np, torch = self.np, self.torch
        started = perf_counter()
        files = [
            self.cache_dir
            / (
                sha256(
                    json.dumps(
                        [
                            MODEL,
                            REVISION,
                            PREPROCESSING,
                            self.device,
                            torch.__version__,
                            text,
                            hash_,
                        ],
                        ensure_ascii=False,
                    ).encode()
                ).hexdigest()
                + ".npy"
            )
            for text, hash_ in zip(texts, source_hashes or [""] * len(texts))
        ]
        results = [None] * len(texts)
        missing = []
        for i, path in enumerate(files):
            try:
                vector = np.load(path, allow_pickle=False)
                if (
                    vector.shape != (self.model.config.hidden_size,)
                    or not np.isfinite(vector).all()
                ):
                    raise ValueError("invalid embedding")
                results[i] = vector
                self.stats["hits"] += 1
            except (OSError, ValueError):
                missing.append(i)
        for start in range(0, len(missing), 16):
            indices = missing[start : start + 16]
            tokens = self.tokenizer(
                [texts[i] for i in indices],
                max_length=512,
                padding=True,
                truncation=True,
                return_tensors="pt",
            ).to(self.device)
            with torch.inference_mode():
                hidden = self.model(**tokens).last_hidden_state
                mask = tokens.attention_mask.unsqueeze(-1).to(hidden.dtype)
                pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
                vectors = (
                    torch.nn.functional.normalize(pooled, p=2, dim=1)
                    .float()
                    .cpu()
                    .numpy()
                )
            for i, vector in zip(indices, vectors):
                results[i] = vector
                with NamedTemporaryFile(
                    dir=self.cache_dir, suffix=".npy", delete=False
                ) as handle:
                    np.save(handle, vector, allow_pickle=False)
                    temp = Path(handle.name)
                temp.replace(files[i])
            self.stats["encoded"] += len(indices)
        self.stats["seconds"] += perf_counter() - started
        return (
            np.stack(results)
            if results
            else np.empty((0, self.model.config.hidden_size))
        )

    def cosine_table(self) -> CosineTable:
        if self._cosines is None:
            queries = target_query_texts()
            matrix = (self.encode(list(queries)) @ self.documents.T).tolist()
            self._cosines = CosineTable(self.ids, queries, matrix)
        return self._cosines

    def rank(self, bank: dict[str, int]):
        signature = tuple(
            (s, bank.get(s, 0))
            for s in sorted({s for c in TARGET for t in c.tracks for s, _ in t})
        )
        if signature not in self._rank_cache:
            self._rank_cache[signature] = self.cosine_table().rank(bank)
        return self._rank_cache[signature]

    def export_index(self, graph: KnowledgeGraph) -> bytes:
        metadata = index_metadata(graph)
        table = self.cosine_table()
        if tuple(metadata["course_ids"]) != table.ids:
            raise ValueError("Semantic model catalog mismatch")
        matrix = [table.rows[q] for q in metadata["queries"]]
        payload = {**metadata, "cosine": matrix, "cosine_sha256": hash_json(matrix)}
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()

    def nearest(self, query: str, limit: int = 10) -> list[tuple[str, float]]:
        values = (self.encode(["query: " + query]) @ self.documents.T)[0]
        return sorted(zip(self.ids, map(float, values)), key=lambda x: (-x[1], x[0]))[
            :limit
        ]

    def skill_neighbors(
        self, graph: KnowledgeGraph, required_skill: str, limit: int = 8
    ) -> list[dict]:
        """Diagnostic skill-to-skill candidates, with direct outcome evidence for review."""
        if self._skill_index is None:
            evidence = {}
            raw_labels = {
                (i, s.skill_id): s.skill_label
                for i, row in graph.records.items()
                if row.raw
                for s in row.raw.output_skills_normalized
            }
            for edge in graph.edges:
                if (
                    edge.relation != Relation.TEACHES
                    or edge.source_kind != "explicit"
                    or edge.confidence == "low"
                    or not edge.evidence
                ):
                    continue
                if edge.target.id not in graph.levels[edge.course_id]:
                    continue
                evidence.setdefault(edge.target.id, []).append(edge)
            ids = sorted(evidence)
            texts = []
            for i in ids:
                sample = evidence[i][:2]
                labels = [
                    raw_labels.get(
                        (e.course_id, raw), graph.catalog.resolver.canonical_label(raw)
                    )
                    for e in sample
                    for raw in e.raw_ids
                ]
                texts.append(
                    "passage: "
                    + i.replace("_", " ")
                    + "; "
                    + "; ".join(dict.fromkeys(labels))
                    + ". "
                    + " ".join(e.evidence[0] for e in sample)
                )
            vectors = self.encode(texts)
            self._skill_index = (ids, evidence, vectors, raw_labels)
        ids, evidence, vectors, raw_labels = self._skill_index
        query = required_skill.replace("_", " ")
        values = (self.encode(["query: skill " + query]) @ vectors.T)[0]
        ranking = sorted(zip(ids, map(float, values)), key=lambda x: (-x[1], x[0]))
        return [
            dict(
                skill_id=i,
                similarity=similarity,
                raw_ids=evidence[i][0].raw_ids,
                source_label=raw_labels.get(
                    (evidence[i][0].course_id, evidence[i][0].raw_ids[0]),
                    graph.catalog.resolver.canonical_label(evidence[i][0].raw_ids[0]),
                ),
                source_course=evidence[i][0].course_id,
                source_title=graph.records[evidence[i][0].course_id].title,
                evidence=evidence[i][0].evidence,
                level=evidence[i][0].level,
            )
            for i, similarity in ranking
            if i != canonical(required_skill)
        ][:limit]


@dataclass(frozen=True)
class Retrieval:
    course_id: str
    graph: float
    domain: float
    dictionary: float
    dense: float | None
    rrf: float
    ranks: dict[str, int]
    contributions: dict[str, float]
    semantic: dict | None
    eligible: bool
    gate_reason: str


def retrieve(
    graph: KnowledgeGraph,
    bank: dict[str, int],
    dense: DenseRanker | None,
    allowed: set[str] | None = None,
) -> dict[str, Retrieval]:
    ids = sorted(allowed if allowed is not None else graph.records)
    value = goal_value(bank)
    gain = {i: goal_value(merge_levels(bank, graph.levels[i])) - value for i in ids}
    graph_scores = {
        i: min(1.0, graph.graph_scores[i] + 0.25 * min(1.0, gain[i])) for i in ids
    }
    dense_scores, semantic = dense.rank(bank) if dense is not None else ({}, {})
    channels = {"graph": graph_scores, "domain": graph.domain}
    if dense_scores:
        channels["dense"] = dense_scores
    ranking = {
        name: {
            i: r
            for r, i in enumerate(sorted(ids, key=lambda i: (-values.get(i, 0), i)), 1)
        }
        for name, values in channels.items()
    }
    result = {}
    for i in ids:
        r = graph.records[i]
        domain = graph.domain[i]
        teaching_match = any(
            set(s["fields"])
            & {"output_skills", "learning_outcomes", "implementation_tasks"}
            for s in graph.topic_matches[i]["signals"]
            if s["strength"] >= 0.15
        )
        useful_provider = any(
            graph.domain[j] >= 0.5 and bank.get(req.skill, 0) < req.level
            for j, req in graph.unlocked[i]
        )
        grounded_domain = domain >= 0.30 and teaching_match and bool(graph.levels[i])
        direct_gain = gain[i] > 0 and (
            domain >= 0.15
            or graph.dictionary[i] >= 0.15
            or any(
                s in graph.levels[i]
                for s in (
                    "python_programming",
                    "data_cleaning",
                    "model_evaluation",
                    "regression_modeling",
                )
            )
        )
        reasons = [
            reason
            for condition, reason in [
                (direct_gain, "documented target gap"),
                (useful_provider, "verified prerequisite provider"),
                (grounded_domain, "grounded domain"),
            ]
            if condition
        ]
        eligible = r.raw is not None and bool(reasons) and bool(graph.levels[i])
        ranks = {k: v[i] for k, v in ranking.items()}
        contributions = {k: 1 / (60 + n) for k, n in ranks.items()}
        result[i] = Retrieval(
            i,
            graph_scores[i],
            domain,
            graph.dictionary[i],
            dense_scores.get(i),
            sum(contributions.values()),
            ranks,
            contributions,
            semantic.get(i),
            eligible,
            "; ".join(reasons)
            if eligible
            else (
                "unknown course evidence"
                if r.raw is None
                else "no documented useful contribution"
            ),
        )
    return result
