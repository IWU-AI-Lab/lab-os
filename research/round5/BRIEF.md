# Round 5 brief: three big ideas on top of the live mode

Read first: /private/tmp/claude-501/s/651435731115/scratchpad/round3/BRIEF.md (the project and the rules: ASD-STE100, verified/unverified with links, privacy, no repo changes, no robots/servers/tests, Method section). Then /private/tmp/claude-501/s/651435731115/scratchpad/round4/40-design.md (the live mode design the builder agreed: one streaming session, the model that sees also acts, local reflexes and a motion executor, Gemini 4 Live on the free key, no depth camera, SO-101 arms + Raspbot). Skim round4/31-vision.md and 32-proof.md for what is known about pointing and zero-shot success. Do not repeat them.

The builder liked three new ideas (checked: none is in docs/plan/ideas.md or earlier research rounds). Each report must answer:
1. **Existing work:** papers, products, open projects, demos (2023–Dec 2026) closest to the idea. What they built, measured results, open code (stars, licence, last commit). Be thorough; say what is genuinely new for lab-os.
2. **Does it work?** Honest evidence on the hard part, with numbers. What success or usefulness is realistic on SO-101 arms with today's models.
3. **The design for lab-os:** on top of the live mode; what it reuses in the code (read origin/main with `git show`), what is new, what changes a safety rule (those pull requests stay open for the builder).
4. **The demo:** what a visitor sees in 1–2 minutes, and why it impresses.
5. **The first experiment** (one day, fake arm or recorded pictures first), what to measure, pass marks.
6. **Risks and the cut version** (the smallest version that is still worth it).
About 150–250 lines. Fewer, stronger facts.
