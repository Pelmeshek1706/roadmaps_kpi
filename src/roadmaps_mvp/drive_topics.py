"""Match multilingual teaching evidence without inferring prerequisite coverage."""

from collections import defaultdict
from collections.abc import Iterator
from math import fsum
import re

from roadmaps_mvp.drive_catalog import DriveCourse, key
from roadmaps_mvp.drive_vocabulary import FOUNDATIONS, SUPPORT, TOPICS

ROLE_WEIGHTS = {"core": 1.0, "foundation": 0.65, "related": 0.40}
MIN_TOPIC_FIT = 0.15
TEACHING = {"output_skills", "learning_outcomes", "implementation_tasks"}
CONTEXT = TEACHING | {"title", "summary"}
TOKEN = re.compile(r"[^\W_]+(?:\+\+|#)?", re.UNICODE)
LANGUAGE_COURSE = re.compile(r"\b(англійськ\w* мов\w*|іноземн\w* мов\w*|foreign language|english language)\b")
ANALYTICS = re.compile(
    r"\b(data (analysis|analytics|mining|science|cleaning|preprocessing)|аналі[тз]\w* даних|статистич\w*|"
    r"statistical|регрес\w*|regression|time series|часов\w* ряд\w*|machine learning|машинн\w* навчан\w*|"
    r"deep learning|neural network\w*|pandas|power bi|arima|kalman|spectral analysis)\b"
)
BROWSER = re.compile(r"\b(html\w*|css\w*|javascript|typescript|dom|front ?end|browser|web|веб\w*|js|redux|rxjs)\b")


def tokens(text: str) -> tuple[str, ...]:
    return tuple(TOKEN.findall(key(text).replace("’", "").replace("'", "").replace("ʼ", "")))


def _entries(value) -> list:
    return value if isinstance(value, list) else []


def _sources(course: DriveCourse, outputs: list[dict]) -> Iterator[tuple[str, str]]:
    """Include teaching fields and metadata, excluding requirements and resource-only tools."""
    raw = course.payload
    yield "title", course.title
    profile = raw.get("course_profile")
    if isinstance(profile, dict) and isinstance(summary := profile.get("one_sentence_summary"), str):
        yield "summary", summary
    for field in ("discipline_tags", "topic_tags", "technology_tags", "technology_tags_explicit",
                  "learning_outcomes", "student_takeaway"):
        if field == "technology_tags_explicit" and raw.get("modified") and raw.get("technology_tags"):
            continue
        chunks = raw.get(field)
        if not isinstance(chunks, dict):
            chunks = {"": chunks}
        for name, entries in chunks.items():
            if name in {"technologies_mentioned_in_resources_only", "technologies_inferred_strong"}:
                continue
            tag = field
            if field == "topic_tags" and name in {"core_concepts", "methods_models"}:
                tag = f"{field}.{name}"
            for text in _entries(entries):
                if isinstance(text, str):
                    yield tag, text
    for output in outputs:
        for name in ("skill_id", "skill_label"):
            if isinstance(text := output.get(name), str):
                yield "output_skills", text
    practical = raw.get("practical_components")
    if isinstance(practical, dict):
        for text in _entries(practical.get("implementation_tasks")):
            if isinstance(text, str):
                yield "implementation_tasks", text
    for domain in _entries(raw.get("domain_scores")):
        if not isinstance(domain, dict):
            continue
        value = domain.get("score")
        if isinstance(value, (int, float)) and 0 <= value <= 1:
            for name in ("domain_id", "domain_label"):
                if isinstance(text := domain.get(name), str):
                    yield "domain_scores", text


def _allowed(alias: str, concept: str, text: str, context: str) -> bool:
    """Resolve local ambiguities first. Only teaching evidence can anchor other fields."""
    if "data visualization description" in text:
        return False
    if alias == "express":
        return bool(re.search(r"\b(node ?js|express js|routing|middleware|web server\w*|express framework)\b", text))
    if alias == "embedded":
        return bool(re.search(
            r"\b(embedded (system\w*|c|software|linux|simulation|development|programming|device\w*|hardware|"
            r"and industrial)|c embedded)\b", text))
    if alias == "microprocessor":
        return bool(re.search("systems|peripheral|controller|technology", text))
    if alias == "electronics":
        return not re.search("product|compliance|safety|regulation", text)
    if alias == "statistics":
        return not re.search(
            "execution|query|optimizer|database|logging|server|usage|performance statistics|connection|"
            "site statistics|tcp ip|udp", text)
    if alias == "boolean algebra":
        return bool(re.search("circuit|combinational logic|схем|digital logic", context))
    if alias == "time series":
        return not re.search("storage|database|nosql|distinguish statistical samples", text)
    if alias == "backpropagation":
        return not re.search("mcts|tree search", text)
    if alias == "exploratory analysis":
        return bool(re.search("data|sample|statistic", text))
    if alias == "computer networks":
        return not re.search("queuing|queueing", text)
    if concept == "relational databases" and "sharedpreferences" in text:
        return False
    if concept == "artificial intelligence":
        return not re.search("генеративн|generative ai integration", text)
    if alias == "linear algebra":
        return not re.search("parallel|projections|graphics|openmp", text)
    if concept in {"Linux foundations", "operating systems"}:
        return not re.search(
            "windows linux|windows operating system|system logs|порівняльний аналіз графічного|forensic artifacts", text)
    if concept == "visualization" or alias in {"forecasting", "прогнозування"}:
        return bool(ANALYTICS.search(context))
    if alias in {"react", "vue", "angular", "responsive design", "адаптивний дизайн"}:
        return bool(BROWSER.search(context))
    if alias == "rest":
        return bool(re.search(r"\b(apis?|http|web|веб\w*|server|backend|mqtt)\b", text + " " + context))
    if alias == "command line basics":
        return bool(re.search("linux|operating system|kernel|os ", context))
    if alias == "database design":
        return bool(re.search("relational|sql|реляцій", context))
    if alias == "рнр":
        return bool(re.search("програм|php|web", context))
    if concept == "electronics foundations" and "dc circuit analysis" in text:
        return bool(re.search(r"ac circuit|analog circuit|електричн\w* кіл|semiconductor circuit", context))
    if concept == "Python fundamentals":
        return bool(re.search(r"python (programming|fundamentals|basics|collections)|основи програмування мовою python",
                              context))
    return True


