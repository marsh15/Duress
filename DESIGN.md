---
name: Duress
description: A local-first reliability workspace set like a graphic railway timetable, verdict first and the route that produced it beneath.
colors:
  rail-blue: "#0B2350"
  rail-text: "#E6EDF9"
  rail-muted: "#9FB3D6"
  rail-line: "#1C3A70"
  rail-hover: "#12306A"
  rail-plate: "#ECF1F8"
  rail-plate-text: "#0B2350"
  signal-blue: "#79AEFF"
  signal-blue-hover: "#A2C6FF"
  signal-blue-subtle: "#13284A"
  on-signal: "#06101F"
  line-green: "#4FD39B"
  line-green-subtle: "#10302A"
  line-red: "#FF6F6F"
  line-red-subtle: "#3A1A22"
  line-amber: "#FFB648"
  line-amber-subtle: "#36280F"
  canvas: "#0A111D"
  surface: "#0F1928"
  elevated: "#142134"
  hover: "#1A2A42"
  rule: "#213149"
  rule-strong: "#37496A"
  ink: "#ECF1F8"
  ink-secondary: "#A9B6CA"
  ink-muted: "#8696AE"
  rail-blue-light: "#0B2A5E"
  rail-text-light: "#EEF3FB"
  rail-muted-light: "#A9BCDD"
  rail-line-light: "#1D3F7C"
  rail-hover-light: "#13377A"
  rail-plate-light: "#FFFFFF"
  rail-plate-text-light: "#0B2A5E"
  signal-blue-light: "#1C4DBA"
  signal-blue-hover-light: "#153D97"
  signal-blue-subtle-light: "#E6EDFB"
  on-signal-light: "#FFFFFF"
  line-green-light: "#00744A"
  line-green-subtle-light: "#E2F2EA"
  line-red-light: "#C0122C"
  line-red-subtle-light: "#FBE8EB"
  line-amber-light: "#9A5B00"
  line-amber-subtle-light: "#FFF1D6"
  canvas-light: "#F3F4F1"
  surface-light: "#FFFFFF"
  elevated-light: "#F7F8F5"
  hover-light: "#ECEEEA"
  rule-light: "#DADED7"
  rule-strong-light: "#A3ABA2"
  ink-light: "#121722"
  ink-secondary-light: "#474F5C"
  ink-muted-light: "#5A6371"
typography:
  display:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, Helvetica Neue, sans-serif"
    fontSize: "34px"
    fontWeight: 600
    lineHeight: 1.1
    letterSpacing: "-0.005em"
  headline:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, Helvetica Neue, sans-serif"
    fontSize: "21px"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "0em"
  verdict:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, Helvetica Neue, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "0.07em"
  figure:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, Helvetica Neue, sans-serif"
    fontSize: "26px"
    fontWeight: 600
    lineHeight: 1.1
    letterSpacing: "0em"
    fontFeature: "tnum"
  title:
    fontFamily: "Geist, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    lineHeight: 1.15
  body:
    fontFamily: "Geist, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.55
  meta:
    fontFamily: "Geist, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: 1.5
  label:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, Helvetica Neue, sans-serif"
    fontSize: "11.5px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "0.06em"
  stop:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, Helvetica Neue, sans-serif"
    fontSize: "13px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "0.02em"
  line-code:
    fontFamily: "Barlow Semi Condensed, Arial Narrow, Helvetica Neue, sans-serif"
    fontSize: "12px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "0.05em"
  mono:
    fontFamily: "Geist Mono, SFMono-Regular, Consolas, monospace"
    fontSize: "12.5px"
    fontWeight: 500
    lineHeight: 1.4
rounded:
  mark: "2px"
  chip: "4px"
  control: "5px"
  glyph: "6px"
  panel: "8px"
  dialog: "12px"
  stop: "50%"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "5": "20px"
  "6": "24px"
  "8": "32px"
  "10": "40px"
