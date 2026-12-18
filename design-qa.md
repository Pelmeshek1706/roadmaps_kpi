# StudyPath design review

## Original flow

1. **Find the next semester.** The original roadmap put the starting point, three academic years and the thesis side by side. The year headings gave a useful overview, but long preparation notes occupied the first row and narrow columns broke up course names.
2. **Choose a course.** Required and elective labels identified the type of course. The percentage needed a separate caption to explain it, and keyword tags competed with the title. The revised card names the metric and puts readiness beside it.
3. **Check the entry requirements.** The original course dialog opened with a useful Ukrainian description. Evidence points and source-field names appeared before the actual skill comparison. The revised dialog leads with the description, placement, outcomes and entry requirements. Ranking details remain available in a disclosure.

![Original roadmap](/Users/pelmeshek1706/.codex/visualizations/2026/12/06/01a24c34-2129-7222-ac24-6e347e40507f/01-original-roadmap.jpg)

![Original course dialog](/Users/pelmeshek1706/.codex/visualizations/2026/12/06/01a24c34-2129-7222-ac24-6e347e40507f/02-original-course.jpg)

## Sketch and implementation

The supplied 547 × 553 sketch sets the reading direction and branching structure. The default profile starts in Year 2. Each band leads to the semesters still available that year. Course names come from the planner. Lines describe when courses appear. Entry-skill evidence stays in the course details.

![Sketch beside the implemented year-to-year transition](/Users/pelmeshek1706/.codex/visualizations/2026/12/06/01a24c34-2129-7222-ac24-6e347e40507f/sketch-and-implementation.jpg)

Desktop and phone captures use 1280 × 900 and 390 × 844 CSS pixels, respectively, with JPEGs at those same dimensions. The comparison above crops the desktop map to two consecutive bands and scales both images proportionally. The sketch has no device viewport or prescribed type, imagery or palette.

- **Hierarchy and spacing.** Year bands span the map, with one branch per remaining semester. On the phone, semester labels and courses follow one vertical line. Long titles wrap and the default profile fits the phone viewport without horizontal scrolling.
- **Type and colour.** Serif headings identify milestones. Sans-serif course names and text labels distinguish course type, readiness and topic match. Forest green anchors year bands against warm paper. The course type and preparation status remain legible as text independently of their colours.
- **Assets and content.** The concept uses structural connectors and working course controls. Its numbered placeholders become actual course titles. Course descriptions retain their catalog language.
- **Iteration.** An initial phone capture left one navigation tab alone on a second row. The revised tab grid fits all four tabs in one row at 390 px and uses two columns on smaller screens. The first map pass also used the ambiguous label “match” and lacked a visual return from semester branches to year preparation. The final desktop capture shows the topic qualifier and return lines.

![Final desktop roadmap](/Users/pelmeshek1706/.codex/visualizations/2026/12/06/01a24c34-2129-7222-ac24-6e347e40507f/03-year-map.jpg)

![Final phone roadmap](/Users/pelmeshek1706/.codex/visualizations/2026/12/06/01a24c34-2129-7222-ac24-6e347e40507f/05-mobile-roadmap.jpg)

## Verification

Expanded semester recommendations, switched to the full semester list, opened a course on desktop and phone, and dismissed the desktop dialog with Escape. Focus returned to its course button. In the static build under /studypath/, changed the programme, direction and start term. The Embedded profile beginning in Semester 8 produced one year band, one semester and an elective explicitly marked as suggested. The browser reported no warnings or errors during that profile change. These checks cover the sampled flows. Screen-reader and student usability sessions remain untested.

final result: passed
