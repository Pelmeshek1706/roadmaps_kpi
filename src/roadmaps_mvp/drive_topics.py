"""Concept dictionaries for explainable multilingual course retrieval."""

from collections import defaultdict
from math import expm1, fsum
import re

from roadmaps_mvp.drive_catalog import DriveCourse, key

TOPICS = {
    "data-science": {
        "data science": ("data science", "наука про дані", "data mining", "інтелектуальний аналіз даних"),
        "machine learning": ("machine learning", "машинне навчання", "машинного навчання",
                             "deep learning", "глибоке навчання", "глибокого навчання", "statistical learning",
                             "neural network", "neural networks", "convolutional neural", "reinforcement learning", "нейронні мережі", "нейронних мереж", "нейромережеві системи",
                             "нейромережевих систем"),
        "data analysis": ("data analysis", "data analytics", "аналіз даних", "business intelligence",
                          "predictive analytics", "exploratory data analysis"),
        "statistics": ("statistics", "probability theory", "статистика", "теорія ймовірностей"),
        "data preparation": ("data preprocessing", "data cleaning", "pandas", "feature engineering",
                             "feature extraction", "попередня обробка даних"),
        "visualization": ("data visualization", "візуалізація даних", "matplotlib", "seaborn"),
        "computer vision": ("computer vision", "комп'ютерний зір", "image recognition", "object detection"),
        "nlp": ("natural language processing", "nlp", "обробка природної мови", "text vectorization", "lemmatization"),
        "forecasting": ("time series", "часові ряди", "forecasting", "прогнозування"),
    },
    "web-development": {
        "web development": ("web development", "web programming", "веб розробка", "веброзробка", "веб програмування",
                            "веб застосунки", "веб застосунків", "вебзастосунків", "web applications", "web engineering",
                            "web application development"),
        "frontend": ("frontend", "front end", "клієнтська розробка", "клієнтської розробки",
                     "client side development", "react", "vue", "angular"),
        "web interface": ("html", "css", "dom", "responsive design", "адаптивний дизайн"),
        "javascript": ("javascript", "typescript", "node js"),
        "backend": ("backend", "back end", "серверна розробка", "django", "flask", "fastapi", "express",
                    "spring boot", "asp net", "laravel", "php"),
        "web api": ("rest", "restful", "graphql", "web api", "http", "websocket"),
        "web architecture": ("web architecture", "microservices", "мікросервіси", "web services"),
    },
    "embedded": {
        "embedded systems": ("embedded", "embedded systems", "вбудовані системи", "вбудованих систем",
                             "embedded software", "вбудоване програмне забезпечення"),
        "microcontrollers": ("microcontrollers", "microcontroller", "мікроконтролерів", "мікроконтролери",
                             "microprocessor", "мікропроцесорні технології", "arm cortex", "stm32", "arduino", "esp32"),
        "firmware": ("firmware", "embedded c", "bare metal", "прошивка", "embedded programming"),
        "real time": ("real time systems", "rtos", "freertos", "системи реального часу"),
        "hardware interfaces": ("i2c", "spi", "uart", "gpio", "can bus", "device drivers", "драйвери пристроїв"),
        "iot": ("internet of things", "iot", "інтернет речей", "mqtt", "wireless sensor networks"),
        "digital hardware": ("fpga", "verilog", "vhdl", "digital electronics", "цифрова схемотехніка"),
    },
}
FOUNDATIONS = {
    "embedded": {
        "Linux foundations": ("linux", "gnu linux", "linux administration", "linux os basics",
                             "linux command line", "linux kernel", "linux system programming"),
        "computer architecture": ("computer architecture", "processor architecture", "instruction set architecture",
                                  "архітектура компютерів", "архітектури компютерів", "архітектура процесорів",
                                  "microprogramming"),
        "electronics foundations": ("electronics", "електроніка", "електроніки", "circuit design", "digital logic design",
                                   "boolean algebra", "цифрова логіка", "комбінаційна логіка"),
        "systems programming": ("system programming", "systems programming", "системне програмування",
                                "системного програмування"),
        "operating systems": ("operating systems", "operating system", "operating systems basics", "command line basics",
                             "операційні системи", "операційних систем", "операційної системи"),
        "C programming": ("c programming", "c language", "програмування на c", "програмування мовою c",
                         "програмування на с", "програмування мовою с", "поведінка вказівників"),
    },
    "data-science": {
        "linear algebra": ("linear algebra", "лінійна алгебра", "лінійної алгебри", "matrix algebra"),
        "statistical inference": ("statistical inference", "hypothesis testing", "математична статистика",
                                  "математичної статистики", "перевірка гіпотез"),
        "numerical optimization": ("numerical optimization", "gradient descent", "чисельна оптимізація",
                                   "градієнтний спуск"),
        "data engineering": ("data engineering", "data warehousing", "etl", "сховища даних"),
    },
    "web-development": {
        "relational databases": ("relational databases", "relational database", "database design", "sql",
                                  "реляційні бази даних", "проєктування баз даних"),
        "network foundations": ("computer networks", "компютерні мережі", "application layer protocols",
                                "tcp ip", "мережні інформаційні технології"),
        "software design": ("software architecture", "архітектура програмного забезпечення",
                            "software testing", "тестування програмного забезпечення"),
    },
}
SUPPORT = {
    "embedded": {
        "signal processing": ("digital signal processing", "цифрова обробка сигналів", "цифрової обробки сигналів",
                              "digital filters", "цифрові фільтри"),
        "industrial robotics": ("industrial robots", "промислових роботів", "robot control", "robot sensors"),
    },
    "data-science": {
        "artificial intelligence": ("artificial intelligence", "штучний інтелект", "штучного інтелекту"),
    },
}
ROLE_WEIGHTS = {"core": 1.0, "foundation": 0.65, "related": 0.40}
MIN_TOPIC_FIT = 0.15
FIELD_WEIGHTS = {
    "title": ("title", 0.92),
    "summary": ("description", 0.62),
    "discipline_tags": ("tags", 0.50),
    "topic_tags": ("tags", 0.46),
    "topic_tags.core_concepts": ("teaching_tags", 0.38),
    "topic_tags.methods_models": ("teaching_tags", 0.38),
    "technology_tags": ("tags", 0.52),
    "technology_tags_explicit": ("tags", 0.52),
    "output_skills": ("outcomes", 0.90),
    "learning_outcomes": ("outcomes", 0.78),
    "student_takeaway": ("outcomes", 0.75),
    "implementation_tasks": ("outcomes", 0.78),
}
TOKEN = re.compile(r"[^\W_]+(?:\+\+|#)?", re.UNICODE)