components:
  button-primary:
    backgroundColor: "{colors.signal-blue}"
    textColor: "{colors.on-signal}"
    rounded: "{rounded.control}"
    padding: "8px 15px"
    height: "38px"
  button-primary-hover:
    backgroundColor: "{colors.signal-blue-hover}"
    textColor: "{colors.on-signal}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 15px"
    height: "38px"
  button-secondary-hover:
    backgroundColor: "{colors.hover}"
    textColor: "{colors.ink}"
  button-ghost:
    textColor: "{colors.signal-blue}"
    rounded: "{rounded.control}"
    padding: "8px 15px"
  button-ghost-hover:
    backgroundColor: "{colors.hover}"
    textColor: "{colors.signal-blue-hover}"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "10px 12px"
  rail:
    backgroundColor: "{colors.rail-blue}"
    textColor: "{colors.rail-text}"
    width: "248px"
  rail-item:
    textColor: "{colors.rail-text}"
    rounded: "{rounded.control}"
    padding: "7px 10px"
    height: "36px"
  rail-item-hover:
    backgroundColor: "{colors.rail-hover}"
    textColor: "{colors.rail-text}"
  rail-item-current:
    backgroundColor: "{colors.rail-plate}"
    textColor: "{colors.rail-plate-text}"
  line-code-fail:
    backgroundColor: "{colors.line-red-subtle}"
    textColor: "{colors.line-red}"
    typography: "{typography.line-code}"
    rounded: "{rounded.chip}"
    padding: "3px 8px 3px 7px"
  line-code-pass:
    backgroundColor: "{colors.line-green-subtle}"
    textColor: "{colors.line-green}"
    typography: "{typography.line-code}"
    rounded: "{rounded.chip}"
    padding: "3px 8px 3px 7px"
  line-code-inconclusive:
    backgroundColor: "{colors.line-amber-subtle}"
    textColor: "{colors.line-amber}"
    typography: "{typography.line-code}"
    rounded: "{rounded.chip}"
    padding: "3px 8px 3px 7px"
  line-code-running:
    backgroundColor: "{colors.signal-blue-subtle}"
    textColor: "{colors.signal-blue}"
    typography: "{typography.line-code}"
    rounded: "{rounded.chip}"
    padding: "3px 8px 3px 7px"
  verdict-plate-fail:
    backgroundColor: "{colors.line-red}"
    textColor: "{colors.surface}"
    typography: "{typography.verdict}"
    rounded: "{rounded.control}"
    padding: "4px 12px"
  verdict-plate-pass:
    backgroundColor: "{colors.line-green}"
    textColor: "{colors.surface}"
    typography: "{typography.verdict}"
    rounded: "{rounded.control}"
    padding: "4px 12px"
  verdict-plate-inconclusive:
    backgroundColor: "{colors.line-amber}"
    textColor: "{colors.surface}"
    typography: "{typography.verdict}"
    rounded: "{rounded.control}"
    padding: "4px 12px"
  route-stop:
    backgroundColor: "{colors.signal-blue}"
    rounded: "{rounded.stop}"
    size: "16px"
  route-stop-ahead:
    backgroundColor: "{colors.canvas}"
    rounded: "{rounded.stop}"
    size: "16px"
  attempt-bar:
    backgroundColor: "{colors.signal-blue}"
    rounded: "{rounded.mark}"
    height: "10px"
  trial-duration:
    backgroundColor: "{colors.elevated}"
    rounded: "{rounded.mark}"
    height: "8px"
  section-stop:
    textColor: "{colors.ink-secondary}"
    rounded: "{rounded.control}"
    padding: "7px 11px 11px"
  section-stop-current:
    backgroundColor: "{colors.signal-blue-subtle}"
    textColor: "{colors.signal-blue}"
    rounded: "{rounded.control}"
    padding: "7px 11px 11px"
---

# Design System: Duress

## Overview

**Creative North Star: "The Timetable"**

Duress is set like a well-printed graphic railway timetable. A delivery schedule is a timetable, so the workspace treats it as one: a deep signal-blue rail holds the station list, the working ground stays calm, and the record reads top to bottom as verdict, then route, then the timed schedule that produced it. Dark is the night board and light is the printed sheet; both are complete themes built from the same token names, and the rail is signal blue in both.

Density is high and quiet. Sections sit directly on the canvas between hairline rules rather than inside nested cards; only evidence that is itself a document (a table, a quoted source, the verdict plate, the explanation) keeps a frame. Rank comes from weight, case and reversed plates, not from size jumps, shadows or extra chrome. A condensed grotesk carries codes, numerals, headings and labels; Geist carries reading text; every figure is tabular so columns of milliseconds line up like departure times.

Colour is not decoration. Red, green and amber are line colours and appear only where a state is being reported; signal blue is the interaction and route colour. The workspace refuses the dev-tool default of a near-black canvas, one neon accent and a grid of cards.

