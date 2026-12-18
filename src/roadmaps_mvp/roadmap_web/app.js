import { requestRoadmap } from "./roadmap-client.js";

const byId = (id) => document.getElementById(id);
const form = byId("settings");
const views = [...document.querySelectorAll('[role="tab"]')];
const workspace = document.querySelector(".workspace");
const dialog = byId("course-dialog");
const settingsDialog = byId("settings-dialog");

const topicNames = {
  "data-science": "Наука про дані",
  "web-development": "Веброзробка",
  embedded: "Вбудовані системи",
};
const departmentNames = { "іпі": "ІПІ", "от": "ОТ" };
const pluralRules = new Intl.PluralRules("uk");
const numberFormat = new Intl.NumberFormat("uk");
const importanceLabels = { required: "Обов’язкова", recommended: "Рекомендована", optional: "Необов’язкова" };
const evidenceFields = {
  title: "назва",
  summary: "опис",
  tags: "теги",
  outcomes: "результати навчання",
  description: "опис",
  discipline_tags: "теги дисципліни",
  topic_tags: "тематичні теги",
  technology_tags: "технології",
  technology_tags_explicit: "технології із силабуса",
  output_skills: "вихідні навички",
  output_skills_normalized: "вихідні навички",
  learning_outcomes: "результати навчання",
  teaching_tags: "теми викладання",
  practical_components: "практичні завдання",
  student_takeaway: "підсумки навчання",
  domain_scores: "предметні галузі",
};
const scoreLabels = {
  topic: "Відповідність напряму",
  new_skills: "Нові навички для цього напряму",
  readiness: "Готовність",
  evidence: "Дані з джерел",
};
const topicRoles = { core: "Основна дисципліна напряму", foundation: "Базова дисципліна", related: "Суміжна дисципліна", weak: "Слабка відповідність напряму" };
const readinessLabels = {
  ready: "Початкових навичок достатньо",
  preparation: "Потрібна підготовка",
  unknown: "Готовність невідома",
};

let plan;
let ukLabels = {};
const loadLabels = fetch(new URL("./uk_labels.json", import.meta.url))
  .then(response => {
    if (!response.ok) throw new Error("Не вдалося завантажити словник навичок.");
    return response.json();
  })
  .then(labels => { ukLabels = labels; })
  .catch(error => console.error("Помилка завантаження словника навичок", error));
let requestInFlight;
let roadmapLayout = "map";
let saved = {};
try { saved = JSON.parse(localStorage.getItem("studyPath.profile.v2") || "{}") || {}; } catch {}
const histories = saved.histories || {};
const exclusions = saved.exclusions || {};
function scopeKey() { const specialty = byId("specialty").value; return specialty+(specialty==="126" ? byId("variant").value : specialty==="121" ? byId("department").value : ""); }
function currentExclusions() { return [...new Set((exclusions[scopeKey()] || []).map(i=>i.normalize("NFC")))]; }
for (const name of ["specialty", "department", "variant", "year", "semester", "topic", "manual_skills"]) {
  if (saved.fields?.[name] != null) form.elements.namedItem(name).value = saved.fields[name];
}
function currentHistory() {
  return histories[scopeKey()] ||= {};
}
function startTerm() { return 2 * (Number(byId("year").value) - 1) + Number(byId("semester").value); }
function pastHistory() {
  return Object.fromEntries(Object.entries(currentHistory()).filter(([term]) => Number(term) >= 3 && Number(term) < startTerm()));
}
function quota(term) { return term % 2 ? 3 : 4; }
function syncSettings() {
  byId("department-field").hidden = byId("specialty").value !== "121";
  byId("variant-field").hidden = byId("specialty").value !== "126";
  renderCompletedElectives();
}


function node(tag, value = "", className = "") {
  const item = document.createElement(tag);
  item.textContent = value;
  if (className) item.className = className;
  return item;
}

function courseTitle(entry) {
  return plan.course_titles[entry.course_id]?.uk || entry.title;
}

function skillLabel(label) {
  const key = label.toLocaleLowerCase("uk").replaceAll("_", " ");
  return Object.hasOwn(ukLabels, key) ? ukLabels[key] : label;
}

function evidenceLabel(field) {
  return evidenceFields[field] || "інші дані силабуса";
}

function countLabel(count, one, few, many) {
  const forms = { one, few, many };
  return `${numberFormat.format(count)} ${forms[pluralRules.select(count)]}`;
}