def _evidence_strength(fields: set[str], has_profile: bool) -> float:
    """Grade distinct sources once, regardless of how many synonyms matched."""
    taught = fields & TEACHING
    if taught:
        if "title" in fields:
            return 0.96
        if "summary" in fields:
            return 0.88 if "output_skills" in fields else 0.74
        if "output_skills" in fields:
            return 0.72 if len(taught) >= 2 else 0.59
        return 0.47 if "implementation_tasks" in fields else 0.31
    if "title" in fields and has_profile:
        return 0.54 if "summary" in fields else 0.36
    if {"summary", "student_takeaway"} <= fields:
        return 0.14
    return 0.10 if fields & {"title", "summary", "student_takeaway"} else 0.06


def _limit(concept: str, role: str, matches: dict[str, set[str]], title: str) -> float:
    """Limit introductory mentions and applications in another discipline."""
    fields = matches[concept]
    if not fields & {"title", "summary"}:
        taught = fields & TEACHING
        if role != "core" and taught == {"learning_outcomes"}:
            return 0.20
        if concept == "software design" and len(taught) < 2:
            return 0.31
    if concept in {"web api", "javascript"} and re.search(
            "computer networks|multiservice networks|internet of things", title):
        return 0.29
    if concept == "web architecture" and "title" not in fields:
        if not any(matches.get(other, set()) & TEACHING for other in ("backend", "web development", "web api")):
            return 0.47
    return 1.0


class TopicMatcher:
    def __init__(self, topic: str):
        self.roles, self.aliases = {}, {}
        self._lengths = defaultdict(set)
        for role, dictionary in (("core", TOPICS), ("foundation", FOUNDATIONS), ("related", SUPPORT)):
            for concept, aliases in dictionary[topic].items():
                self.roles[concept] = role
                for alias in aliases:
                    phrase = tokens(alias)
                    self.aliases[phrase] = concept
                    self._lengths[phrase[0]].add(len(phrase))

    def _concepts(self, words: tuple[str, ...], text: str, context: str) -> set[str]:
        found = set()
        for start, word in enumerate(words):
            for length in self._lengths.get(word, ()):
                phrase = words[start:start + length]
                concept = self.aliases.get(phrase)
                if concept and concept not in found and _allowed(" ".join(phrase), concept, text, context):
                    found.add(concept)
        return found

    def concepts(self, text: str) -> set[str]:
        words = tokens(text)
        normalized = " ".join(words)
        return self._concepts(words, normalized, normalized)

    def skill_weight(self, *texts: str) -> float:
        return max((ROLE_WEIGHTS[self.roles[c]] for text in texts for c in self.concepts(text)), default=0.0)

    def match(self, course: DriveCourse) -> dict:
        title = " ".join(tokens(course.title))
        outputs = [o for o in _entries(course.payload.get("output_skills_normalized")) if isinstance(o, dict)]
        sources = [(field, text, tokens(text)) for field, text in _sources(course, outputs)]
        context = " | ".join(" ".join(words) for field, _, words in sources if field in CONTEXT)
        matches = defaultdict(set)
        direct = set()
        limits = {}
        if not LANGUAGE_COURSE.search(title):
            for field, text, words in sources:
                normalized = " ".join(words)
                for concept in self._concepts(words, normalized, context):
                    matches[concept].add(field)
                    if field == "output_skills":
                        direct.add(text)
                    if concept == "iot" and field == "output_skills" and "awareness" in normalized:
                        limits[concept] = 0.24
                    if concept == "hardware interfaces" and "modeling" in normalized and "modbus" in normalized:
                        limits[concept] = 0.30
                    if concept == "real time" and "simulation" in normalized:
                        limits[concept] = 0.32

        # A skill's label and ID count as a single outcome in the direction's share.
        covered = sum(any(isinstance(o.get(k), str) and o[k] in direct for k in ("skill_id", "skill_label"))
                      for o in outputs)
        share = covered / max(1, len(outputs))
        evidence = []
        for concept, fields in matches.items():
            role = self.roles[concept]
            base = min(_evidence_strength(fields, course.raw is not None),
                       _limit(concept, role, matches, title), limits.get(concept, 1.0))
            if "title" not in fields and base > 0.25 and share < 0.40:
                base *= 0.58 + share
            evidence.append({"concept": concept, "role": role, "strength": round(base * ROLE_WEIGHTS[role], 4),
                             "fields": sorted(fields)})
        evidence.sort(key=lambda hit: (-hit["strength"], hit["concept"]))
        top = evidence[0]["strength"] if evidence else 0.0
        corroboration = fsum(hit["strength"] for hit in evidence[1:3] if hit["strength"] >= MIN_TOPIC_FIT)
        score = round(min(1.0, top + 0.26 * (1 - top) * corroboration), 4)
        role = evidence[0]["role"] if score >= MIN_TOPIC_FIT else "weak"
        if role == "core" and top < 0.50:
            role = "related"
        return {
            "score": score,
            "role": role,
            "signals": evidence,
            "matched_concepts": {hit["concept"]: hit["fields"] for hit in evidence},
        }