**Key Characteristics:**
- Signal-blue rail in both themes, with the current station as a reversed light plate.
- Verdict first: a reversed plate in its line colour leads every investigation record.
- Phases drawn as a route line with stops; attempts drawn as parallel tracks against one measured time axis.
- Hairline rules on the canvas instead of boxed panels.
- Condensed display face for codes, numerals and headings; tabular figures everywhere numbers stack.
- Flat at rest; shadows only on layers that float over the record.

## Colors

A calm blue-black or paper ground, one signal blue for the rail, routes and interaction, and three line colours that only ever report state.

### Primary
- **Rail Blue** (dark `rail-blue`, light `rail-blue-light`): the sidebar rail, the signal box of the workspace. Always deep blue with light text, in both themes, so the station list never inverts with the theme.
- **Signal Blue** (dark `signal-blue`, light `signal-blue-light`): links, primary buttons, the route line and its stops, attempt bars, the current section-rail stop, the focus ring and the running state. It is a sharp periwinkle on the night board and a printed ultramarine on the sheet.
- **Rail Plate** (`rail-plate` with `rail-plate-text`): the reversed light plate behind the current navigation item and the workspace initial.

### Secondary
- **Line Red** (`line-red`, `line-red-light`): FAIL, reproduced, rejected and error states; the shaded overlap band where attempts were in flight together; failed trial durations; the Failure DNA signature band.
- **Line Green** (`line-green`, `line-green-light`): PASS, verified and not-reproduced states; claim lines backed by evidence.
- **Line Amber** (`line-amber`, `line-amber-light`): INCONCLUSIVE, interrupted and cautionary notices.
- Each line colour has a **subtle** partner (`*-subtle`) used as the ground of its line-code chip. Status surfaces are tinted by mixing the line colour into the surface (about 7% fill, 30% edge) rather than drawn with a thick coloured edge.

### Neutral
- **Canvas** (`canvas` blue-black, `canvas-light` warm paper): the page ground. Sections sit directly on it.
- **Surface** (`surface`, `surface-light`): framed evidence documents, fields and secondary buttons.
- **Elevated** (`elevated`, `elevated-light`): table header rows, alternating table stripes, empty duration tracks.
- **Hover** (`hover`, `hover-light`): hover ground for rows, tracks and ghost or secondary buttons.
- **Rule** (`rule`, `rule-light`): the hairline between sections, rows and lanes. **Rule Strong** (`rule-strong`, `rule-strong-light`): axes, citation edges and the inactive section-rail extent marks.
- **Ink** (`ink`), **Ink Secondary** (`ink-secondary`), **Ink Muted** (`ink-muted`), each with a `-light` partner: reading text, supporting text, and labels or meta.

### Named Rules
**The Line Colour Rule.** Red, green and amber carry state and nothing else. If an element is not reporting FAIL, PASS or INCONCLUSIVE (or their lifecycle equivalents), it does not use a line colour.

**The Signal Box Rule.** The rail is signal blue with light text in both themes. Theme switches change the working ground, never the rail.

## Typography

**Display Font:** Barlow Semi Condensed 500/600/700, self-hosted (with Arial Narrow, Helvetica Neue)
**Body Font:** Geist variable (with -apple-system, Segoe UI)
**Label/Mono Font:** Geist Mono for ids, hashes, file paths and code

**Character:** A firm, condensed timetable voice for everything that is a code, a count or a heading, set against a plain, open grotesk for the sentences an engineer actually reads.

### Hierarchy
- **Display** (600, 34px, 1.1; 28px at 680px and below): the page title, usually the target or record name.
- **Headline** (600, 21px, 1.2): section headings such as Findings or Trial timeline.
- **Verdict** (700, 26px, 1.1, 0.07em; 22px at 680px and below): the word on the reversed verdict plate. The text is already uppercase.
- **Figure** (600, 26px, tabular): counts in the metric line.
- **Title** (Geist 600, 14px): record and row titles.
- **Body** (Geist 400, 14px, 1.55): reading text. The explanation band sets 14px at 1.6 with a 72ch measure.
- **Meta** (Geist 500, 12px): page meta lines, retry details, captions.
- **Label** (600, 11.5px, 0.06em, uppercase): table headers, navigation group labels, status meta keys, axis headers.
- **Stop** (600, 13px, 0.02em, sentence case): route-line stop names and attempt lane names.
- **Line code** (700, 12px, 0.05em, uppercase): text inside state chips.
- **Mono** (Geist Mono 500, 12.5px): trial ids, delivery names, Failure DNA ids; ids keep their own case.