function scoreNumber(value, digits) {
  return value.toLocaleString("uk", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function percent(value) {
  return `${Math.round(value * 100)}%`;
}

function readiness(entry) {
  return entry.readiness_status === "unknown" ? "Вимоги до вступних навичок потребують перевірки" : `Покриття вимог до вступних навичок ${percent(entry.components.readiness)}`;
}

function skillTags(items, limit = items.length) {
  const tags = node("span", "", "skill-tags");
  for (const item of items.slice(0, limit)) {
    tags.append(node("span", `${skillLabel(item.skill)} · ${item.level}/4`, "skill-tag"));
  }
  if (items.length > limit) tags.append(node("span", `Ще ${items.length - limit}`, "skill-tag tag-more"));
  return tags;
}

function courseCard(entry, caption, onMap = false) {
  const button = node("button", "", "course-card");
  button.type = "button";
  const copy = node("span", "", "course-copy");
  copy.append(node("strong", courseTitle(entry)), node("span", caption));
  if (entry.score !== undefined && !onMap) {
    copy.append(node("span", `${topicRoles[entry.topic_role]} · Відповідність напряму ${percent(entry.components.topic)} · ${readiness(entry)}`, "course-metrics"));
  }
  if (entry.top_keywords?.length && !onMap) {
    const tags = node("span", "", "skill-tags");
    for (const item of entry.top_keywords.slice(0, 5)) tags.append(node("span", skillLabel(item.label), "skill-tag"));
    copy.append(tags);
  }
  button.append(copy);
  if (entry.score !== undefined) {
    const score = onMap ? `${percent(entry.components.topic)} відповідності напряму` : `${Math.round(entry.score * 100)} / 100`;
    const mark = node("span", score, "course-score");
    if (onMap) mark.title = "Відповідність напряму";
    button.append(mark);
  }
  button.addEventListener("click", () => showCourse(entry));
  return button;
}

function detailBlock(title, values) {
  const section = node("section", "", "detail-section");
  section.append(node("h3", title));
  const list = node("ul");
  for (const value of values) list.append(node("li", value));
  section.append(list);
  return section;
}

function sourceLabel(source) {
  if (source.kind === "manual") return `Вказано вручну · ${source.level}/4`;
  const kind = source.kind === "completed_elective" ? " · Пройдена вибіркова дисципліна" : "";
  const semester = source.semester ? ` · Семестр ${source.semester}` : "";
  const projection = source.conditional ? " · За умови завершення цієї дисципліни"
    : source.kind?.startsWith("projected") ? " · Очікується" : "";
  const matched = source.matched_outcomes?.length ? ` · Визначено за результатами ${source.matched_outcomes.map(skillLabel).join(" + ")}` : "";
  return `${courseTitle(source)}${kind}${semester} · ${source.level}/4${projection}${matched}`;
}

function requirementSection(entry) {
  const section = node("section", "", "detail-section");
  section.append(node("h3", "Вимоги до вступних навичок і ваш рівень"));
  if (!entry.requirements?.length) {
    section.append(node("p", "У каталозі немає підтверджених вимог до вступних навичок із цієї дисципліни."));
    return section;
  }
  section.append(node("p", `У колонці «До початку семестру» враховано очікувані навички з дисциплін, запланованих до ${entry.comparison_semester}-го семестру.`));
  for (const requirement of entry.requirements) {
    const item = node("div", "", "requirement");
    const status = {
      starting: "Є в початковому профілі",
      projected: "Передбачено попередньою запланованою дисципліною",
      conditional: "Залежить від завершення попередньої дисципліни",
      missing: requirement.profile_level === null ? "Рівень потребує підтвердження" : "Нижче потрібного рівня",
    }[requirement.status];
    item.append(node("strong", skillLabel(requirement.skill)), node("span", status, requirement.meets ? "requirement-met" : "requirement-gap"));
    const level = (value) => value === null ? "—" : `${value}/4`;
    item.append(node("p", `${importanceLabels[requirement.importance]} · Потрібний рівень ${level(requirement.required_level)} · Початковий рівень ${level(requirement.starting_level)} · До початку семестру ${level(requirement.profile_level)}`));
    if (requirement.sources.length) {
      item.append(detailBlock("Джерела навички", requirement.sources.map(sourceLabel)));
    }
    if (requirement.possible_matches.length) {
      item.append(detailBlock("Споріднені навички для перевірки", requirement.possible_matches.map((candidate) =>
        `${skillLabel(candidate.skill_id.replaceAll("_", " "))} · ${candidate.level}/4${candidate.sources.length ? ` · ${sourceLabel(candidate.sources[0])}` : ""}`)));
    }
    if (requirement.possible_courses?.length) {
      item.append(detailBlock("Суміжні дисципліни для перевірки", requirement.possible_courses.map((course) =>
        `${courseTitle(course)} · Семестр ${course.semester} · тематичний збіг`)));
    }
    if (!requirement.meets && requirement.importance === "required") {
      const next = requirement.provider
        ? `Можливе джерело — ${sourceLabel(requirement.provider)}. Дисципліна з поточного семестру враховується для наступних семестрів.`
        : requirement.status === "conditional" ? "Спочатку перевірте вимоги до вступних навичок і завершення попередньої дисципліни."
          : "Перевірте свій рівень або додайте цю навичку до плану підготовки.";
      item.append(node("p", next));
    }
    section.append(item);
  }
  return section;
}

function semesterComparison(entry) {
  const section = node("section", "", "detail-section");
  section.append(node("h3", "Порівняння семестрів"));
  const table = node("table", "", "semester-comparison");
  const header = node("tr");
  for (const label of ["Семестр", "Покриття вступних вимог", "Що ще потрібно опанувати"]) {
    const cell = node("th", label);
    cell.scope = "col";
    header.append(cell);
  }
  const head = node("thead");
  head.append(header);
  const body = node("tbody");
  for (const option of entry.semester_comparison) {
    const row = node("tr");
    const placed = entry.availability === "suggested" && option.semester === entry.comparison_semester;
    const label = placed ? " · Запропоновано" : option.semester === entry.preferred_semester ? " · Найраніший із найкращих варіантів" : "";
    if (placed) row.className = "comparison-selected";
    const covered = option.required_count - option.missing.length - option.conditional.length;
    const status = option.readiness_status === "unknown" ? "Потребує перевірки" :
      `${covered}/${option.required_count} обов’язкових вимог · ${percent(option.readiness)} з урахуванням ваги`;
    const details = node("td");
    if (option.missing.length) details.append(node("p", option.missing.map(skillLabel).join(", ")));
    if (option.conditional.length) details.append(node("p", `Залежить від попередніх дисциплін — ${option.conditional.map(skillLabel).join(", ")}`));
    for (const provider of option.concurrent) details.append(node("p",
      `${courseTitle(provider)} охоплює цю навичку в тому ж семестрі. Перед початком перевірте свій рівень за навичкою «${skillLabel(provider.skill)}».`));
    if (!details.children.length) details.append(node("p", option.readiness_status === "unknown" ? "Перевірте вступні вимоги" : "Вимоги виконано до початку семестру"));
    row.append(node("td", `${option.semester}${label}`), node("td", status), details);
    body.append(row);
  }
  table.append(head, body);
  section.append(table);
  return section;
}

function placement(entry) {
  if (entry.availability === "suggested") {
    const status = entry.readiness_status === "ready" ? readyLabel(entry) : readinessLabels[entry.readiness_status];
    return `Запропоновано на ${entry.comparison_semester}-й семестр згідно з каталогом вибіркових дисциплін ${entry.year}-го курсу. Семестр викладання ще потребує підтвердження. ${status}.`;
  }
  if (entry.availability === "unconfirmed") {
    return `| "—"}. Its semester is unconfirmed; the skill comparison is provisional.|Вибіркова дисципліна для ${entry.year || "—"}-го курсу. Семестр викладання ще потребує підтвердження. Оцінка навичок попередня.|| "—"}. Its semester is unconfirmed; the skill comparison is provisional.`;
  }
  if (entry.kind === "mandatory" && !entry.topic_relevant) {
    return "Дисципліна обов’язкова у вашій освітній програмі. Відповідність обраному напряму нижча за поріг рекомендацій.";
  }
  if (entry.readiness_status === "preparation") {
    return "Дисципліна відповідає вашому напряму. Перевірте, яких обов’язкових навичок ще бракує.";
  }
  if (entry.readiness_status === "unknown") {
    return "Даних каталогу недостатньо для оцінки готовності. Оцінка відповідності допоможе зрозуміти, наскільки дисципліна близька до вашого напряму.";
  }
  return entry.kind === "mandatory"
    ? "Обов’язкова дисципліна відповідає вашому напряму, а визначені вступні вимоги виконано."
    : "Вибіркова дисципліна відповідає вашому напряму, а визначені вступні вимоги виконано.";
}

function showCourse(entry) {
  delete dialog.dataset.planner;
  const content = byId("course-details");
  const metadata = plan.courses[entry.course_id];
  const title = node("h2", courseTitle(entry));
  title.id = "course-title";
  const summary = node("p", metadata?.description || "Докладний опис дисципліни в каталозі відсутній.", "course-description");
  summary.lang = "uk";
  const context = [entry.kind === "mandatory" ? "Обов’язкова дисципліна" : "Вибіркова дисципліна", timingLabel(entry)].filter(Boolean);
  content.replaceChildren(node("p", context.join(" · "), "course-context"), title, summary, node("p", placement(entry), "placement-note"));
  const evidence = node("details", "", "ranking-details");
  evidence.append(node("summary", "Оцінка та джерела"));

  if (entry.top_keywords?.length) evidence.append(detailBlock("Основні навички й теми", entry.top_keywords.map(k =>
    `${skillLabel(k.label)} · ${k.strength} балів за дані з джерел · ${k.level ? "Рівень результату " + k.level + "/4" : "Тема дисципліни"} · ${k.fields.map(evidenceLabel).join(", ")}`)));
  if (entry.path_priority !== undefined) evidence.append(node("p",
    `Пріоритет у семестрі ${scoreNumber(entry.path_priority * 100, 1)} / 100 · ${scoreNumber(entry.readiness_penalty * 100, 1)} бала віднято за прогалини у вступних навичках · ${scoreNumber(entry.placement_penalty * 100, 1)} бала віднято за дублювання тем.`, "list-copy"));
  const outcomes = node("section", "", "detail-section");
  outcomes.append(node("h3", "Навички, які розвиває дисципліна"));
  if (entry.outcomes?.length) outcomes.append(skillTags(entry.outcomes));
  else outcomes.append(node("p", "Для цієї дисципліни немає структурованих результатів навчання."));
  content.append(outcomes);

  if (entry.score !== undefined) {
    const score = node("section", "", "detail-section");
    score.append(node("h3", `Оцінка ${scoreNumber(entry.score * 100, 2)} / 100`),
      node("p", `${topicRoles[entry.topic_role]} · Відповідність напряму ${percent(entry.components.topic)} · ${readiness(entry)}`),
      node("p", "Якщо початковий рівень навички невідомий, результат навчання враховується частково. Підтверджені вступні вимоги перевіряються окремо."));
    const breakdown = node("dl", "", "weights");
    for (const [component, contribution] of Object.entries(entry.weighted_contributions)) {
      const row = node("div");
      const points = contribution * 100;
      row.append(node("dt", scoreLabels[component]), node("dd", `${points >= 0 ? "+" : ""}${scoreNumber(points, 1)} б.`));
      breakdown.append(row);
    }
    score.append(breakdown);
    evidence.append(score);
    const topics = entry.topic_signals.map(({ concept, role, strength, fields }) =>
      `${skillLabel(concept)} · ${topicRoles[role]} · збіг ${percent(strength)} · ${fields.map(evidenceLabel).join(", ")}`);
    if (topics.length) evidence.append(detailBlock("Тематичні збіги", topics));
  }
  content.append(requirementSection(entry));
  if (entry.semester_comparison?.length) content.append(semesterComparison(entry));
  if (metadata?.revision?.sources?.length) {
    evidence.append(detailBlock("Джерела в силабусах", metadata.revision.sources.map(s =>
      [s.file, s.pages?.length && `с. ${s.pages.join(", ")}`, s.sections?.join(" · ") || s.section].filter(Boolean).join(" · "))));
  }
  content.append(evidence);
  dialog.scrollTop = 0;
  if (!dialog.open) dialog.showModal();
}

function cardList(items, caption) {
  const list = node("div", "", "course-list");
  list.append(...items.map((entry) => courseCard(entry, caption(entry))));
  return list;
}

function disclosure(title, items, caption, expanded = false) {
  const details = node("details", "", "disclosure");
  details.open = expanded;
  details.append(node("summary", `${title} · ${items.length}`), cardList(items, caption));
  return details;
}

const thesisIdeas = {
  "data-science": [
    ["Прогнозування попиту за історичними даними", "Порівняйте просту базову модель із моделлю часових рядів. Для вимірювання похибки розділіть дані за часом.", /forecast|time.series|regression|прогноз|часов/iu],
    ["Порівняння моделей класифікації зображень", "Навчіть базову модель і нейронну мережу та проаналізуйте їхні помилки на окремій тестовій вибірці.", /image|computer vision|neural|зображен|нейрон/iu],
    ["Класифікація українськомовних текстів", "Підготуйте розмічену вибірку, порівняйте способи представлення тексту та визначте точність і повноту для кожного класу.", /text|nlp|natural.language|текст/iu],
  ],
  "web-development": [
    ["Доступний планувальник навчання", "Розробіть інтерфейс із підтримкою клавіатури. Перевірте навігацію, форми та вигляд на мобільних пристроях.", /front.end|accessib|html|css|клієнтськ/iu],
    ["API для запису на дисципліни", "Змоделюйте дисципліни й записи, реалізуйте API з перевіркою прав доступу та протестуйте конфлікти запису.", /back.end|node.js|database|spring|rest|баз[аи] дан/iu],
    ["Пошук дисциплін із клієнтською та серверною частинами", "Під’єднайте пошуковий інтерфейс до сервера й виміряйте швидкодію на реалістичному каталозі.", /web.development|web.application|веб.застос|javascript|search/iu],
  ],
  embedded: [
    ["Реєстратор показань датчика в реальному часі", "Зчитайте показання датчика мікроконтролером і виміряйте затримку вибірки, коливання часових інтервалів та енергоспоживання.", /microcontroller|hardware interface|sens[oe]r|rtos|мікроконтролер|датчик/iu],
    ["Шлюз збору даних на вбудованому Linux", "Запустіть службу на пристрої з Linux, зберіть дані через послідовний інтерфейс і перевірте відновлення після розриву мережі.", /linux|serial|system.programming|системн.*програм/iu],
    ["Прототип енергоощадної телеметричної мережі", "Передавайте показання з вузла датчиків і порівняйте доставку пакетів та витрати заряду за різних налаштувань передавання.", /iot|mqtt|wireless|lpwan|інтернет речей/iu],
  ],
};

function renderThesis() {
  const branch = node("section", "", "map-stage thesis-stage");
  const heading = node("div", "", "map-heading");
  heading.append(node("h3", "Дипломна робота"), node("span", "Ідеї проєктів"));
  const projects = node("div", "", "map-branch thesis-branch");
  const roadmapCourses = plan.terms.flatMap(term => isDataScience() ? term.electives : term.suggested_path);
  for (const [title, description, relevant] of thesisIdeas[isDataScience() ? "data-science" : plan.profile.topic]) {
    const best = roadmapCourses.map(course => {
      const match = [course.title, ...course.outcomes.filter(item => isDataScience() || item.importance === "core").map(item => item.skill)]
        .filter(text => relevant.test(text)).length;
      return { course, match };
    }).filter(item => item.match).sort((a, b) => b.match - a.match || (b.course.term_utility?.score ?? b.course.score ?? 0) - (a.course.term_utility?.score ?? a.course.score ?? 0))[0]?.course;
    const idea = node("details", "", "map-item thesis-idea");
    idea.append(node("summary", title), node("p", description));
    if (best) {
      const link = node("button", `${courseTitle(best)} · Семестр ${best.semester ?? best.comparison_semester}`, "link-button");
      link.addEventListener("click", () => isDataScience() ? showDSCourse(best) : showCourse(best));
      idea.append(node("p", "Пов’язана дисципліна у вашому плані", "thesis-source"), link);
    }
    projects.append(idea);
  }
  branch.append(heading, projects);
  return branch;
}

function renderMapPreparation(terms) {
  const affected = terms.flatMap(term => term.suggested_path);
  const skills = new Map();
  for (const course of affected) {
    for (const gap of course.preparation) {
      const found = skills.get(gap.skill_id);
      if (found) found.courses.push(course);
      else skills.set(gap.skill_id, { gap, courses: [course] });
    }
  }
  const unknown = affected.filter(course => course.readiness_status === "unknown");
  const section = node("div", "", "map-preparation");
  if (!skills.size && !unknown.length) return section;
  const details = node("details", "", "map-prep-card");
  const counts = [];
  if (skills.size) counts.push(countLabel(skills.size, "навичка", "навички", "навичок"));
  if (unknown.length) counts.push(`перевірити ${countLabel(unknown.length, "дисципліну", "дисципліни", "дисциплін")}`);
  details.append(node("summary", `Підготовка до цього курсу навчання · ${counts.join(", ")}`));
  const list = node("ul");
  for (const {gap, courses} of skills.values()) {
    const row = node("li");
    row.append(node("strong", skillLabel(gap.skill)),
      node("p", gap.provider ? `Можливе джерело — ${sourceLabel(gap.provider)}`
        : gap.status === "conditional" ? "Залежить від завершення попередньої дисципліни. Перегляньте джерела навички в картці."
          : "Перевірте свій рівень або опануйте навичку самостійно."));
    for (const course of courses) {
      const link = node("button", `${courseTitle(course)} · Семестр ${course.comparison_semester}`, "link-button");
      link.addEventListener("click", () => showCourse(course));
      row.append(link);
    }
    list.append(row);
  }
  for (const course of unknown) {
    const row = node("li", "Вступні вимоги для перевірки");
    const link = node("button", `${courseTitle(course)} · Семестр ${course.comparison_semester}`, "link-button");
    link.addEventListener("click", () => showCourse(course));
    row.append(link);
    list.append(row);
  }
  details.append(list);
  section.append(details);
  return section;
}

function readyLabel(course) {
  const reliesOnProjection = course.requirements.some(requirement =>
    requirement.importance === "required" && (requirement.starting_level ?? 0) < requirement.required_level
  );
  return reliesOnProjection ? "Вступні навички очікуються" : "Вступні вимоги виконано";
}

function timingLabel(course) {
  if (course.availability === "suggested") return `Запропонований семестр ${course.comparison_semester}`;
  if (course.availability === "unconfirmed") return "Семестр потребує підтвердження";
  if (course.availability === "scheduled" && course.kind === "elective") return `Підтверджений семестр ${course.comparison_semester}`;
  return course.comparison_semester ? `Семестр ${course.comparison_semester}` : "";
}

function courseNode(course) {
  const kind = course.kind === "mandatory" ? "Обов’язкова" :
    course.availability === "suggested" ? "Вибіркова · запропонований семестр" : "Вибіркова · підтверджений семестр";
  const status = course.readiness_status === "ready" ? readyLabel(course) : readinessLabels[course.readiness_status];
  const card = courseCard(course, kind, true);
  card.classList.add("map-course");
  const state = node("span", status, "entry-status");
  state.dataset.readiness = course.readiness_status;
  card.append(state);
  return card;
}

function renderMapSemester(term) {
  const semester = node("section", "", "map-semester");
  const heading = node("h4", `Семестр ${term.semester}`);
  heading.id = `map-semester-${term.semester}`;
  semester.setAttribute("aria-labelledby", heading.id);
  semester.append(heading);
  const courses = term.suggested_path;
  const shown = new Set(courses.map(course => course.course_id));
  if (!courses.length) semester.append(node("p", "На цей семестр рекомендацій немає.", "map-empty"));
  if (roadmapLayout === "map" && courses.length > 1) {
    const more = node("details", "", "more-courses");
    const count = courses.length - 1;
    more.append(node("summary", `Ще ${countLabel(count, "рекомендація", "рекомендації", "рекомендацій")}`), ...courses.slice(1).map(courseNode));
    semester.append(courseNode(courses[0]), more);
  } else semester.append(...courses.map(courseNode));

  const compared = new Map();
  for (const course of [...term.mandatory, ...term.other_ready, ...term.after_preparation, ...term.elective_candidates]) {
    if (!shown.has(course.course_id) && !compared.has(course.course_id)) compared.set(course.course_id, course);
  }
  if (compared.size) semester.append(disclosure("Інші дисципліни", [...compared.values()], course =>
    [course.kind === "mandatory" ? "Обов’язкова дисципліна" : "Вибіркова дисципліна", timingLabel(course)].filter(Boolean).join(" · ")));
  return semester;
}

const dsStatus = {
  ready: "Вступні вимоги виконано",
  conditional: "Готовність за умовами прогнозу",
  preparation: "Потрібна підготовка",
  unknown: "Готовність невідома",
};
const dsFactors = {coverage:"Покриття прогалин",theme:"Тематика",unlocks:"Підготовка до наступних дисциплін",readiness:"Готовність",evidence:"Якість доказів"};
const dsTargets = {python:"Python і програмування",linear_algebra:"Лінійна алгебра",calculus:"Математичний аналіз та оптимізація",probability:"Теорія ймовірностей",statistics:"Статистика",sql:"SQL та отримання даних",preparation:"Підготовка даних",eda:"Розвідувальний аналіз і візуалізація",ml:"Машинне навчання",evaluation:"Оцінювання моделей",reproducibility:"Відтворюваність",project:"Практичний проєкт",specialization:"Спеціалізація",engineering:"Інженерне застосування"};
const dsReasons = {
  "student choice":"Вибір студента", selected:"Обрано до річного набору",
  "unknown course evidence":"Бракує документованого профілю дисципліни",
  "no documented useful contribution":"Бракує документованого корисного внеску",
  "documented target gap":"Документований внесок у цільові навички",
  "verified prerequisite provider":"Підтверджене джерело вступних навичок",
  "grounded domain":"Домен підтверджено результатами навчання",
  "no additional goal or scoped provider contribution":"Додатковий внесок відсутній або перекривається набором",
  "below marginal utility threshold":"Додаткова корисність нижча за поріг",
  "annual capacity or lower utility than chosen set":"Ліміт року або нижча корисність порівняно з обраним набором",
  "input profile is missing":"Бракує вступного профілю",
  "excluded by student":"Вилучено студентом",
  "no remaining scoped semester":"Немає доступного семестру в межах програми",
  completed:"Уже пройдено",
};
const dsTaskExamples = {
  python_basics:"Напишіть невеликий Python-скрипт із функціями, колекціями та читанням файлу.",
  python_programming:"Реалізуйте й налагодьте програму Python із функціями, колекціями та введенням/виведенням.",
  probability_theory:"Розв’яжіть задачі на умовну ймовірність, формулу Баєса та розподіли.",
  probability_statistics:"Обчисліть ймовірності, описові статистики та виконайте базову перевірку гіпотези.",
  programming_fundamentals:"Реалізуйте алгоритм зі змінними, розгалуженнями, циклами та функціями.",
  linear_algebra:"Практикуйте операції з матрицями, векторами та розв’язання систем рівнянь.",
  calculus:"Обчисліть похідні та інтеграли, поясніть градієнт.",
  mathematical_analysis:"Розв’яжіть задачі на диференціювання та інтегрування функцій однієї й багатьох змінних.",
  higher_mathematics:"Практикуйте операції з матрицями та векторами, диференціювання й інтегрування.",
  database_basics:"Створіть невелику реляційну схему та виконайте SQL-запити.",
  basic_sql_querying:"Напишіть SELECT, WHERE і ORDER BY для невеликого реляційного набору даних.",
  algorithms_and_data_structures:"Реалізуйте пошук, сортування та базові структури даних.",
  machine_learning_basics:"Навчіть невелику модель та поясніть метрики перевірки.",
};
function isDataScience() { return plan?.planner === "data-science-v1"; }
function idTitle(id) { return plan.course_titles[id]?.uk || id; }
function dsReason(value) { return String(value || "").split("; ").map(reason => dsReasons[reason] || reason).join(" · "); }
function dsLevel(value) { return `${value ?? 0}/4`; }
const dsSkillLabels = {
  algorithms_and_computation_methods:"Алгоритми та методи обчислень",algorithms_and_computation:"Алгоритми та методи обчислень",algorithms_computation_methods:"Алгоритми та методи обчислень",algorithm_theory_basics:"Основи теорії алгоритмів",computer_networks_fundamentals:"Основи комп’ютерних мереж",operating_systems_fundamentals:"Основи операційних систем",fundamental_algorithm_structures:"Лінійні, розгалужені та циклічні алгоритми",iterative_approximate_algorithms:"Ітераційні алгоритми наближених обчислень",algorithm_complexity_analysis:"Аналіз складності алгоритмів",school_mathematics:"Шкільна математика",
  python_programming:"Програмування мовою Python",python_basics:"Основи Python",exception_handling:"Обробка винятків",file_io_operations:"Робота з файлами",regular_expressions:"Регулярні вирази",data_structures_manipulation:"Робота зі структурами даних",programming_fundamentals:"Основи програмування",probability_statistics:"Теорія ймовірностей і статистика",data_preprocessing:"Попередня обробка даних",data_cleaning:"Очищення даних",tabular_data_processing:"Обробка табличних даних",data_manipulation_pandas:"Обробка даних у Pandas",model_hyperparameter_tuning:"Налаштування гіперпараметрів моделей",exploratory_data_analysis:"Розвідувальний аналіз даних",end_to_end_data_science_project:"Комплексний проєкт Data Science",reproducible_experiment_configuration:"Налаштування відтворюваного експерименту",sql_joins_and_aggregation:"З’єднання та агрегування в SQL",model_evaluation:"Оцінювання моделей",machine_learning_algorithms:"Алгоритми машинного навчання",
};
function dsSkill(value) { return dsSkillLabels[value] || skillLabel(value || ""); }
function dsWeighted(coverage) {
  const weights = plan.target_competencies;
  return weights.reduce((sum,c) => sum + c.priority * (coverage[c.id] || 0),0) / weights.reduce((sum,c) => sum+c.priority,0);
}
function dsCondition(value) {
  let m;
  if ((m = value.match(/^complete-elective:(.*):S(\d+)$/))) return `Завершення «${idTitle(m[1])}» у семестрі ${m[2]}`;
  if ((m = value.match(/^prepare:(.*):([^:]+):(\d+):before-S(\d+)$/))) return `Опанувати ${dsSkill(m[2])} до рівня ${m[3]}/4 перед семестром ${m[4]} для «${idTitle(m[1])}»`;
  if ((m = value.match(/^verify:(.*):([^:]+)$/))) return `Перевірити вступну вимогу ${dsSkill(m[2])} для «${idTitle(m[1])}»`;
  if (value.startsWith("verify-course:")) return `Уточнити вступний профіль «${idTitle(value.slice(14))}»`;
  if (value.startsWith("confirm-in-progress:")) return `Підтвердити проходження «${idTitle(value.slice(20))}»`;
  return value;
}
function dsAvailability(entry) {
  if (entry.availability === "mandatory") return "Обов’язкова дисципліна";
  const group=entry.group || plan.courses[entry.course_id]?.group;
  const caption=group ? `Вибіркова · ${group}` : "Вибіркова";
  if (entry.availability === "confirmed") return `${caption} · підтверджений семестр ${entry.semester}`;
  if (entry.availability === "suggested") return `${caption} · запропонований семестр ${entry.semester}`;
  return entry.dates?.length ? `${caption} · доступні семестри ${entry.dates.join(", ")}` : caption;
}
function dsActualCard(id) {
  return plan.terms.flatMap(t => [...t.electives,...t.mandatory]).find(c => c.course_id===id);
}
function dsCard(entry, caption = "", map = false) {
  const button = node("button", "", `course-card${map ? " map-course ds-map-course" : " ds-course-card"}`);
  button.type="button";
  button.dataset.courseId=entry.course_id;
  const copy=node("span","","course-copy");
  if (entry.learning_step) copy.append(node("span",`Крок ${entry.learning_step.step}`,"ds-step-number"));
  copy.append(node("strong",courseTitle(entry)),node("span",caption || dsAvailability(entry)));
  button.append(copy);
  const review = entry.annual_review || (entry.retrieval ? entry : null);
  if (review && entry.availability!=="mandatory") {
    const score = entry.term_utility?.score ?? review.score;
    if (typeof score === "number") button.append(node("span",`${Math.round(score*100)} / 100`,"course-score"));
  }
  if (entry.status) {
    const state=node("span",dsStatus[entry.status],"entry-status");
    state.dataset.readiness=entry.status;
    button.append(state);
  } else if (entry.reason) {
    const state=node("span",dsReason(entry.reason),"entry-status ds-reason");
    button.append(state);
  }
  button.addEventListener("click",()=>showDSCourse(entry));
  return button;
}
function dsCardList(entries) {
  const list=node("div","","course-list");
  list.append(...entries.map(entry=>dsCard(entry)));
  return list;
}
function dsEvidence(title,values) {
  const box=node("details","","ranking-details ds-evidence");
  box.append(node("summary",title));
  const list=node("ul");
  for (const value of values) list.append(node("li",value));
  box.append(list);
  return box;
}
function dsFactSource(fact) {
  if (!fact) return "Джерела потрібного рівня немає";
  return [fact.courses?.length ? fact.courses.map(idTitle).join(" + ") : "Самозвіт",`Рівень ${dsLevel(fact.level)}`,fact.term ? `Семестр ${fact.term}` : "",fact.conditions?.length ? fact.conditions.map(dsCondition).join("; ") : ""].filter(Boolean).join(" · ");
}
function dsRequirementSection(entry, requirements) {
  const section=node("section","","detail-section");
  section.append(node("h3","Вступні вимоги"));
  if (!requirements.length) section.append(node("p","У каталозі немає підтвердженого вступного профілю."));
  for (const r of requirements) {
    const item=node("div","","requirement");
    item.append(node("strong",r.label_uk || dsSkill(r.skill)),node("p",`${importanceLabels[r.importance] || r.importance} · Потрібно ${dsLevel(r.level)}${r.verified ? "" : " · Потребує перевірки"}`));
    if (r.normalization_notes?.length) {
      const normalized=node("details","","ds-evidence"); normalized.append(node("summary","Чому назви об’єднано"),node("p",`${(r.raw_labels || []).join(" · ")} (${(r.raw_ids || [r.raw_id]).join(", ")}) → ${r.label_uk || dsSkill(r.skill)}`));
      for (const note of r.normalization_notes) normalized.append(node("p",note));
      for(const src of r.source_records || []) normalized.append(node("p",`${src.label} · ${dsLevel(src.level)} · ${src.raw_mentions.join(", ")}`));
      item.append(normalized);
    }
    if (r.current_level!==undefined) {
      item.append(node("p",`Строго ${dsLevel(r.strict_level)} · За умовами ${dsLevel(r.current_level)}${r.gap ? ` · Бракує ${r.gap}` : ""}`,r.gap ? "requirement-gap" : "requirement-met"));
      if (r.support) {
        item.append(node("p",dsFactSource(r.support)));
        if (r.support.rules?.length || r.support.source_levels?.length) {
          const box=node("details","","ds-evidence"); box.append(node("summary","З яких документованих результатів визначено рівень"));
          for (const [source,skill,level] of r.support.source_levels || []) box.append(node("p",`${source ? idTitle(source) : "Самозвіт"} · ${dsSkill(skill)} · ${dsLevel(level)}`));
          if(r.support.rules?.length) box.append(node("p",`Правило покриття · ${r.support.rules.join(" · ")}. Рівень обмежено правилом та найнижчим потрібним вихідним результатом.`));
          item.append(box);
        }
      } else if (r.importance==="required") item.append(node("p","Підтвердженого джерела потрібного рівня до цього семестру немає.","requirement-gap"));
    }
    if (r.review_candidates?.length) {
      const box=node("details","","ds-evidence"); box.append(node("summary","Схожі навички для ручної перевірки"),node("p","Семантична подібність є підказкою для перевірки доказів."));
      for (const c of r.review_candidates) box.append(node("p",`${dsSkill(c.skill_id)} · E5 ${scoreNumber(c.similarity,3)} · ${c.available_before_term ? "Є в профілі до семестру" : "Лише кандидат із каталогу"} · ${c.support ? dsFactSource(c.support) : idTitle(c.source_course)}`));
      item.append(box);
    }
    if (r.evidence?.length) item.append(dsEvidence("Докази вступної вимоги",r.evidence));
    if (r.support?.evidence?.length) item.append(dsEvidence("Докази рівня",r.support.evidence));
    section.append(item);
  }
  return section;
}
function dsOutcomeSection(entry) {
  const section=node("section","","detail-section");
  section.append(node("h3","Документовані вихідні навички"));
  const outcomes=entry.outcomes || plan.course_graph?.[entry.course_id]?.outcomes || [];
  if (!outcomes.length) section.append(node("p","Документованих рівнів результатів навчання немає."));
  for (const o of outcomes) {
    const detail=node("details","","requirement ds-outcome");
    const level=o.documented_level ?? o.level;
    detail.append(node("summary",`${dsSkill(o.skill)} · ${dsLevel(level)}`));
    if (o.scenario_before!==undefined) {
      detail.append(node("p",`Строго ${dsLevel(o.strict_before)} → ${dsLevel(o.strict_after)} · За умовами ${dsLevel(o.scenario_before)} → ${dsLevel(o.scenario_after)}`));
      detail.append(node("p",o.credited_this_term ? (o.conditional ? "Результат за умови завершення та виконання передумов." : "Результат після завершення за строгим прогнозом.") : `Результат очікується після семестру ${entry.end_term}.`));
    } else detail.append(node("p","Документований результат доступної дисципліни."));
    if (o.conditions?.length) detail.append(detailBlock("Умови",o.conditions.map(dsCondition)));
    if (o.raw_ids?.length) detail.append(node("p",`ID джерела ${o.raw_ids.join(" + ")}`));
    if (o.rules?.length) detail.append(node("p",`Правило покриття ${o.rules.join(" · ")}`));
    if (o.evidence?.length) detail.append(detailBlock("Докази",o.evidence));
    section.append(detail);
  }
  return section;
}
function dsRanking(entry) {
  const annual=entry.annual_review || (entry.retrieval ? entry : null);
  if (!annual) return null;
  const current=entry.term_utility || annual;
  const section=node("details","","ranking-details");
  section.append(node("summary","Оцінка, пошук і причини вибору"),node("p",dsReason(annual.reason)),node("p",`Річна корисність ${scoreNumber(annual.score*100,1)} / 100 · За оцінкою поточного семестру ${scoreNumber(current.score*100,1)} / 100`));
  const weights=node("dl","","weights");
  for (const [k,v] of Object.entries(current.factors || {})) {
    const row=node("div");
    row.append(node("dt",`${dsFactors[k] || k} · ${percent(v)}`),node("dd",`${scoreNumber((current.weighted?.[k]||0)*100,1)} б.`));
    weights.append(row);
  }
  section.append(weights);
  const ret=current.retrieval || annual.retrieval;
  if (ret) {
    section.append(node("h3","Канали пошуку"),node("p",`Граф ${scoreNumber(ret.graph,3)} · Домен ${scoreNumber(ret.domain,3)} · RRF ${scoreNumber(ret.rrf,5)}`),node("p",dsReason(ret.gate_reason)));
    const channels={graph:"Граф",domain:"Домен",dense:"E5"};
    section.append(detailBlock("Ранги та внески RRF",Object.entries(ret.ranks).map(([k,v])=>`${channels[k]||k} · місце ${v} · внесок ${scoreNumber(ret.contributions[k],5)}`)));
    if (ret.semantic) section.append(node("p",`E5 · косинусна подібність ${scoreNumber(ret.semantic.similarity,3)}. Семантичний збіг використовується для ранжування.`),node("p",ret.semantic.query,"list-copy"));
  }
  if (annual.readiness_by_date) section.append(detailBlock("Готовність за доступними датами",Object.entries(annual.readiness_by_date).map(([t,r])=>`Семестр ${t} · ${dsStatus[r.status]} · прогалин ${r.missing}`)));
  if (current.unlocks?.length) section.append(detailBlock("Майбутні дисципліни",current.unlocks.map(([i,s,l])=>`${idTitle(i)} · ${dsSkill(s)} · ${dsLevel(l)}`)));
  return section;
}
function dsPrepItem(p, includeCourse=true) {
  const row=node("article","","ds-prep-item");
  const deadline=p.deadline < plan.profile.start ? "До початку навчального плану" : `До кінця семестру ${p.deadline}`;
  row.append(node("strong",`${dsSkill(p.skill)} · ${dsLevel(p.level)}`),node("p",`${deadline} · Строго ${dsLevel(p.strict_level)} · За умовами ${dsLevel(p.current_level)}`),node("p",dsTaskExamples[p.skill] || `Підтвердьте ${dsSkill(p.skill)} на рівні ${dsLevel(p.level)} практичною вправою або наявними результатами.`));
  if (includeCourse && p.dependent_course_id) {
    const card=dsActualCard(p.dependent_course_id);
    const link=node("button",`Для «${idTitle(p.dependent_course_id)}» · семестр ${p.before_term}`,"link-button");
    link.type="button";
    link.onclick=()=>card && showDSCourse(card);
    row.append(link);
  }
  if (p.providers?.length) row.append(dsEvidence("Заплановані джерела навички",p.providers.map(x=>`${idTitle(x.course_id)} · семестр ${x.term} · ${x.timely ? "до дедлайну" : "після дедлайну"}`)));
  return row;
}
const dsStepReasons={prior_documented_provider:"Після документованих вступних навичок",foundation_before_specialization:"Базові навички перед спеціалізацією",independent_by_utility:"Незалежний крок за корисністю навчання",confirmed_offering:"Дата підтверджена розкладом",student_choice:"Дата за вибором студента"};
function dsStepDetails(step) {
  const section=node("section","","detail-section ds-step-details");
  section.append(node("h3",`Крок ${step.step} · семестр ${step.semester}`),node("p",dsStepReasons[step.reason]));
  if(step.previous_course_id) section.append(node("p",`Попередній навчальний крок — ${idTitle(step.previous_course_id)}.`));
  for(const d of step.dependencies) {
    const kind=d.kind==="prerequisite" ? (d.credit==="same_term_no_credit" ? "Той самий семестр · зарахування після завершення" : `${d.credit==="conditional"?"Умовне":"Підтверджене"} джерело вступної навички`) : "Педагогічна послідовність";
    section.append(node("p",`${idTitle(d.course_id)} · семестр ${d.term} · ${kind}${d.skill ? ` · ${dsSkill(d.skill)} ${dsLevel(d.required_level)}` : ""}`));
  }
  if(step.parallel_with?.length) section.append(node("p",`Незалежні теми в цьому ж семестрі: ${step.parallel_with.map(idTitle).join(" · ")}.`));
  return section;
}
function dsLearningPath(year) {
  const record=plan.years.find(y=>y.year===year);
  if(!record?.sequence?.length) return node("div");
  const section=node("section","","ds-learning-path");
  section.append(node("h4","Навчальна послідовність"),node("p","Кроки показують, що вивчати раніше. Дисципліни одного семестру можуть викладатися паралельно; результати зараховуються після його завершення.","list-copy"));
  const list=node("ol","","ds-learning-steps");
  for(const step of record.sequence) {
    const li=node("li"); const button=node("button","","ds-learning-card"); button.type="button";
    const body=node("span","","ds-learning-copy"); body.append(node("strong",idTitle(step.course_id)),node("span",`Семестр ${step.semester} · ${dsStepReasons[step.reason]}`));
    const timely=step.dependencies.find(d=>d.kind==="prerequisite" && d.term>=year*2-1 && d.term<step.semester);
    if(timely) body.append(node("span",`Після «${idTitle(timely.course_id)}» · семестр ${timely.term}`,"ds-learning-source"));
    else if(step.parallel_with?.length) body.append(node("span","Незалежні теми можливі паралельно","ds-learning-source"));
    button.append(node("span",String(step.step),"ds-step-badge"),body); button.onclick=()=>showDSCourse(dsActualCard(step.course_id)); li.append(button); list.append(li);
  }
  section.append(list); return section;
}
function showDSCourse(entry) {
  dialog.dataset.planner="ds";
  const content=byId("course-details");
  const metadata=plan.courses[entry.course_id];
  const title=node("h2",courseTitle(entry)); title.id="course-title";
  content.replaceChildren(node("p",dsAvailability(entry),"course-context"),title,node("p",metadata?.description || "Докладний опис дисципліни в каталозі відсутній.","course-description"));
  if (entry.status) content.append(node("p",`${dsStatus[entry.status]}${entry.entry_term!==entry.end_term ? ` · Семестри ${entry.entry_term}–${entry.end_term}` : ""}`,"placement-note"));
  else content.append(node("p",dsReason(entry.reason),"placement-note"));
  if (entry.availability!=="mandatory") {
    const restore=entry.reason==="excluded by student";
    const selected=Boolean(entry.availability==="suggested" || entry.availability==="confirmed");
    if (restore || selected) {
      const button=node("button",restore ? "Повернути до доступного вибору" : "Вилучити з навчального плану","ds-action");
      button.type="button";
      button.onclick=()=>{ const i=entry.course_id.normalize("NFC"); const values=new Set(currentExclusions()); if (restore) values.delete(i); else values.add(i); exclusions[scopeKey()]=[...values]; dialog.close(); update(); };
      content.append(button);
    }
  }
  if(entry.learning_step) content.append(dsStepDetails(entry.learning_step));
  content.append(dsRequirementSection(entry,entry.requirements || plan.course_graph?.[entry.course_id]?.requirements || []),dsOutcomeSection(entry));
  if (entry.conditions?.length) content.append(detailBlock("Умови прогнозу",entry.conditions.map(dsCondition)));
  if (entry.preparation?.length) {
    const section=node("section","","detail-section"); section.append(node("h3","Підготовка до вступу"),...entry.preparation.map(p=>dsPrepItem(p,false))); content.append(section);
  }
  const ranking=dsRanking(entry); if (ranking) content.append(ranking);
  if (metadata?.revision?.sources?.length) content.append(dsEvidence("Джерела в силабусах",metadata.revision.sources.map(s=>[s.file,s.pages?.length && `с. ${s.pages.join(", ")}`,s.sections?.join(" · ")||s.section].filter(Boolean).join(" · "))));
  dialog.scrollTop=0; if (!dialog.open) dialog.showModal();
}
function dsCoverageSummary(showDetails=true) {
  const section=node("div","","ds-coverage");
  const stats=node("div","","ds-coverage-grid");
  for (const [label,value] of [["Початкові навички",plan.profile.strict_coverage],["Строгий прогноз до завершення",plan.final.strict_coverage],["Умовний прогноз до завершення",plan.final.scenario_coverage]]) {
    const card=node("div","","ds-coverage-stat"); card.append(node("span",label),node("strong",percent(dsWeighted(value)))); stats.append(card);
  }
  section.append(stats,node("p","Строгий прогноз враховує підтверджені вступні вимоги. Умовний додає результат запланованих вибіркових дисциплін за умови їх завершення й підготовки.","list-copy"));
  if (showDetails) {
    const details=node("details","","disclosure ds-coverage-detail"); details.append(node("summary","Покриття цільових компетенцій Data Science"));
    for (const c of plan.target_competencies) {
      const row=node("div","","ds-target-row"); row.append(node("strong",dsTargets[c.id]||c.title),node("span",`Старт ${percent(plan.profile.strict_coverage[c.id])} · Строго ${percent(plan.final.strict_coverage[c.id])} · Умовно ${percent(plan.final.scenario_coverage[c.id])}`)); details.append(row);
    }
    section.append(details);
  }
  return section;
}
function renderDSSemester(term) {
  const section=node("section","","map-semester ds-semester");
  section.append(node("h4",`Семестр ${term.semester}`));
  section.append(node("p",`Вибіркові · ${term.electives.length} з ${quota(term.semester)}`,"ds-lane-label"));
  if (term.electives.length) section.append(...term.electives.map(c=>dsCard(c,"",true)));
  else section.append(node("p",term.preparation_before_next.length ? "Вибіркових не заплановано. Є підготовка до наступних дисциплін." : term.empty_reason?.startsWith("No remaining") ? "У каталозі немає доступних вибіркових дисциплін для цього семестру." : "Додаткові корисні вибіркові не обрано для цього семестру.","map-empty"));
  if (term.mandatory.length) {
    const details=node("details","","disclosure ds-mandatory"); details.open=roadmapLayout==="list";
    details.append(node("summary",`Обов’язкові дисципліни · ${term.mandatory.length}`),dsCardList(term.mandatory)); section.append(details);
  }
  section.append(node("p",`Покриття цілі після семестру · строго ${percent(dsWeighted(term.exit.strict_coverage))} · умовно ${percent(dsWeighted(term.exit.scenario_coverage))}`,"ds-term-coverage"));
  return section;
}
function renderDSYearDetails(year,terms) {
  const section=node("section","","map-preparation ds-year-details");
  const prep=[...(terms[0].semester===plan.profile.start ? plan.profile.preparation_before_start : []),...terms.flatMap(t=>t.preparation_before_next)];
  if (prep.length) {
    const box=node("details","","map-prep-card"); box.append(node("summary",`Підготовка · ${prep.length} завдань`),...prep.map(p=>dsPrepItem(p))); section.append(box);
  }
  const record=plan.years.find(y=>y.year===year);
  const alternatives=record.candidates.filter(c=>!c.assigned);
  if (alternatives.length) {
    const box=node("details","","disclosure ds-alternatives"); box.append(node("summary",`Інші доступні вибіркові · ${alternatives.length}`),dsCardList(alternatives)); section.append(box);
  }
  return section;
}
function renderDSLists() {
  const prep=[...plan.profile.preparation_before_start,...plan.terms.flatMap(t=>t.preparation_before_next)];
  const excluded=plan.excluded.filter(x=>x.reason==="excluded by student");
  const options=plan.years.flatMap(y=>y.candidates.map(c=>c.assigned ? dsActualCard(c.course_id) : c));
  byId("tab-preparation").querySelector("span").textContent=prep.length;
  byId("tab-electives").querySelector("span").textContent=options.length+excluded.length;
  const groups=node("div");
  for (const deadline of [...new Set(prep.map(p=>p.deadline<plan.profile.start ? 0:p.deadline))].sort((a,b)=>a-b)) {
    const section=node("section","","panel ds-prep-group"); section.append(node("h3",deadline ? `До кінця семестру ${deadline}` : "До початку навчального плану"),...prep.filter(p=>(p.deadline<plan.profile.start?0:p.deadline)===deadline).map(p=>dsPrepItem(p))); groups.append(section);
  }
  byId("view-preparation").replaceChildren(listHeading("Підготовка за дедлайнами"),node("p","Завдання потрібні для вступу до запланованих дисциплін. Підготовка залишається умовою прогнозу до підтвердження навички.","list-copy"),prep.length?groups:node("p","Немає запланованих завдань підготовки.","empty"));
  const filters=listHeading("Вибіркові дисципліни");
  const label=node("label","Пошук","filter"); const search=node("input"); search.type="search"; search.placeholder="Дисципліна або група"; label.append(search); filters.append(label);
  const results=node("div");
  function updateList() {
    const query=search.value.trim().toLocaleLowerCase();
    const matches=entries=>entries.filter(c=>`${courseTitle(c)} ${c.title} ${plan.course_titles[c.course_id]?.en||""} ${c.group||plan.courses[c.course_id]?.group||""} ${dsReason(c.reason)}`.toLocaleLowerCase().includes(query));
    results.replaceChildren();
    for (const [title,entries] of [["Обраний маршрут",options.filter(c=>c.status)],["Інші доступні дисципліни",options.filter(c=>!c.status)],["Вилучені з маршруту",excluded]]) {
      const rows=matches(entries); if (!rows.length) continue;
      results.append(node("h3",`${title} · ${rows.length}`,"ds-list-title"),dsCardList(rows));
    }
    if (!results.children.length) results.append(node("p","Дисциплін за цим запитом не знайдено.","empty"));
  }
  search.oninput=updateList;
  byId("view-electives").replaceChildren(filters,node("p","Річний набір містить до трьох осінніх і чотирьох весняних вибіркових. Відкрийте картку, щоб переглянути причини вибору або повернути вилучену дисципліну.","list-copy"),results); updateList();
}
function renderDSSkills() {
  const view=byId("all-skills"); const heading=listHeading("Підтверджені початкові навички"); const label=node("label","Пошук","filter"); const search=node("input"); search.type="search"; search.placeholder="Навичка або дисципліна"; label.append(search); heading.append(label);
  const grid=node("div","","starting-grid");
  function refresh() {
    const query=search.value.trim().toLocaleLowerCase();
    grid.replaceChildren();
    for (const [skill,level] of Object.entries(plan.profile.strict)) {
      const facts=plan.profile.sources[skill] || [];
      if (!`${skill} ${dsSkill(skill)} ${facts.flatMap(f=>f.courses).map(idTitle).join(" ")}`.toLocaleLowerCase().includes(query)) continue;
      const card=node("article","","panel starting-card"); card.append(node("strong",dsSkill(skill)),node("span",dsLevel(level),"course-score"));
      for (const fact of facts) { const details=node("details"); details.append(node("summary",dsFactSource(fact))); if(fact.evidence?.length) details.append(detailBlock("Докази",fact.evidence)); card.append(details); }
      grid.append(card);
    }
    if(!grid.children.length) grid.append(node("p","Навичок за цим запитом не знайдено.","empty"));
  }
  search.oninput=refresh; view.replaceChildren(heading,grid); refresh();
}
function renderDataScience() {
  const p=plan.profile;
  byId("catalog").textContent=`У каталозі ${countLabel(plan.catalog.count,"дисципліна","дисципліни","дисциплін")}`;
  byId("overview-meta").textContent=[byId("specialty").selectedOptions[0].textContent,departmentNames[p.department],p.variant,`${Math.ceil(p.start/2)}-й курс`].filter(Boolean).join(" · ");
  byId("overview-heading").textContent="Навчальний план · Наука про дані";
  const mode=plan.mode==="hybrid_graph" ? `Граф + E5 · ${plan.semantic_source==="precomputed-index" ? "локальний індекс" : "локальна модель"}` : "Графовий режим · E5 недоступний";
  byId("overview-description").textContent=`Від ${p.start}-го семестру · ${countLabel(plan.terms.length,"семестр","семестри","семестрів")} · ${mode}`;
  const notices=[];
  if(plan.mode!=="hybrid_graph") notices.push("Семантичний індекс або модель E5 недоступні. Розраховано за графом і доменами.");
  const expected=Array.from({length:Math.max(0,p.start-3)},(_,i)=>quota(i+3)).reduce((a,b)=>a+b,0);
  if(p.completed_electives.length<expected) notices.push(`Історія вибіркових · ${p.completed_electives.length} із ${expected}.`);
  if(p.missing_profiles.length) notices.push(`Пройдені дисципліни без структурованого профілю · ${p.missing_profiles.length}.`);
  if(p.unknown_manual.length) notices.push(`Нерозпізнані навички — ${p.unknown_manual.join(", ")}.`);
  if(p.unscheduled_curriculum.length) notices.push(`Обов’язкові дисципліни без дати · ${p.unscheduled_curriculum.length}.`);
  byId("notice").textContent=notices.join(" "); byId("notice").hidden=!notices.length;
  byId("baseline-content").replaceChildren(dsCoverageSummary());
  renderRoadmap(); renderDSLists(); renderDSSkills(); renderCompletedElectives(); selectTab(byId("tab-roadmap"));
}

function renderRoadmap() {
  const view = byId("view-roadmap");
  const yearOf = term => term.year || Math.ceil(term.semester/2);
  const years = [...new Set(plan.terms.map(yearOf))];
  const rail = node("nav", "", "year-index");
  rail.setAttribute("aria-label", "Перейти до курсу або дипломної роботи");
  rail.append(node("h2", "Швидкий перехід"));
  function addStop(id, label) {
    const link = node("a", label);
    link.href = "#" + id;
    rail.append(link);
  }
  const main = node("div", "", "route-main");
  const toolbar = node("div", "", "route-toolbar");
  const title = node("h2", "Послідовність дисциплін");
  const switcher = node("div", "", "view-switch");
  switcher.setAttribute("role", "group");
  switcher.setAttribute("aria-label", "Вигляд навчального плану");
  for (const [mode, label] of [["map", "Мапа курсів"], ["list", "Список за семестрами"]]) {
    const button = node("button", label);
    button.type = "button";
    button.setAttribute("aria-pressed", String(mode === roadmapLayout));
    button.onclick = () => {
      if (roadmapLayout === mode) return;
      roadmapLayout = mode;
      renderRoadmap();
      view.querySelector('[aria-pressed="true"]').focus();
    };
    switcher.append(button);
  }
  toolbar.append(title, switcher);
  main.append(toolbar);
  if (isDataScience()) main.append(dsCoverageSummary());
  const route = node("div", "", "route " + roadmapLayout);
  for (const year of years) {
    const terms = plan.terms.filter(term => yearOf(term) === year);
    const stage = node("section", "", "map-year");
    const header = node("div", "", "year-band");
    const name = node("h3", `${year}-й курс`);
    name.id = `year-${year}`;
    name.tabIndex = -1;
    addStop(name.id, name.textContent);
    header.append(name, node("span", terms.length === 2 ? `Семестри ${terms[0].semester}–${terms[1].semester}` : `Семестр ${terms[0].semester}`));
    const lanes = node("div", "", "semester-lanes");
    lanes.append(...terms.map(isDataScience() ? renderDSSemester : renderMapSemester));
    stage.append(header);
    if(isDataScience()) stage.append(dsLearningPath(year),node("h4","Розміщення за семестрами","ds-academic-heading"));
    stage.append(lanes, isDataScience() ? renderDSYearDetails(year, terms) : renderMapPreparation(terms));
    route.append(stage);
  }
  const thesis = renderThesis();
  const thesisTitle = thesis.querySelector("h3");
  thesisTitle.id = "thesis";
  thesisTitle.tabIndex = -1;
  addStop("thesis", "Ідеї для дипломної роботи");
  route.append(thesis);
  main.append(route);
  const layout = node("div", "", "route-layout");
  layout.append(rail, main);
  view.replaceChildren(layout);
}

function renderLists() {
  const preparation = [];
  const scheduledElectives = [];
  const visited = new Set();
  for (const term of plan.terms) {
    for (const course of term.after_preparation) {
      preparation.push({ ...course, when: `Семестр ${term.semester}` });
    }
    for (const course of [...term.recommendations, ...term.other_ready, ...term.after_preparation]) {
      if (course.kind !== "elective" || visited.has(course.course_id)) continue;
      visited.add(course.course_id);
      scheduledElectives.push({ ...course, when: `Семестр ${term.semester}` });
    }
  }

  const proposed = new Map(plan.terms.flatMap(t => t.suggested_path.filter(item => item.availability === "suggested")
    .map(item => [item.course_id, item])));
  const unscheduled = plan.unscheduled_electives.map((course) => ({
    ...(proposed.get(course.course_id) || course),
    when: [course.year && `${course.year}-й курс`, course.group && `Група ${course.group}`, proposed.has(course.course_id) ? `Запропонований семестр ${proposed.get(course.course_id).comparison_semester}` : "Семестр ще не визначено"].filter(Boolean).join(" · "),
  }));
  preparation.push(...unscheduled.filter((item) => item.readiness_status !== "ready"));
  byId("tab-preparation").querySelector("span").textContent = preparation.length;
  byId("tab-electives").querySelector("span").textContent = scheduledElectives.length + unscheduled.length;
  byId("view-preparation").replaceChildren(
    listHeading("Що варто підготувати"),
    node("p", "Перегляньте, яких навичок бракує, та які суміжні навички й дисципліни можуть допомогти їх опанувати.", "list-copy"),
    preparation.length ? cardList(preparation, (item) => `${item.when} · ${readinessLabels[item.readiness_status]}`)
      : node("p", "Для цих дисциплін немає вступних вимог, які потрібно перевірити.", "empty"),
  );

  const options = scheduledElectives.concat(unscheduled);
  const filters = listHeading("Вибіркові дисципліни");
  const label = node("label", "Пошук", "filter");
  const search = node("input");
  search.type = "search";
  search.placeholder = "Дисципліна або група";
  label.append(search);
  filters.append(label);
  const results = node("div");
  function showElectives() {
    const query = search.value.trim().toLocaleLowerCase();
    const matches = options.filter((item) => `${courseTitle(item)} ${item.title} ${plan.course_titles[item.course_id]?.en || ""} ${item.when}`.toLocaleLowerCase().includes(query));
    results.replaceChildren(matches.length ? cardList(matches, (item) => `${item.when} · ${readinessLabels[item.readiness_status]}`)
      : node("p", options.length ? "За цим запитом вибіркових дисциплін не знайдено." : "Для цих початкових налаштувань відповідних вибіркових дисциплін не знайдено.", "empty"));
  }
  search.addEventListener("input", showElectives);
  byId("view-electives").replaceChildren(filters,
    node("p", "Планувальник пропонує вибіркові дисципліни в межах курсу, зазначеного в каталозі. Уточніть доступність під час запису.", "list-copy"), results);
  showElectives();
}

function listHeading(title) {
  const heading = node("div", "", "list-header");
  heading.append(node("h3", title));
  return heading;
}

function renderSkills() {
  const view = byId("all-skills");
  const heading = listHeading("Ваші початкові навички");
  const label = node("label", "Пошук", "filter");
  const search = node("input");
  search.type = "search";
  search.placeholder = "Навичка або дисципліна";
  label.append(search);
  heading.append(label);
  const results = node("div", "", "starting-grid");
  const updateSkills = () => {
    const query = search.value.trim().toLocaleLowerCase();
    const skills = plan.baseline_skills.filter((skill) =>
      `${skillLabel(skill.label)} ${skill.label} ${skill.sources.map(courseTitle).join(" ")}`.toLocaleLowerCase().includes(query));
    results.replaceChildren(...skills.map((skill) => {
      const card = node("article", "", "panel starting-card");
      card.append(node("strong", skillLabel(skill.label)), node("span", `${skill.level}/4`, "course-score"));
      for (const source of skill.sources) card.append(node("p", sourceLabel(source)));
      return card;
    }));
    if (!skills.length) results.append(node("p", "Початкових навичок за цим запитом не знайдено.", "empty"));
  };
  search.addEventListener("input", updateSkills);
  view.replaceChildren(heading, node("p", "Це оцінка рівнів на основі пройдених дисциплін і навичок, які ви додали. Відкрийте картку дисципліни, щоб порівняти свій рівень із вступними вимогами.", "list-copy"), results);
  updateSkills();
}

function renderCompletedElectives() {
  const section = byId("elective-history");
  const start = startTerm();
  section.hidden = start <= 3;
  const container = byId("history-terms");
  container.replaceChildren();
  if (!plan || section.hidden) return;
  const history = currentHistory();
  const used = new Set(Object.values(pastHistory()).flat());
  for (let term = 3; term < start; term++) {
    const ids = history[term] ||= [];
    const block = node("div", "", "history-term");
    const id = "history-term-" + term;
    const label = node("label", `Семестр ${term} · ${ids.length} з ${quota(term)}`);
    label.htmlFor = id;
    const chooser = node("select");
    chooser.id = id;
    chooser.disabled = ids.length >= quota(term);
    const placeholder = node("option", chooser.disabled ? "Ліміт на семестр вичерпано" : "Виберіть дисципліну");
    placeholder.value = "";
    chooser.append(placeholder);
    const list = node("ul", "", "selected-courses");
    for (const elective of plan.elective_options.filter(e => e.year === Math.ceil(term / 2))) {
      const title = elective.titles?.uk || elective.title;
      if (!used.has(elective.id)) {
        const option = node("option", title);
        option.value = elective.id;
        chooser.append(option);
      } else if (ids.includes(elective.id)) {
        const li = node("li", title);
        const remove = node("button", "×", "remove");
        remove.type = "button";
        remove.setAttribute("aria-label", `Прибрати «${title}» із ${term}-го семестру`);
        remove.onclick = () => { ids.splice(ids.indexOf(elective.id), 1); renderCompletedElectives(); byId(id).focus(); };
        li.append(remove);
        list.append(li);
      }
    }
    chooser.onchange = () => { if (chooser.value) ids.push(chooser.value); renderCompletedElectives(); byId(id).focus(); };
    block.append(label, chooser, list);
    container.append(block);
  }

}

function selectTab(current) {
  for (const tab of views) {
    const active = tab === current;
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    byId(tab.getAttribute("aria-controls")).hidden = !active;
  }
}

for (const tab of views) {
  tab.addEventListener("click", () => selectTab(tab));
  tab.addEventListener("keydown", (event) => {
    const index = views.indexOf(tab);
    const direction = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!direction && !["Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const next = event.key === "Home" ? views[0] : event.key === "End" ? views.at(-1)
      : views[(index + direction + views.length) % views.length];
    selectTab(next);
    next.focus();
  });
}

function render() {
  if (isDataScience()) return renderDataScience();
  const { profile, catalog } = plan;
  const department = departmentNames[profile.department];
  byId("catalog").textContent = `У каталозі ${countLabel(catalog.count, "дисципліна", "дисципліни", "дисциплін")}`;
  byId("overview-meta").textContent = [byId("specialty").selectedOptions[0].textContent, department, `${profile.current_year}-й курс`].filter(Boolean).join(" · ");
  byId("overview-heading").textContent = `Навчальний план · ${topicNames[profile.topic]}`;
  byId("overview-description").textContent = `Від ${profile.current_semester}-го семестру · ${countLabel(plan.terms.length, "семестр", "семестри", "семестрів")}`;
  const baseline = byId("baseline-content");
  const top = node("ol", "", "top-skills");
  for (const skill of profile.top_skills) {
    const li = node("li");
    const details = node("details");
    const summary = node("summary", skillLabel(skill.label));
    summary.append(node("small", `${countLabel(skill.sources.length, "дисципліна", "дисципліни", "дисциплін")} · ${skill.level ? "Рівень " + skill.level + "/4" : "Тематичне охоплення"}`));
    details.append(summary, node("p", `${skill.strength} балів за дані з джерел за пройдені дисципліни. Кожне поле враховується один раз для кожної дисципліни.`));
    for (const src of skill.sources) details.append(node("p", `${courseTitle(src)} · Семестр ${src.semester ?? "не вказано"} · ${src.fields.map(evidenceLabel).join(", ")} · +${src.strength}`));
    li.append(details);
    top.append(li);
  }
  baseline.replaceChildren();
  if (top.children.length) baseline.append(top);
  else baseline.append(node("p", "Для цього початкового профілю немає ключових слів із пройдених дисциплін."));
  const messages = [];
  const expected = Array.from({length: Math.max(0, profile.current_semester - 3)}, (_, i) => quota(i + 3)).reduce((a,b) => a+b, 0);
  if (profile.completed_electives.length < expected) messages.push(`Неповна історія · вибрано ${profile.completed_electives.length} із ${expected} пройдених вибіркових дисциплін. Додайте решту для повного початкового профілю.`);
  if (profile.missing_course_profiles.length) messages.push(`Пройдені дисципліни без структурованих рівнів навичок · ${profile.missing_course_profiles.length}.`);
  if (profile.unknown_manual_skills.length) messages.push(`Нерозпізнані навички — ${profile.unknown_manual_skills.join(", ")}.`);
  if (catalog.curriculum_last_recorded_semester < 8) messages.push(`У каталозі цієї освітньої програми є записи до ${catalog.curriculum_last_recorded_semester}-го семестру включно.`);
  byId("notice").textContent = messages.join(" ");
  byId("notice").hidden = !messages.length;
  renderRoadmap();
  renderLists();
  renderSkills();
  renderCompletedElectives();
  selectTab(byId("tab-roadmap"));
}

async function update(event) {
  event?.preventDefault();
  requestInFlight?.abort();
  byId("settings-error").textContent = "";
  const controller = new AbortController();
  requestInFlight = controller;
  workspace.setAttribute("aria-busy", "true");
  byId("submit").disabled = true;
  const fields = new FormData(form);
  const specialty = fields.get("specialty");
  const history = pastHistory();
  const completed = new Set(Object.values(history).flat().map(i=>i.normalize("NFC")));
  const excluded = currentExclusions().filter(i=>!completed.has(i));
  try {
    const [data] = await Promise.all([requestRoadmap({
      specialty,
      department: specialty === "121" ? fields.get("department") : null,
      year: Number(fields.get("year")),
      semester: Number(fields.get("semester")),
      topic: fields.get("topic"),
      manual_skills: fields.get("manual_skills").split(",").map(skill => skill.trim()).filter(Boolean),
      completed_by_term: history,
      ...(fields.get("topic")==="data-science" ? {excluded_electives:excluded} : {}),
      curriculum_variant: specialty === "126" ? fields.get("variant") : null,
    }, controller.signal), loadLabels]);
    controller.signal.throwIfAborted();
    if (fields.get("topic")==="data-science") exclusions[scopeKey()]=excluded;
    try { localStorage.setItem("studyPath.profile.v2", JSON.stringify({fields: Object.fromEntries(fields), histories, exclusions})); } catch {}
    plan = data;
    settingsDialog.close();
    render();
    if (event) byId("settings-open").focus();
  } catch (error) {
    if (error.name === "AbortError") return;
    const message = /[А-Яа-яІіЇїҐґЄє]/u.test(error.message || "")
      ? error.message : "Не вдалося завантажити навчальний план.";
    byId("notice").textContent = message;
    byId("notice").hidden = false;
    byId("settings-error").textContent = message;
    if (!plan) byId("overview-heading").textContent = "Навчальний план недоступний";
  } finally {
    if (requestInFlight === controller) {
      byId("submit").disabled = false;
      workspace.setAttribute("aria-busy", "false");
    }
  }
}

for (const id of ["specialty", "department", "variant", "year", "semester"]) byId(id).addEventListener("change", syncSettings);
syncSettings();
byId("settings-open").addEventListener("click", () => settingsDialog.showModal());
byId("settings-close").addEventListener("click", () => settingsDialog.close());
byId("dialog-close").addEventListener("click", () => dialog.close());
form.addEventListener("submit", update);
update();
