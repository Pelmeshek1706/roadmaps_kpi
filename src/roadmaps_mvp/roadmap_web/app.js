import { requestRoadmap } from "./roadmap-client.js";

const byId = (id) => document.getElementById(id);
const form = byId("settings");
const views = [...document.querySelectorAll('[role="tab"]')];
const workspace = document.querySelector(".workspace");
const dialog = byId("course-dialog");
const settingsDialog = byId("settings-dialog");

const topicNames = {
  "data-science": "Data Science",
  "web-development": "Web Development",
  embedded: "Embedded",
};
const departmentNames = { "іпі": "IPI", "от": "OT" };
const scoreLabels = {
  topic: "Topic match",
  new_skills: "New skills for this direction",
  readiness: "Readiness",
  evidence: "Source evidence",
};
const topicRoles = { core: "Core course", foundation: "Foundation", related: "Related course", weak: "Weak topic evidence" };
const readinessLabels = {
  ready: "Ready from your starting skills",
  preparation: "Preparation needed",
  unknown: "Readiness unknown",
};

let plan;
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
  return plan.courses[entry.course_id]?.title || entry.title;
}

function percent(value) {
  return `${Math.round(value * 100)}%`;
}

function readiness(entry) {
  return entry.readiness_status === "unknown" ? "Entry skills unverified" : `Entry-skill coverage ${percent(entry.components.readiness)}`;
}

function skillTags(items, limit = items.length) {
  const tags = node("span", "", "skill-tags");
  for (const item of items.slice(0, limit)) {
    tags.append(node("span", `${item.skill} · ${item.level}/4`, "skill-tag"));
  }
  if (items.length > limit) tags.append(node("span", `+${items.length - limit} skills`, "skill-tag tag-more"));
  return tags;
}