### Named Rules
**The Timetable Voice Rule.** Barlow Semi Condensed is for codes, numerals, headings and labels. Sentences are Geist. A paragraph is never set in the condensed face.

**The Tabular Figures Rule.** Any number that can stack under another number (table cells, metrics, axes, lane timings, section counts) uses tabular figures.

**The Rank-by-Weight Rule.** Hierarchy comes from weight, case and reversed plates, not from adding sizes. Reach for an existing role before introducing a new size.

## Layout

A fixed 248px rail on the left (216px at 1180px and below, an off-canvas drawer at 900px and below), a 52px translucent context bar that the record scrolls beneath, and a page shell capped at 1424px with 36px/40px padding (28px/24px at 1180px, 24px/16px at 680px).

Sections stack on the canvas separated by a single hairline rule with roughly 28px above the heading and 40px between record sections; there are no boxed section panels. Counts sit in one ruled line of tabular figures rather than tiles. The investigation's two-column split collapses to one column below 1700px.

On wide screens the section rail sits sticky just under the context bar (56px from the top). Each stop carries a short bar whose width is that section's height relative to the longest section, so the rail shows the shape of the record before it is read; the stop for the section in view is marked current as the reader scrolls, and the rail scrolls itself to keep that stop visible. At 680px and below it becomes a collapsed disclosure.

Spacing tokens step in 4px (4, 8, 12, 16, 20, 24, 32, 40). Use them for new work.

### Named Rules
**The Hairline Rule.** Sections are separated by one 1px rule on the canvas. Only evidence that is itself a document (tables, quoted source, the verdict plate, the explanation) keeps a frame.

## Elevation & Depth

The system is flat. Panels declare no shadow; depth comes from the rule, tonal grounds (canvas, surface, elevated) and tinted status surfaces. Shadows exist only on layers that genuinely float over the record, plus the 1px press shadow on the primary button and the halo around the current route stop.

### Shadow Vocabulary
- **Raised** (`box-shadow: 0 1px 2px #0006, 0 10px 28px -14px #000a` dark; `0 1px 2px #1217220d, 0 10px 28px -16px #12172233` light): the sticky section rail, which floats over scrolling content behind a 12px blur.
- **Overlay** (`box-shadow: 0 24px 64px -12px #000c, 0 2px 8px #0007` dark; `0 24px 64px -16px #12172240, 0 2px 8px #1217221a` light): the command dialog and toasts.
- **Focus ring** (`box-shadow: 0 0 0 2px canvas, 0 0 0 4px signal-blue`): every focusable element; it replaces the outline.

### Named Rules
**The Flat Board Rule.** Nothing on the board casts a shadow at rest. A shadow means the layer floats above the record: the section rail, a dialog or a toast.

## Shapes

Small, firm corners. Controls use a 5px radius, the remaining framed documents 8px, the dialog 12px. Line-code chips are 4px; the square line-code mark inside a chip and the bars on a timetable are 2px. Status glyph squares and signature marks are 6px. The only circles are route stops: 16px rings with a 2px signal-blue border, filled for stops passed and the current stop, hollow for stops ahead. Rows, lanes, lists and the trial timetable are ruled, not rounded.

### Named Rules
**The Square Code Rule.** A status mark is a small square in its line colour (8px, 2px radius). Circles belong to the route line.

## Components

### Buttons
Firm, compact and consistent in how they press.
- **Shape:** gently squared (5px), 38px tall, 8px by 15px padding, Geist.
- **Primary:** signal blue with dark (dark theme) or white (light theme) text and a 1px press shadow (`0 1px 2px #0003`). The page's main action sits top right of the page heading.
- **Hover / Focus:** hover lightens to `signal-blue-hover`; every button shows the two-ring focus; pressing moves the button down 1px over 90ms (disabled under reduced motion).
- **Secondary:** surface ground with a strong-rule border; hover moves to the hover ground.
- **Ghost:** signal-blue text on no ground; hover adds the hover ground.

### Chips (line codes)
- **Style:** condensed 700 uppercase text in the line colour on its subtle ground, 4px corners, led by an 8px square mark in the current colour.
- **State:** FAIL red, PASS green, INCONCLUSIVE amber, running or queued signal blue. A business verdict chip reverses: surface-coloured text on the full line colour at 17px. Finding badges use the same shape but set the id in mono, in its own case.

