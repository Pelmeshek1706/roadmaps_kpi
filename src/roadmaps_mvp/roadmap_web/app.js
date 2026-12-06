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
for (const name of ["specialty", "department", "variant", "year", "semester", "topic", "manual_skills"]) {
  if (saved.fields?.[name] != null) form.elements.namedItem(name).value = saved.fields[name];
}
function currentHistory() {
  const specialty = byId("specialty").value;
  const variant = specialty === "126" ? byId("variant").value : specialty === "121" ? byId("department").value : "";
  return histories[specialty + variant] ||= {};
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
  const roadmapCourses = plan.terms.flatMap(term => term.suggested_path);
  for (const [title, description, relevant] of thesisIdeas[plan.profile.topic]) {
    const best = roadmapCourses.map(course => {
      const match = [course.title, ...course.outcomes.filter(item => item.importance === "core").map(item => item.skill)]
        .filter(text => relevant.test(text)).length;
      return { course, match };
    }).filter(item => item.match).sort((a, b) => b.match - a.match || b.course.score - a.course.score)[0]?.course;
    const idea = node("details", "", "map-item thesis-idea");
    idea.append(node("summary", title), node("p", description));
    if (best) {
      const link = node("button", `${courseTitle(best)} · Семестр ${best.comparison_semester}`, "link-button");
      link.addEventListener("click", () => showCourse(best));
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

function renderRoadmap() {
  const view = byId("view-roadmap");
  const years = [...new Set(plan.terms.map(term => term.year))];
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
  const route = node("div", "", "route " + roadmapLayout);
  for (const year of years) {
    const terms = plan.terms.filter(term => term.year === year);
    const stage = node("section", "", "map-year");
    const header = node("div", "", "year-band");
    const name = node("h3", `${year}-й курс`);
    name.id = `year-${year}`;
    name.tabIndex = -1;
    addStop(name.id, name.textContent);
    header.append(name, node("span", terms.length === 2 ? `Семестри ${terms[0].semester}–${terms[1].semester}` : `Семестр ${terms[0].semester}`));
    const lanes = node("div", "", "semester-lanes");
    lanes.append(...terms.map(renderMapSemester));
    stage.append(header, lanes, renderMapPreparation(terms));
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
  try {
    const [data] = await Promise.all([requestRoadmap({
      specialty,
      department: specialty === "121" ? fields.get("department") : null,
      year: Number(fields.get("year")),
      semester: Number(fields.get("semester")),
      topic: fields.get("topic"),
      manual_skills: fields.get("manual_skills").split(",").map(skill => skill.trim()).filter(Boolean),
      completed_by_term: pastHistory(),
      curriculum_variant: specialty === "126" ? fields.get("variant") : null,
    }, controller.signal), loadLabels]);
    controller.signal.throwIfAborted();
    try { localStorage.setItem("studyPath.profile.v2", JSON.stringify({fields: Object.fromEntries(fields), histories})); } catch {}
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
