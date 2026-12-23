# Oracle — independent review of lab-os

*Archived 2026-12-23. The final record of these discussions is `handoff-2026-12-21.md` in this folder.*

**Draft assignment, 12 December 2026.** Use this brief in a fresh session. Return an assessment for the builder and Vision & Planning. This assignment authorizes investigation only.

## Decision to support

**What should lab-os preserve, change or investigate next to serve visitors, students and the builder at home?**

Start with the working system. The builder has invested substantial time in lab testing. Identify which behavior depends on that work before recommending changes.

Read the [builder’s account](builder-vision.md) for intent. Treat the proposed projects as questions. Challenge the assumptions behind them, including the assumption that the project needs a new architecture.

## Scope and working rules

1. Follow [AGENTS.md](../../../AGENTS.md). Record the branch, full commit ID, date and any local differences relevant to the review. Identify the two handoff drafts separately.
2. Read [current focus](../../plan/current-focus.md), [vision](../../plan/vision.md), [features](../../../FEATURES.md) and [safety](../../../SAFETY.md). Search the [log](../../plan/log.md) and [GOTCHAS](../../dev/GOTCHAS.md) by topic.
3. Work read-only. Leave the working tree, issues, pull requests, configuration and running services unchanged. Keep the report in the conversation unless the builder requests a file.
4. Use source code, test descriptions, existing results and records of lab work. Follow the current restriction on running tests. Do not start the brain or access hardware.
5. Exclude secrets, personal data and local recordings. Keep private code and lab data out of external queries. Use public sources for comparisons.
6. Keep Oracle independent of the concurrent planning discussion. Record any missing information as an open question. Continue the parts of the review that do not depend on it.

If the session prompt authorizes parallel reviewers, divide the work by subject. Give each reviewer the same revision and read-only scope. The lead checks the original evidence for every major finding and resolves contradictory reports. A single reviewer can use the same outline.

## Start with five user situations

Trace each situation from the person’s action to the visible result. Identify who owns the state, who grants permission and what happens when a dependency disappears.

| Situation | Follow this path | Look for evidence of |
| --- | --- | --- |
| A short visit away from the lab | Start with a travel router, laptop, Quest and arm. Consider an unavailable internet connection and silent displays. | Setup dependencies, local fallbacks, spectator visibility, recovery and an orderly handover to the next visitor. |
| A student takes manual control | An assistant disconnects during a supervised task. A student wants to use the normal manual controls. | How the task ends, who releases control, what STOP means, and what the student must do before resuming. |
| Several assistants work at once | One assistant works with a robot. Another works on a project. A third coordinates tasks. | Shared state, task identity, permission boundaries, cancellation, spending and what survives a provider failure. |
| A view moves to another display | A person selects a view on a phone and sends it to a second screen. The destination disconnects. | What transfers today, what the destination can see, and whether viewing and controlling remain distinct. |
| The builder takes lab-os home | Consider a cold start with a different place configuration, no university services, no lab hardware and a modest desktop. | Hidden lab dependencies, stale state, restart behavior, resource requirements and a useful workflow with no robot attached. |

These are review scenarios. Mark the steps the system cannot perform today. Do not present a proposed workflow as an existing feature.

## Follow the implementation

Use these starting points. Verify the actual callers and behavior at the reviewed revision.

| Area | Where to start | Questions |
| --- | --- | --- |
| Brain and devices | [Startup](../../../src/lab_os/cli.py), [devices](../../../src/lab_os/devices.py), [plug-ins](../../../src/lab_os/plugins/), [places](../../dev/places.md) | Which parts can start independently? Where does adding a robot require changes outside its plug-in? |
| Controllers and permissions | [Teleoperation](../../../src/lab_os/teleop/), [AI stop handling](../../../src/lab_os/ai_stop.py), [AI Control](../../../src/lab_os/hub/ai_control_api.py), [robot tools](../../../src/lab_os/tools/) | Do manual input, AI tasks and external tools agree about control ownership, STOP, lost input and recovery? |
| Assistants | [AI clients and task loops](../../../src/lab_os/ai/), [personas](../../../src/lab_os/personas.py), [MCP tools](../../../src/lab_os/tools/mcp_server.py) | Which responsibilities belong to a persona, model, agent or controller? Which are coupled? What can run with no AI? |
| Screens and input | [Hub](../../../src/lab_os/hub/), [screen handling](../../../src/lab_os/hub/screens.py), [protocol](../../dev/protocol.md), [shared web code](../../../src/lab_os/web/) | Where do device state, input and presentation meet? Which parts could a new interface reuse? |
| Reliability and maintenance | [Simulation](../../../src/lab_os/simulation.py), [tests](../../../tests/), [lab checklist](../../guides/lab-checklist.md), [development setup](../../dev/dev-setup.md) | What has lab evidence? What has only automated coverage? Which failures recur? Which changes would cost a future student the most effort? |

