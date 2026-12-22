# KRI workspace UX specification

The approved desktop design is implemented in React. The existing backend
contracts continue to define the experiment and artifact workflows.

- [Approved desktop wireframe](https://www.figma.com/design/LopjYpDgQzUXRrZY2HYWsK?node-id=10-59)
- [Dark desktop prototype](https://www.figma.com/design/LopjYpDgQzUXRrZY2HYWsK?node-id=75-143)
- [Light desktop prototype](https://www.figma.com/design/LopjYpDgQzUXRrZY2HYWsK?node-id=75-282)

## Users and journeys

ML engineers and Kubernetes operators use KRI to run bounded resource and
load trials and investigate workload behavior. The single-page workspace
supports two entry points.

- **Run an experiment.** Configure resources and load independently. Select
  **Execute Experiment** to authorize and start one run directly from the
  displayed settings. Follow the load countdown and pipeline, then inspect
  the results.
- **Review an incident.** Reopen a retained result without launching a load
  Job, collecting a new observation, or invoking Qwen3. Inspect the recorded
  explanation, measurements, and sources. Resume the active run or return to
  the current draft from the same workspace.

## Workspace and component responsibilities

| Area | Responsibilities |
| --- | --- |
| Workspace header | Show KRI, target context / namespace / Deployment, dependency state, current or historical run identity and Run history. Show unknown identity or readiness explicitly. |
| Configure | Show Application Resources and Load Experiment as independent Low / Medium / High / Custom selectors. Custom initializes from the immediately preceding preset. Preserve edits while selected and while navigating. Show traffic mode, exact units, inline validation, and estimated scheduled requests. |
| Execute Experiment | Show the target identity, exact resource settings including replicas, and traffic mode, rate, concurrency, duration and scheduled-request estimate inline. The button explicitly authorizes those settings and one bounded load Job. Submit from a valid draft on one click and prevent duplicate submissions. |
| Progress | Show all ten stages in the right-hand column with the actual state and actionable errors. Make the active step easy to find. Keep progress attached to the active run when the user opens a historical result. Use stage or backend status for a long inference wait. |
| Results | Prioritize the independently validated Qwen3 workload explanation, deterministic scenario tags, condition-bound Root Cause, and Python recommendations with current → proposed quantities. Render coverage and validation states near the claims they qualify. Keep deterministic results visible when generation fails or is rejected. |
| Load outcomes | Pair the planned scheduled-request estimate with completed, succeeded, failed, and timed-out counts from the recorded Job. Bind both sides of that comparison to the same run. Show pending or unavailable counts explicitly. |
| Evidence | Keep Observed evidence and Retrieved sources beside the LLM answer. Give each card an explicit View chart or Read excerpt action. Include Qdrant excerpts, document and section, citation ID and provenance. Label similarity as retrieval relevance. |
| History | Reopen result records via existing artifact discovery, inspection and lineage. Show available timestamp, identity and validation state. Use exact artifact references and verified lineage to recover the available run bundle. Keep missing, ambiguous or digest-mismatched links visible. |

### Results, evidence and configuration

- Each accepted Root Cause explanation belongs to a deterministic condition.
  Link to a measured statistic or graph only when the condition or a validated
  claim resolves to the corresponding recorded metric and scope. Link Qdrant
  citations by exact chunk ID. Open the appropriate evidence view, focus the
  target, and provide a return path to the claim. Show unresolved references
  as unavailable with their source ID when present. Keep model prose intact.
- The desktop graph row shows per-Pod CPU usage, CFS throttling and memory
  working set. Use labeled time and value axes with units. Break traces at
  missing data or resets. Draw comparison levels as labeled dashed lines
  distinct from measured series. Use the observed resource limits for CPU and
  memory and a separately identified analyzer policy reference for throttling.
  Keep unavailable HTTP telemetry visible as a coverage limitation.
- During a live run, append new Prometheus samples for the active workload
  and run window as they become available. Before the first sample, show
  the waiting state. Maintain the selected run identity when browsing older
  results. Historical plots show their recorded snapshot.
- Recommendation values come from the deterministic analyzer. The
  **Apply Recommendations** button below Evidence & Sources loads compatible
  values into the editable Custom trial draft. **Execute Experiment** starts
  the trial using the displayed settings. **Apply Configuration** remains
  available for a separately confirmed workload update from the active result.
- For retained results, use only explicitly linked artifacts. Workload
  identity or overlapping timestamps alone may not establish that an
  observation belongs to a specific load Job. When no verified Job is
  linked, keep actual counts unavailable and show the retained observation
  window. Shareable result links must resolve within the available artifact
  catalog without an implicit rerun.

### Application states

Design idle, configured, invalid, preparing workload, running, completed,
partially available, and failed views. Show terminal or cooperative
cancellation states where reported by the backend. Expose a cause and recovery
path for dependency outages, rollout failures, incomplete measurement
coverage, inference timeout or rejection, and missing history. Keep completed evidence readable after an independent stage
fails. Only a verified rollout or terminal Job record can establish its
respective success.

## Desktop layout

Place Application Resources and Load Experiment in equally sized panels
across the top. Align the Traffic mode field with the second row of resource
inputs. Use labeled circles on a horizontal track for both independent preset
selectors and indicate the selection with a filled center. Keep the prior
run's load totals labeled separately. Use larger section headings than
nested panel titles. Align the History button to the pipeline rail.

Replace the execution action area with a horizontal elapsed-time track after
submission. Show preparation while the workload is verified and start the
countdown from the observed load Job start and configured duration. At zero,
show that the time window elapsed and wait for the Job outcome. Metric
collection, inference and validation continue in the separate pipeline.
The Figma interaction previews the countdown and chart updates in
accelerated steps. The three plots start empty and append illustrative
samples on the same timeline. The axes and comparison lines stay fixed
throughout playback.

Above the main answer, show the incident, workload, observation window and
telemetry coverage in one row. Give the answer a single wide card with the
actual inference model, validation state and deterministic scenario tags in
its header. Use square edges for scenario warning tags. Use equal-width
sections with matching heading styles for Summary, condition-bound Root
Cause and Recommendations. Keep a fixed-height recommendation block with
one static row per resource and separate Current and Recommended columns.
Keep the table header visible and scroll the rows when they overflow. Put chart and citation actions inside
their cards in the adjacent Evidence and Sources column. Align the bottom
of Apply Recommendations with the answer card.

Give the three graphs equal-width, equal-height cards that fill the bottom
row. Place circular markers to the left of the ten stage labels and connect
them with a continuous vertical line. Keep each row neutral. Waiting stages
have a stationary muted dot. While running, the neutral center dot grows to
the inner edge of the ring and returns to its resting size through
intermediate sizes. Honor reduced motion with a static
filled dot and accessible status. Use green only for a completed stage
marker, with state text available to assistive technology. Keep failures and
errors actionable.

The 1440px wireframe uses named Inter styles. The title scale is 32px for
the page, 24px for sections, 20px for panels and 18px for subsections. Body
text uses 16–18px, with 12px chart ticks to preserve legible axes. Center
pipeline labels in their cards. Title icons stay monochrome and green is
reserved for completed pipeline markers. The content is illustrative.

## Desktop visual system

The dark theme uses navy glass with cyan accents. The light theme uses
pale blue and lavender with a deep teal action color. Both use a soft
gradient behind frosted panels and more opaque surfaces for inputs,
technical copy and charts. Manrope carries the heading hierarchy. Inter
supports body text and labels, and IBM Plex Mono distinguishes resource
values and countdown digits.

A softly blurred illustration of layered membranes sits behind the glass
panels. Only the backdrop drifts, on a roughly 30-second loop. The approved
layout, labels and charts stay fixed. Use the resting artwork for reduced
motion.

Color, spacing and radius variables support consistent reuse. The main
prototype includes theme switching, run history, evidence overlays and
accelerated chart playback. The design samples show empty, pending,
dependency error and inline execution approval states. Mobile design is on
hold.

Preserve WCAG 2.2 AA contrast and keyboard requirements for implementation.
Use visible focus, explicit labels and units, text alongside status colors,
keyboard-operable controls and dialog focus management. Provide chart labels
and a readable summary or table for critical values.

## Implementation boundaries

Use the existing FastAPI, Kubernetes approval, durable operation, artifact,
and provenance contracts. Python owns findings and recommendation quantities.
Qwen3 contributes independently validated explanation. Qdrant contributes
retrieved operational guidance. Kubernetes and Prometheus supply observed data.
Preserve the distinction throughout the UI. Verify the redesign with offline
fixtures and browser coverage across viewport sizes. Live experiments and
Kubernetes mutations remain outside design and UI verification.