### Cards / Containers
- **Corner Style:** 8px where a frame survives; 0 for sections, lists and lanes.
- **Background:** sections are transparent on the canvas; framed evidence uses `surface`.
- **Shadow Strategy:** none (see Elevation & Depth).
- **Border:** the 1px rule. Status surfaces use the tone mix: line colour at 30% into the rule for the edge, 7% into the surface for the fill.
- **Internal Padding:** sections 28px top; framed status plates 18px by 22px.

### Inputs / Fields
- **Style:** surface ground, 1px strong-rule stroke, 5px corners, 10px by 12px padding.
- **Focus:** the stroke turns signal blue and the two-ring focus appears.
- **File picker:** the selector button is a small secondary button (elevated ground, 13px Geist).

### Navigation
- **Rail:** the signal-blue sidebar holds the wordmark, the workspace switcher, a search trigger, and uppercase condensed group labels in `rail-muted`. Items are 36px tall, Geist 500, at 86% opacity; hover moves to `rail-hover` at full opacity; the current page is a reversed `rail-plate` with `rail-plate-text` at weight 600. Below 900px the rail is an off-canvas drawer with a scrim.
- **Context bar:** 52px, canvas at 84% with a 14px blur and slight saturation; it carries the breadcrumb and a bordered search trigger with its shortcut.

### Verdict Plate
The investigation record opens on a tinted status plate in the verdict's line colour. The verdict word is a reversed plate (surface-coloured text on the full line colour, 26px condensed 700) followed by the trial count in condensed 600 at 17px; lifecycle and current phase follow as a quieter meta line, and requested mode, effective mode and creation time sit to the right under uppercase labels. While a run is queued or running, its status square pulses softly (1.8s, removed under reduced motion).

### Route Line
Recorded execution phases are stops on one 2px signal-blue line. Passed and current stops are filled, the current stop carries a 4px halo at 22% signal blue, and stops ahead are hollow with muted labels. Only recorded phases are drawn; nothing is extrapolated. On narrow screens the line scrolls horizontally and keeps the current stop in view.

### Graphic Timetable
Delivery attempts each run on their own track against one measured axis. The axis carries quarter ticks labelled in milliseconds; tracks are 30px tall, ruled by dashed hairlines, with faint quarter gridlines; each attempt is a 10px signal-blue bar positioned by its retained start and end. When every attempt was in flight at once, a red-tinted band with red hairline edges shades that window on every track, and the caption states its length. The trial timetable uses the same grammar: one ruled row per trial (mono id, scenario, settlement with tabular seconds, an 8px duration bar on a shared axis with a midpoint gridline, the verdict in its line colour at the right).

### Section Rail
A sticky strip of section stops under the context bar. Each stop's underline length is proportional to its section's extent; the current stop turns signal blue on a signal-blue-subtle ground and its underline turns signal blue. It is the one translucent, raised layer in the record.

## Do's and Don'ts

### Do:
- **Do** keep the rail signal blue with light text in both themes, with the current item as a reversed light plate.
- **Do** lead an investigation record with the verdict plate in its line colour, then the route line, then the findings.
- **Do** draw timings on a real, measured axis with tabular figures, and shade only windows the retained timings prove.
- **Do** separate sections with a single 1px rule on the canvas; frame only evidence that is itself a document.
- **Do** set codes, numerals, headings and labels in Barlow Semi Condensed and reading text in Geist; set ids in Geist Mono in their own case.
- **Do** tint status surfaces by mixing the line colour into the surface (about 7% fill, 30% edge).
- **Do** use the two-ring focus (2px canvas, 2px signal blue) on every focusable element, and give field strokes at least 3:1 against their ground.
- **Do** honour reduced motion: no pulse, no dialog entrance, no press offset.

### Don't:
- **Don't** use red, green or amber for anything that is not reporting a state.
- **Don't** box sections in nested cards or stack panels inside panels.
- **Don't** add shadows to anything that does not float over the record.
- **Don't** set paragraphs in the condensed face, or introduce new type sizes where a weight, case or plate change would rank the element.
- **Don't** render a near-black canvas with a single neon accent and a grid of cards.
- **Don't** draw progress, percentages or future phases the record did not observe.