Check the [design language](../../design/DESIGN.md), [dictionary](../../design/dictionary.md) and approved [hub concept](../../design/hub-concept.html#skip) when reviewing the interface. Compare the four Core studies linked in the [vision draft](builder-vision.md#what-the-core-studies-taught-us). Identify essential controls on the 800 × 480 Pi, phone, desktop and Quest.

## Challenge the proposed directions

- **Aurora and Eclipse.** Compare keeping the current pages, changing one visual component, and building a separate interface over existing services. Identify the smallest comparison that could settle the choice. Account for repeated lab checks and access without advanced graphics or audio.
- **Relay.** Trace the existing screen transfer path before proposing a new one. Compare a simple screen selector with a gesture. Specify what must survive transfer, cancellation and loss of the destination.
- **Atlas.** Separate a display of the room from evidence an assistant can use. Compare the [existing twin proposal](../../plan/ideas.md#hybrid-3d-lab-digital-twin-and-live-front-only-3d-perception) with a smaller approach. Consider camera coverage, uncertainty, age of observations and home hardware.
- **Prometheus.** Distinguish recalling earlier attempts, improving a task strategy and improving the learning method itself. Propose a simulation-only comparison with a fixed baseline, unseen tasks and equal resource budgets. Keep evaluation criteria, permissions and safety rules outside the proposed learning process. State which result would disprove the claimed improvement.

Look for maintained implementations, research papers and documented results before recommending new work. Cite primary sources with dates and direct links. Explain the fit, limitations and cost of each serious alternative. Identify what would have to be new to justify a research claim.

## Evidence standard

For each important finding, give the affected user, consequence, evidence, confidence and a way to check the claim. Cite the reviewed commit and the relevant file, symbol and line range. Include evidence that weakens your conclusion.

Distinguish observed lab results, behavior inferred from code, claims in documents and open hypotheses. A test file shows intended coverage. It cannot establish that the test passed. Never invent measurements, performance limits or probabilities.

Rank findings by consequence, frequency when known, and reversibility. Give safety concerns immediate visibility. Explain the cost of leaving each major issue alone. Recommend the smallest reversible change and a way to reject it if it performs poorly.

## Deliverables

Lead with a one-screen summary for the builder. Put the evidence and detail below it.

1. **Decision summary.** Name the strongest existing design choice, the largest supported risk, and the first decision the builder should make.
2. **Current architecture.** Draw the observed path from each input to a device and back to a screen. Show shared state and control ownership. Mark unknown paths.
3. **Preservation checklist.** List the visitor and student workflows a redesign must retain. Link existing checks and flag missing evidence.
4. **Findings and alternatives.** Give a ranked table with evidence and confidence. Include duplication, reliability, provider dependence, performance and maintenance costs.
5. **Research assessment.** Compare the proposed experiments with existing work. Give a baseline, a measurable outcome and a stopping condition for each recommended experiment.
6. **Proposed sequence.** Separate the next lab visit, the period before May 2027 and the move home. Show dependencies, what can wait and what can be dropped.
7. **Handoff to Vision & Planning.** List decisions that depend on the builder’s preferences. State what remains unverified and which findings could change the proposed order.

Finish with the review limits, including “not tested” where applicable. Leave approval of the roadmap and any implementation to a later decision.

## Prompt for a new Oracle session

```text
Begin Oracle, an independent, read-only review of lab-os. Follow AGENTS.md.
Read docs/plan/oracle-brief.md and docs/plan/builder-vision.md.
If the drafts are missing from your worktree, read them under /Users/joshuacyin/Code/lab-os/docs/plan/.

Complete the investigation and all deliverables in the brief. Give me the report in chat.
You may use up to three parallel read-only reviewers if available.
As lead, verify major findings against the same revision and check conflicting evidence yourself.
Compare the proposed directions with existing work. Cite the code and primary sources.
Challenge the proposals, including the case for a redesign.

Leave files, issues, services and hardware unchanged. Do not run tests.
Work independently of Vision & Planning. End with a short handoff I can paste into that session.
```
