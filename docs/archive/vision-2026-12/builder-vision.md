# What the builder wants from lab-os

*Archived 2026-12-23. The final record of these discussions is `handoff-2026-12-21.md` in this folder.*

**Draft for review, 12 December 2026.** This handoff records the builder’s answers in the design discussion. It adds no jobs or priorities to the [current plan](../../plan/current-focus.md).

## Start with a visitor

The university has a few minutes with a group of visitors. The group might never enter the lab. The builder brings the equipment to them.

The builder starts lab-os. A visitor puts on the Quest and controls an arm. Everyone else can see what the visitor does and how the arm responds.

**Could the builder still give that demonstration in another room, with no internet, no speakers and one device missing?** This is a proposed design check. It makes the cost of each new dependency visible.

## What the builder said

| Question | Answer |
| --- | --- |
| Who comes first? | Visitors. The lab is the main home of lab-os. Students should also find it useful between visits. Other universities are a possibility. |
| How much autonomy? | Keep a person involved in physical work. Defer unattended physical action. The system may be off for long periods. |
| How important is engineering help? | Creating something with the assistant matters. A complete engineering workflow has lower priority than robot interaction today. Software or another digital result counts. |
| What should survive graduation? | A useful system that the builder can take home. The builder expects a travel router, laptop, modest desktop, personal phone and several old phones. Buying one or two robots may be possible. |
| What remains unknown? | The exact home equipment, budget and most useful daily task. The builder has more ideas in a Google Doc and plans to share them later. |

### Five years from now

The builder wants all three outcomes. Each asks for different evidence.

1. **Surprise an expert.** Show something that would interest people at the frontier of research or technology. A research breakthrough is an ambition.
2. **Earn daily use.** Help with a task often enough that the builder chooses lab-os even when nobody is watching.
3. **Come close to the experience of working with J.A.R.V.I.S.** Help the builder design or create something real. Keep the result so someone can see what the assistant contributed.

### One environment, optional assistants

The builder wants to connect and disconnect capabilities independently. The following examples describe intended behavior. Oracle should check what already works.

- Disconnect an assistant from an arm. Manual control should remain available to an authorized person through the normal controls.
- Disconnect every controller. The robot should accept no new motion. The existing safety rules determine what happens to motion already under way.
- Let one assistant work on a supervised robot task while another designs something. A third could coordinate other agents.
- Replace a failed assistant without restarting unrelated work. Several assistants may work at once. Only one controller may drive a given robot at a time.

The [existing vision](../../plan/vision.md) calls for one portable brain. The builder wants the option of several assistants. These goals can coexist if the brain retains shared device state and enforces permissions.

### A gesture the builder wants

Imagine tapping a phone near one device and then near another. The item on the first display appears on the second. A hand gesture could serve the same purpose.

The builder also wants to explore projectors and holograms. The builder may eventually try to design a hologram with lab-os.

**What should travel with the item?** A page address, a particular view, and a continuing task are different promises. Treat permission to control equipment as a separate decision.

## Existing constraints to keep

These come from the repository. Check the current [agent rules](../../../AGENTS.md), [safety rules](../../../SAFETY.md) and [place configuration](../../dev/places.md) before proposing changes.

- The builder graduates in May 2027. Keep lab-specific details in the place configuration. The lab’s equipment and other students’ work must remain usable after lab-os leaves.
- Keep robots thin. Preserve the borrowed equipment rules. Keep one source of device state and one set of motion rules.
- Plan for local operation and missing services. Identify which functions need a network, a provider, a microphone, a camera or a particular input device.
- Keep essential controls available on a phone, a Pi touchscreen, a laptop and the Quest. The builder accepts different levels of visual detail.
- The room has no ceiling camera. A room model must distinguish earlier observations from what a camera can see now.

## What the Core studies taught us

The builder wants a visual redesign and values the time already spent testing the working system. These preferences come from the design discussion.

| Study | What to carry forward |
| --- | --- |
| [Starforge](../../design/core-redesign-concept-claude-starforge.html) | The early favorite. The Core turns its particles into a visual answer. See also the [real-model study](../../design/core-concept-starforge-real-models.html). |
| [Lyra](../../design/core-redesign-concept-codex-lyra.html) | The builder valued its polish. A visitor may have no speakers, so the main experience must work in silence. |
| [Vesper](../../design/Vesper.html) | The builder ranked its Core alongside Starforge. Leave Sketch and exploded views in the experiment. |
| [Helios](../../design/core-redesign-concept-codex-helios.html) | The builder requested this combination of Vesper and Starforge. It is a candidate for comparison. The builder has yet to select a replacement for the hub. |

The [design language](../../design/DESIGN.md) and [dictionary](../../design/dictionary.md) still apply to the working pages. A projection in a concept does not establish a live robot connection.

## Suggestions from the discussion

These names identify proposals. The builder agreed to start with the Oracle review. No implementation order follows from this table.

| Proposal | Question to investigate | Builder’s position |
| --- | --- | --- |
| Oracle | What already works, what needs protection, and where does the code limit the vision? | Start with an independent [review](oracle-brief.md). |
| Aurora | Could a fresh interface reuse the tested brain, tools and controls? | Explore a fresh design. Account for the investment in testing. |
| Prometheus | Can experience improve the next attempt and eventually the method used to learn from mistakes? | Keep it experimental. No unattended physical trials. |
| Atlas | Can a room model combine a prior scan with current, limited observations? | This overlaps an [existing idea](../../plan/ideas.md#hybrid-3d-lab-digital-twin-and-live-front-only-3d-perception). |
| Relay | What is the simplest way to move an item between displays with a phone or a gesture? | The builder described the interaction. The name and implementation options came from the assistant. |
| Eclipse | How much visual detail can each device support while the controls stay responsive? | A graphics concept is welcome. Access on weaker devices matters more than identical effects. |

## First conversation for Vision & Planning

Start with the builder’s words. Ask about the choices that would change the plan. The following questions are suggestions.

1. Which visitor experience must still work if setup time runs short?
2. What did you do repeatedly this week that you wish lab-os could help with?
3. When you move a view between screens, what should stay on the first screen?

When the builder shares the Google Doc, compare it with [ideas](../../plan/ideas.md), [use cases](../../plan/use-cases.md) and the [decision log](../../plan/log.md). Identify duplicates and conflicts before proposing edits. Keep new ideas in the existing backlog once the builder accepts them.

When Oracle reports back, compare its evidence with the builder’s priorities. Keep factual disagreements separate from choices about what matters. Leave the current plan in place until the builder reviews the proposal.

## Prompt for a new Vision & Planning session

```text
Lead Vision & Planning for lab-os. Follow AGENTS.md.
Read docs/plan/builder-vision.md and the existing vision, focus and use cases.
If the draft is missing from your worktree, read it under /Users/joshuacyin/Code/lab-os/docs/plan/.

Start by telling me where my priorities agree with the existing plan and where they differ.
Challenge my assumptions. Explain what you would preserve and what you would reconsider.
Ask one short group of questions about decisions that would change the plan.
I will share more ideas from a Google Doc later. Start with what you have.

Oracle will review the implementation independently. You can work in parallel.
Keep my decisions separate from your suggestions. Propose a roadmap in chat for my review.
When I share Oracle’s findings, explain which recommendations you would change and why.
Leave files, issues and hardware unchanged during this discussion.
```