def tokens(text: str) -> tuple[str, ...]:
    return tuple(TOKEN.findall(key(text).replace("’", "").replace("'", "").replace("ʼ", "")))


def phrases(text: str, longest: int) -> set[tuple[str, ...]]:
    words = tokens(text)
    return {words[offset:offset + size] for offset in range(len(words)) for size in range(1, min(longest, len(words) - offset) + 1)}


class TopicMatcher:
    def __init__(self, topic: str):
        self.roles, self.aliases = {}, {}
        for role, dictionary in (("core", TOPICS[topic]), ("foundation", FOUNDATIONS[topic]),
                                 ("related", SUPPORT.get(topic, {}))):
            for concept, aliases in dictionary.items():
                self.roles[concept] = "foundation" if topic == "data-science" and concept == "statistics" else role
                self.aliases.update((tokens(alias), concept) for alias in aliases)
        self.longest = max(map(len, self.aliases))

    def concepts(self, text: str) -> set[str]:
        return {self.aliases[phrase] for phrase in phrases(text, self.longest) if phrase in self.aliases}

    def skill_weight(self, *texts: str) -> float:
        return max((ROLE_WEIGHTS[self.roles[concept]] for text in texts for concept in self.concepts(text)), default=0.0)

    def match(self, course: DriveCourse) -> dict:
        raw = course.payload
        sources = defaultdict(list)
        sources["title"].append(course.title)
        profile = raw.get("course_profile")
        if isinstance(profile, dict):
            sources["summary"].append(profile.get("one_sentence_summary"))
        for field in ("discipline_tags", "topic_tags", "technology_tags", "technology_tags_explicit", "learning_outcomes", "student_takeaway"):
            if field == "technology_tags_explicit" and raw.get("modified") and raw.get("technology_tags"):
                continue
            value = raw.get(field)
            if isinstance(value, dict):
                for name, entries in value.items():
                    if name not in ("technologies_mentioned_in_resources_only", "technologies_inferred_strong") and isinstance(entries, list):
                        source = f"topic_tags.{name}" if field == "topic_tags" and name in {
                            "core_concepts", "methods_models"} else field
                        sources[source].extend(entries)
            elif isinstance(value, list):
                sources[field].extend(value)
        output = raw.get("output_skills_normalized", [])
        if isinstance(output, list):
            sources["output_skills"].extend(
                value for item in output if isinstance(item, dict)
                for value in (item.get("skill_label"), item.get("skill_id"))
            )
        practical = raw.get("practical_components")
        if isinstance(practical, dict) and isinstance(practical.get("implementation_tasks"), list):
            sources["implementation_tasks"].extend(practical["implementation_tasks"])

        matches = defaultdict(set)
        strengths = defaultdict(dict)
        for field, texts in sources.items():
            group, strength = FIELD_WEIGHTS[field]
            for text in texts:
                if isinstance(text, str):
                    for concept in self.concepts(text):
                        matches[concept].add(field)
                        strengths[concept][group] = max(strengths[concept].get(group, 0), strength)
        domains = raw.get("domain_scores")
        if isinstance(domains, list):
            for domain in domains:
                if not isinstance(domain, dict):
                    continue
                value = domain.get("score")
                if not isinstance(value, (int, float)) or not 0 <= value <= 1:
                    continue
                for field in ("domain_id", "domain_label"):
                    text = domain.get(field)
                    if isinstance(text, str):
                        for concept in self.concepts(text):
                            matches[concept].add("domain_scores")
                            strengths[concept]["domain"] = max(strengths[concept].get("domain", 0), 0.9 * value)

        evidence = []
        for concept, signal in strengths.items():
            role = self.roles[concept]
            ranked = sorted(signal.values(), reverse=True)
            strength = min(1.0, ranked[0] + (0.22 * ranked[1] if len(ranked) > 1 else 0))
            if signal.keys() == {"tags"}:
                # A discipline label itself is evidence, while an isolated tool
                # or a domain in which students might apply it is weak evidence.
                strength = min(strength, 0.32 if "discipline_tags" in matches[concept] else 0.12)
            evidence.append({
                "concept": concept, "role": role, "strength": round(ROLE_WEIGHTS[role] * strength, 4),
                "fields": sorted(matches[concept]),
            })
        evidence.sort(key=lambda hit: (-hit["strength"], hit["concept"]))
        # Diminishing returns keep a long list of correlated concepts from dominating.
        score = -expm1(-2.2 * fsum(weight * hit["strength"] for weight, hit in zip((1.0, 0.18, 0.08), evidence)))
        strongest = evidence[0] if evidence else None
        # An application example alone (e.g. networks in a statistics exercise)
        # does not make the subject a useful foundation for that direction.
        if len(evidence) == 1 and strongest["role"] != "core" and set(strongest["fields"]) <= {
            "learning_outcomes", "student_takeaway", "implementation_tasks",
        }:
            score = min(score, 0.12)
        role = strongest["role"] if strongest else "weak"
        if evidence and all(strengths[hit["concept"]].keys() == {"tags"} and
                            "discipline_tags" not in hit["fields"] for hit in evidence):
            score = min(0.12, score)
        if strongest and role == "foundation" and not {"title", "domain_scores"}.intersection(strongest["fields"]):
            # A tool used in labs is weaker evidence than a course devoted to that foundation.
            score *= 0.60
            role = "related"
        if strongest and role == "core" and strongest["strength"] < 0.55:
            role = "related"
        return {
            "score": round(score, 4),
            "role": role if score >= MIN_TOPIC_FIT else "weak",
            "signals": evidence,
            "matched_concepts": {hit["concept"]: hit["fields"] for hit in evidence},
        }