function courseCard(entry, caption, onMap = false) {
  const button = node("button", "", "course-card");
  button.type = "button";
  const copy = node("span", "", "course-copy");
  copy.append(node("strong", courseTitle(entry)), node("span", caption));
  if (entry.score !== undefined && !onMap) {
    copy.append(node("span", `${topicRoles[entry.topic_role]} · Topic match ${percent(entry.components.topic)} · ${readiness(entry)}`, "course-metrics"));
  }
  if (entry.top_keywords?.length && !onMap) {
    const tags = node("span", "", "skill-tags");
    for (const item of entry.top_keywords.slice(0, 5)) tags.append(node("span", item.label, "skill-tag"));
    copy.append(tags);
  }
  button.append(copy);
  if (entry.score !== undefined) {
    const score = onMap ? `${percent(entry.components.topic)} topic match` : `${Math.round(entry.score * 100)} / 100`;
    const mark = node("span", score, "course-score");
    if (onMap) mark.title = "Topic match";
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
  if (source.kind === "manual") return `Self-reported · ${source.level}/4`;
  const kind = source.kind === "completed_elective" ? " · Completed elective" : "";
  const semester = source.semester ? ` · Semester ${source.semester}` : "";
  const projection = source.conditional ? " · Conditional on completing this course"
    : source.kind?.startsWith("projected") ? " · Projected" : "";
  const matched = source.matched_outcomes?.length ? ` · Mapped from ${source.matched_outcomes.join(" + ")}` : "";
  return `${source.title}${kind}${semester} · ${source.level}/4${projection}${matched}`;
}

function requirementSection(entry) {
  const section = node("section", "", "detail-section");
  section.append(node("h3", "Entry skills compared with your profile"));
  if (!entry.requirements?.length) {
    section.append(node("p", "Entry skills are not established in this course record."));
    return section;
  }
  section.append(node("p", `“By this semester” includes projected skills from earlier courses before Semester ${entry.comparison_semester}.`));
  for (const requirement of entry.requirements) {
    const item = node("div", "", "requirement");
    const status = {
      starting: "In starting profile",
      projected: "Covered by an earlier planned course",
      conditional: "Depends on completing an earlier course",
      missing: requirement.profile_level === null ? "No verified coverage" : "Below required level",
    }[requirement.status];
    item.append(node("strong", requirement.skill), node("span", status, requirement.meets ? "requirement-met" : "requirement-gap"));
    const level = (value) => value === null ? "—" : `${value}/4`;
    item.append(node("p", `${requirement.importance} · Needs ${level(requirement.required_level)} · Starting ${level(requirement.starting_level)} · By this semester ${level(requirement.profile_level)}`));
    if (requirement.sources.length) {
      item.append(detailBlock("Skill sources", requirement.sources.map(sourceLabel)));
    }
    if (requirement.possible_matches.length) {
      item.append(detailBlock("Related skills to verify", requirement.possible_matches.map((candidate) =>
        `${candidate.skill_id.replaceAll("_", " ")} · ${candidate.level}/4${candidate.sources.length ? ` · ${sourceLabel(candidate.sources[0])}` : ""}`)));
    }
    if (requirement.possible_courses?.length) {
      item.append(detailBlock("Related curriculum courses to verify", requirement.possible_courses.map((course) =>
        `${course.title} · Semester ${course.semester} · thematic evidence`)));
    }
    if (!requirement.meets && requirement.importance === "required") {
      const next = requirement.provider
        ? `Potential source: ${sourceLabel(requirement.provider)}. A course in the same semester counts toward later semesters.`
        : requirement.status === "conditional" ? "Check the earlier course’s entry requirements and completion first."
          : "Verify your level or add this skill to your preparation.";
      item.append(node("p", next));
    }
    section.append(item);
  }
  return section;
}

function semesterComparison(entry) {
  const section = node("section", "", "detail-section");
  section.append(node("h3", "Semester comparison"));
  const table = node("table", "", "semester-comparison");
  const header = node("tr");
  for (const label of ["Semester", "Entry coverage", "Preparation still needed"]) {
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
    const label = placed ? " · Suggested" : option.semester === entry.preferred_semester ? " · Earliest best fit" : "";
    if (placed) row.className = "comparison-selected";
    const covered = option.required_count - option.missing.length - option.conditional.length;
    const status = option.readiness_status === "unknown" ? "Unverified" :
      `${covered}/${option.required_count} required · ${percent(option.readiness)} weighted`;
    const details = node("td");
    if (option.missing.length) details.append(node("p", option.missing.join(", ")));
    if (option.conditional.length) details.append(node("p", `Conditional: ${option.conditional.join(", ")}`));
    for (const provider of option.concurrent) details.append(node("p",
      `${provider.title} teaches this in the same term. Verify ${provider.skill} before starting.`));
    if (!details.children.length) details.append(node("p", option.readiness_status === "unknown" ? "Check prerequisites" : "Covered by the start of term"));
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
    return `Suggested for Semester ${entry.comparison_semester} within the Year ${entry.year} elective catalog. The exact offering is unconfirmed. ${status}.`;
  }
  if (entry.availability === "unconfirmed") {
    return `Relevant elective for Year ${entry.year || "—"}. Its semester is unconfirmed; the skill comparison is provisional.`;
  }
  if (entry.kind === "mandatory" && !entry.topic_relevant) {
    return "This course is on your required curriculum. Its topic match is below the recommendation threshold.";
  }
  if (entry.readiness_status === "preparation") {
    return "The course matches your direction. Review the unresolved required skills before treating it as ready.";
  }
  if (entry.readiness_status === "unknown") {
    return "The course record does not establish readiness. Its topic score can still help you explore it.";
  }
  return entry.kind === "mandatory"
    ? "This required course also matches your direction and meets the identified entry requirements."
    : "This elective matches your direction and meets the identified entry requirements.";
}

function showCourse(entry) {
  const content = byId("course-details");
  const metadata = plan.courses[entry.course_id];
  const title = node("h2", courseTitle(entry));
  title.id = "course-title";
  const summary = node("p", metadata?.description || "Докладний опис дисципліни в каталозі відсутній.", "course-description");
  summary.lang = "uk";
  const context = [entry.kind === "mandatory" ? "Required course" : "Elective", timingLabel(entry)].filter(Boolean);
  content.replaceChildren(node("p", context.join(" · "), "course-context"), title, summary, node("p", placement(entry), "placement-note"));
  const evidence = node("details", "", "ranking-details");
  evidence.append(node("summary", "Ranking and source evidence"));

  if (entry.top_keywords?.length) evidence.append(detailBlock("Top skills and topics", entry.top_keywords.map(k =>
    `${k.label} · ${k.strength} evidence points · ${k.level ? "Outcome level " + k.level + "/4" : "Course coverage"} · ${k.fields.map(field => field.replaceAll("_", " ")).join(", ")}`)));
  if (entry.path_priority !== undefined) evidence.append(node("p",
    `Semester priority ${(entry.path_priority * 100).toFixed(1)} / 100 · ${(entry.readiness_penalty * 100).toFixed(1)} points deducted for entry-skill gaps · ${(entry.placement_penalty * 100).toFixed(1)} points deducted for overlapping study.`, "list-copy"));
  const outcomes = node("section", "", "detail-section");
  outcomes.append(node("h3", "Skills this course teaches"));
  if (entry.outcomes?.length) outcomes.append(skillTags(entry.outcomes));
  else outcomes.append(node("p", "Structured learning outcomes are unavailable for this course."));
  content.append(outcomes);

  if (entry.score !== undefined) {
    const score = node("section", "", "detail-section");
    score.append(node("h3", `Score ${(entry.score * 100).toFixed(2)} / 100`),
      node("p", `${topicRoles[entry.topic_role]} · Topic match ${percent(entry.components.topic)} · ${readiness(entry)}`),
      node("p", "Outcomes with an unknown starting level receive partial credit. Confirmed prerequisites are checked separately."));
    const breakdown = node("dl", "", "weights");
    for (const [component, contribution] of Object.entries(entry.weighted_contributions)) {
      const row = node("div");
      const points = contribution * 100;
      row.append(node("dt", scoreLabels[component]), node("dd", `${points >= 0 ? "+" : ""}${points.toFixed(1)} pts`));
      breakdown.append(row);
    }
    score.append(breakdown);
    evidence.append(score);
    const topics = entry.topic_signals.map(({ concept, role, strength, fields }) =>
      `${concept} · ${topicRoles[role]} signal ${percent(strength)} · ${fields.map((field) => field.replaceAll("_", " ")).join(", ")}`);
    if (topics.length) evidence.append(detailBlock("Matched topics", topics));
  }
  content.append(requirementSection(entry));
  if (entry.semester_comparison?.length) content.append(semesterComparison(entry));
  if (metadata?.revision?.sources?.length) {
    evidence.append(detailBlock("Syllabus sources", metadata.revision.sources.map(s =>
      [s.file, s.pages?.length && `pp. ${s.pages.join(", ")}`, s.sections?.join(" · ") || s.section].filter(Boolean).join(" · "))));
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
    ["Forecast demand from historical data", "Compare a simple baseline with a time-series model. Use chronological splits to measure error.", /forecast|time.series|regression|прогноз|часов/iu],
    ["Compare image classification models", "Train a baseline and a neural network and analyze failure cases on a held-out test set.", /image|computer vision|neural|зображен|нейрон/iu],
    ["Classify Ukrainian text", "Build a labeled dataset, compare text representations and report per-class precision and recall.", /text|nlp|natural.language|текст/iu],
  ],
  "web-development": [
    ["Build an accessible study planner", "Build a keyboard-friendly interface, then test navigation, forms and layout on mobile.", /front.end|accessib|html|css|клієнтськ/iu],
    ["Develop a course registration API", "Model courses and registrations, implement an API with permission checks, and test conflicting registrations.", /back.end|node.js|database|spring|rest|баз[аи] дан/iu],
    ["Build a full-stack course search", "Connect a searchable client to a server and measure performance with a realistic catalog.", /web.development|web.application|веб.застос|javascript|search/iu],
  ],
  embedded: [
    ["Build a real-time sensor logger", "Read a sensor on a microcontroller and measure sampling latency, timing jitter and power use.", /microcontroller|hardware interface|sens[oe]r|rtos|мікроконтролер|датчик/iu],
    ["Build an embedded Linux data gateway", "Run a service on a Linux device, collect serial data and test recovery after a network interruption.", /linux|serial|system.programming|системн.*програм/iu],
    ["Prototype a low-power telemetry network", "Send readings from a sensor node and compare packet delivery and battery use across transmission settings.", /iot|mqtt|wireless|lpwan|інтернет речей/iu],
  ],
};

function renderThesis() {
  const branch = node("section", "", "map-stage thesis-stage");
  const heading = node("div", "", "map-heading");
  heading.append(node("h3", "Thesis"), node("span", "Project ideas"));
  const projects = node("div", "", "map-branch thesis-branch");
  const roadmapCourses = plan.terms.flatMap(term => term.suggested_path);
  for (const [title, description, relevant] of thesisIdeas[plan.profile.topic]) {
    const best = roadmapCourses.map(course => {
      const match = [courseTitle(course), ...course.outcomes.filter(item => item.importance === "core").map(item => item.skill)]
        .filter(text => relevant.test(text)).length;
      return { course, match };
    }).filter(item => item.match).sort((a, b) => b.match - a.match || b.course.score - a.course.score)[0]?.course;
    const idea = node("details", "", "map-item thesis-idea");
    idea.append(node("summary", title), node("p", description));
    if (best) {
      const link = node("button", `${courseTitle(best)} · Sem ${best.comparison_semester}`, "link-button");
      link.addEventListener("click", () => showCourse(best));
      idea.append(node("p", "Related course on your route", "thesis-source"), link);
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
  if (skills.size) counts.push(`${skills.size} skill${skills.size === 1 ? "" : "s"}`);
  if (unknown.length) counts.push(`${unknown.length} course${unknown.length === 1 ? "" : "s"} to verify`);
  details.append(node("summary", `Preparation for this year · ${counts.join(", ")}`));
  const list = node("ul");
  for (const {gap, courses} of skills.values()) {
    const row = node("li");
    row.append(node("strong", gap.skill),
      node("p", gap.provider ? `Potential source: ${sourceLabel(gap.provider)}`
        : gap.status === "conditional" ? "Depends on completing an earlier course. See the skill sources in the course details."
          : "Verify your level or study independently."));
    for (const course of courses) {
      const link = node("button", `${courseTitle(course)} · Sem ${course.comparison_semester}`, "link-button");
      link.addEventListener("click", () => showCourse(course));
      row.append(link);
    }
    list.append(row);
  }
  for (const course of unknown) {
    const row = node("li", "Entry requirements to verify");
    const link = node("button", `${courseTitle(course)} · Sem ${course.comparison_semester}`, "link-button");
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
  return reliesOnProjection ? "Entry skills projected" : "Entry criteria met";
}

function timingLabel(course) {
  if (course.availability === "suggested") return `Suggested semester ${course.comparison_semester}`;
  if (course.availability === "unconfirmed") return "Semester unconfirmed";
  if (course.availability === "scheduled" && course.kind === "elective") return `Confirmed semester ${course.comparison_semester}`;
  return course.comparison_semester ? `Semester ${course.comparison_semester}` : "";
}

function courseNode(course) {
  const kind = course.kind === "mandatory" ? "Required" :
    course.availability === "suggested" ? "Elective · Suggested term" : "Elective · Confirmed term";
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
  const heading = node("h4", `Semester ${term.semester}`);
  heading.id = `map-semester-${term.semester}`;
  semester.setAttribute("aria-labelledby", heading.id);
  semester.append(heading);
  const courses = term.suggested_path;
  const shown = new Set(courses.map(course => course.course_id));
  if (!courses.length) semester.append(node("p", "No recommendations this semester.", "map-empty"));
  if (roadmapLayout === "map" && courses.length > 1) {
    const more = node("details", "", "more-courses");
    const count = courses.length - 1;
    more.append(node("summary", `${count} more recommendation${count === 1 ? "" : "s"}`), ...courses.slice(1).map(courseNode));
    semester.append(courseNode(courses[0]), more);
  } else semester.append(...courses.map(courseNode));

  const compared = new Map();
  for (const course of [...term.mandatory, ...term.other_ready, ...term.after_preparation, ...term.elective_candidates]) {
    if (!shown.has(course.course_id) && !compared.has(course.course_id)) compared.set(course.course_id, course);
  }
  if (compared.size) semester.append(disclosure("Other courses", [...compared.values()], course =>
    [course.kind === "mandatory" ? "Required course" : "Elective option", timingLabel(course)].filter(Boolean).join(" · ")));
  return semester;
}

function renderRoadmap() {
  const view = byId("view-roadmap");
  const years = [...new Set(plan.terms.map(term => term.year))];
  const rail = node("nav", "", "year-index");
  rail.setAttribute("aria-label", "Jump to a year or thesis");
  rail.append(node("h2", "Jump to"));
  function addStop(id, label) {
    const link = node("a", label);
    link.href = "#" + id;
    rail.append(link);
  }
  const main = node("div", "", "route-main");
  const toolbar = node("div", "", "route-toolbar");
  const title = node("h2", "Course sequence");
  const switcher = node("div", "", "view-switch");
  switcher.setAttribute("role", "group");
  switcher.setAttribute("aria-label", "Roadmap layout");
  for (const [mode, label] of [["map", "Year map"], ["list", "Semester list"]]) {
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
    const name = node("h3", `Year ${year}`);
    name.id = `year-${year}`;
    name.tabIndex = -1;
    addStop(name.id, name.textContent);
    header.append(name, node("span", terms.length === 2 ? `Semesters ${terms[0].semester}–${terms[1].semester}` : `Semester ${terms[0].semester}`));
    const lanes = node("div", "", "semester-lanes");
    lanes.append(...terms.map(renderMapSemester));
    stage.append(header, lanes, renderMapPreparation(terms));
    route.append(stage);
  }
  const thesis = renderThesis();
  const thesisTitle = thesis.querySelector("h3");
  thesisTitle.id = "thesis";
  thesisTitle.tabIndex = -1;
  addStop("thesis", "Thesis ideas");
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
      preparation.push({ ...course, when: `Semester ${term.semester}` });
    }
    for (const course of [...term.recommendations, ...term.other_ready, ...term.after_preparation]) {
      if (course.kind !== "elective" || visited.has(course.course_id)) continue;
      visited.add(course.course_id);
      scheduledElectives.push({ ...course, when: `Semester ${term.semester}` });
    }
  }

  const proposed = new Map(plan.terms.flatMap(t => t.suggested_path.filter(item => item.availability === "suggested")
    .map(item => [item.course_id, item])));
  const unscheduled = plan.unscheduled_electives.map((course) => ({
    ...(proposed.get(course.course_id) || course),
    when: [course.year && `Year ${course.year}`, course.group && `Group ${course.group}`, proposed.has(course.course_id) ? `Suggested semester ${proposed.get(course.course_id).comparison_semester}` : "Semester open"].filter(Boolean).join(" · "),
  }));
  preparation.push(...unscheduled.filter((item) => item.readiness_status !== "ready"));
  byId("tab-preparation").querySelector("span").textContent = preparation.length;
  byId("tab-electives").querySelector("span").textContent = scheduledElectives.length + unscheduled.length;
  byId("view-preparation").replaceChildren(
    listHeading("What to prepare"),
    node("p", "Review missing skills, possible matches and the courses that could help close each gap.", "list-copy"),
    preparation.length ? cardList(preparation, (item) => `${item.when} · ${readinessLabels[item.readiness_status]}`)
      : node("p", "No entry requirements to review for these candidates.", "empty"),
  );

  const options = scheduledElectives.concat(unscheduled);
  const filters = listHeading("Elective options");
  const label = node("label", "Search", "filter");
  const search = node("input");
  search.type = "search";
  search.placeholder = "Course or group";
  label.append(search);
  filters.append(label);
  const results = node("div");
  function showElectives() {
    const query = search.value.trim().toLocaleLowerCase();
    const matches = options.filter((item) => `${courseTitle(item)} ${item.when}`.toLocaleLowerCase().includes(query));
    results.replaceChildren(matches.length ? cardList(matches, (item) => `${item.when} · ${readinessLabels[item.readiness_status]}`)
      : node("p", options.length ? "No electives match that search." : "No relevant electives were found for this starting point.", "empty"));
  }
  search.addEventListener("input", showElectives);
  byId("view-electives").replaceChildren(filters,
    node("p", "The planner places relevant electives within their catalog year. Confirm availability when registering.", "list-copy"), results);
  showElectives();
}

function listHeading(title) {
  const heading = node("div", "", "list-header");
  heading.append(node("h3", title));
  return heading;
}

function renderSkills() {
  const view = byId("all-skills");
  const heading = listHeading("Your starting skills");
  const label = node("label", "Search", "filter");
  const search = node("input");
  search.type = "search";
  search.placeholder = "Skill or source course";
  label.append(search);
  heading.append(label);
  const results = node("div", "", "starting-grid");
  const updateSkills = () => {
    const query = search.value.trim().toLocaleLowerCase();
    const skills = plan.baseline_skills.filter((skill) =>
      `${skill.label} ${skill.sources.map((source) => source.title).join(" ")}`.toLocaleLowerCase().includes(query));
    results.replaceChildren(...skills.map((skill) => {
      const card = node("article", "", "panel starting-card");
      card.append(node("strong", skill.label), node("span", `${skill.level}/4`, "course-score"));
      for (const source of skill.sources) card.append(node("p", sourceLabel(source)));
      return card;
    }));
    if (!skills.length) results.append(node("p", "No starting skills match this view.", "empty"));
  };
  search.addEventListener("input", updateSkills);
  view.replaceChildren(heading, node("p", "These levels are estimated from earlier courses and any skills you added. Open a course to see how this starting profile compares with its entry requirements.", "list-copy"), results);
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
    const label = node("label", `Semester ${term} · ${ids.length} of ${quota(term)}`);
    label.htmlFor = id;
    const chooser = node("select");
    chooser.id = id;
    chooser.disabled = ids.length >= quota(term);
    const placeholder = node("option", chooser.disabled ? "Term complete" : "Choose a course");
    placeholder.value = "";
    chooser.append(placeholder);
    const list = node("ul", "", "selected-courses");
    for (const elective of plan.elective_options.filter(e => e.year === Math.ceil(term / 2))) {
      if (!used.has(elective.id)) {
        const option = node("option", elective.title);
        option.value = elective.id;
        chooser.append(option);
      } else if (ids.includes(elective.id)) {
        const li = node("li", elective.title);
        const remove = node("button", "×", "remove");
        remove.type = "button";
        remove.setAttribute("aria-label", `Remove ${elective.title} from Semester ${term}`);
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
  byId("catalog").textContent = `${catalog.count} courses in catalog`;
  byId("overview-meta").textContent = [byId("specialty").selectedOptions[0].textContent, department, `Year ${profile.current_year}`].filter(Boolean).join(" · ");
  byId("overview-heading").textContent = topicNames[profile.topic] + " roadmap";
  byId("overview-description").textContent = `From Semester ${profile.current_semester} · ${plan.terms.length} semester${plan.terms.length === 1 ? "" : "s"} to explore`;
  const baseline = byId("baseline-content");
  const top = node("ol", "", "top-skills");
  for (const skill of profile.top_skills) {
    const li = node("li");
    const details = node("details");
    const summary = node("summary", skill.label);
    summary.append(node("small", `${skill.sources.length} course${skill.sources.length === 1 ? "" : "s"} · ${skill.level ? "Level " + skill.level + "/4" : "Topic coverage"}`));
    details.append(summary, node("p", `${skill.strength} evidence points across completed courses. Each field counts once per course.`));
    for (const src of skill.sources) details.append(node("p", `${src.title} · Semester ${src.semester ?? "unspecified"} · ${src.fields.map(f => f.replaceAll("_", " ")).join(", ")} · +${src.strength}`));
    li.append(details);
    top.append(li);
  }
  baseline.replaceChildren();
  if (top.children.length) baseline.append(top);
  else baseline.append(node("p", "No completed course keyword evidence at this starting point."));
  const messages = [];
  const expected = Array.from({length: Math.max(0, profile.current_semester - 3)}, (_, i) => quota(i + 3)).reduce((a,b) => a+b, 0);
  if (profile.completed_electives.length < expected) messages.push(`Partial history · ${profile.completed_electives.length} of ${expected} past electives selected. Add the rest for a complete starting profile.`);
  if (profile.missing_course_profiles.length) messages.push(`${profile.missing_course_profiles.length} completed course records lack structured skill levels.`);
  if (profile.unknown_manual_skills.length) messages.push(`Unrecognised skills: ${profile.unknown_manual_skills.join(", ")}.`);
  if (catalog.curriculum_last_recorded_semester < 8) messages.push(`This curriculum currently has records through Semester ${catalog.curriculum_last_recorded_semester}.`);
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
    const data = await requestRoadmap({
      specialty,
      department: specialty === "121" ? fields.get("department") : null,
      year: Number(fields.get("year")),
      semester: Number(fields.get("semester")),
      topic: fields.get("topic"),
      manual_skills: fields.get("manual_skills").split(",").map(skill => skill.trim()).filter(Boolean),
      completed_by_term: pastHistory(),
      curriculum_variant: specialty === "126" ? fields.get("variant") : null,
    }, controller.signal);
    try { localStorage.setItem("studyPath.profile.v2", JSON.stringify({fields: Object.fromEntries(fields), histories})); } catch {}
    plan = data;
    settingsDialog.close();
    render();
    if (event) byId("settings-open").focus();
  } catch (error) {
    if (error.name === "AbortError") return;
    byId("notice").textContent = error.message || "The roadmap could not be loaded.";
    byId("notice").hidden = false;
    byId("settings-error").textContent = error.message || "The roadmap could not be loaded.";
    if (!plan) byId("overview-heading").textContent = "Roadmap unavailable";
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
