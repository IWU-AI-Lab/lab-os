# Research round 2: the shared brief (read all of it first)

## Why there is a round 2
A first round ran last night in the cloud. Those sessions could not open most websites (openai.com, arxiv.org, huggingface.co, shops), so much of it is "search snippet only". The builder found the ideas weak: obvious, gadget-like, or already in the backlog. This round runs on the builder's own laptop, where web pages open. The bar is much higher.

## The project (lab-os)
Repo: /Users/joshuacyin/Code/lab-os (read-only for you). A student's project at a university AI lab: one portable Python "brain" that connects the lab's robots. Devices (`config/devices.yaml`): SO-101 arms (so101-white is lab-os's; so101-green is a borrowed training set: never recalibrate from lab-os, never change motor IDs/firmware, never modify the `lerobot` conda env), two xArms, a Yahboom Raspbot V2 camera car (raspbot1, Raspberry Pi 5), three Meta Quest 3 headsets (WebXR teleop), a Newline interactive display, Raspberry Pi touch screens, phones, USB cameras, a lab desktop with an NVIDIA GPU. A voice assistant with personas (J.A.R.V.I.S., the Lab Assistant). AI models (Claude, Gemini, GPT) drive the robots through lab-os's MCP server (`src/lab_os/tools/`). Pages work offline. Student budget. The builder graduates in May 2027.

Read first: `docs/plan/vision.md`, `docs/plan/builder-vision.md`, `FEATURES.md` (what works today), `SAFETY.md`. Then read the code that your topic touches (`src/lab_os/`, `src/lab_os/plugins/`, `docs/dev/`).

## Do not re-suggest (hard rule)
1. **Every idea in `docs/plan/ideas.md`** (90 KB). Read its headings and grep it for your topic before you write any idea.
2. **Every idea from round 1.** Read the round-1 files: `git -C /Users/joshuacyin/Code/lab-os show origin/impromptu-research:research/<file>` for `00-morning-digest.md`, `01-existing-work.md` … `07-feasibility.md` (run `git -C /Users/joshuacyin/Code/lab-os fetch -q origin impromptu-research` first). At least read the digest and the file of your own topic in full, and skim the rest.
3. **What already works** (`FEATURES.md`).

Mention an existing or round-1 idea ONLY when you found **a much better approach** or **something crazy that it makes possible**. Then label it `Better approach to: <the existing idea>` and say in one line why the new way is clearly better. Never re-list an idea just to agree with it.

## The builder's feedback on round 1 (follow it)
- Rejected as useless or pointless: a WLED light strip for robot state; "train pick-cube in MuJoCo, run it on the arm"; NFC stickers to move a page between screens (needs extra stuff, and it was close to an existing idea).
- Rejected as framed: "a camera sees a hand and the arm stops". The builder's hint: the interesting version is the arm **putting an object in a person's hand** (human-robot handover).
- "A fast live voice model in front, a slow model with tools behind" is **too simple**. The goal is **near-human conversation speed and feel**: full duplex, interruptions, backchannels ("mm-hm"), turn-taking prediction, sub-300 ms response, while it can still act on robots.
- LeLab can recalibrate the green arms. That is fine; do not raise it.
- The builder mentioned "OpenAI's recent skydive" as an example of much faster AI interaction. Round 1 could not confirm it exists. If your topic touches it, try hard to find it (OpenAI blog, X, news, Hacker News, Reddit, December 2026); if you cannot find it, say so in one line and move on.

## The quality bar
- **Fewer, better ideas.** 6–12 strong ideas beat 30 weak ones. Cut anything a smart reader would call obvious, a gadget, a toy with no use, or "buy product X".
- For each idea, answer: **what can a person in the lab do with this that they could not do before?** If the answer is weak, cut it.
- Prefer ideas that **combine what lab-os already has** (arms + Raspbot + Quest + voice + MCP + many screens + AI models) in a way nobody else has, over ideas that add a new device.
- Give each idea a **"crazy version"**: the most ambitious form that is still physically possible for a student lab in 2027.
- **Evidence:** cite real papers, repos, videos and demos that you opened (link them). Mark each fact `verified` (you opened the page) or `unverified`. Today is 2026-12-15; your training data is old, so look for 2025–2026 work.

## How to research (web access works here, so use it)
- Use WebSearch (mode "extended" for recent, niche or hard items) with many different phrasings, then OPEN the pages with WebFetch. Don't trust snippets.
- If WebFetch fails on a site, try `curl -sL -A "Mozilla/5.0" <url>` in Bash, the arXiv abstract page or API (`https://export.arxiv.org/api/query?search_query=...`), the Hugging Face API (`https://huggingface.co/api/models?search=...`), or `gh api` / `gh search repos` for GitHub. Report a site only as blocked after these fail.
- Check GitHub projects with `gh api repos/OWNER/REPO` (stars, pushed_at, license, archived).
- Don't put any person's name, email or the university's name in a search.

## Rules
- Do not change anything in the repo or on GitHub. No git commits, no pushes, no issues or comments. Don't run lab-os, its tests, or anything that touches a robot. Don't install anything. If you clone a repo to read it, clone into /private/tmp/claude-501/s/651435731115/scratchpad/round2/clones/ and don't run its code.
- Write exactly one file: the path your task gives.

## The report
The builder reads in ASD-STE100 Simplified Technical English: verb first for instructions, short sentences, active voice, one word for one meaning, no idioms. Names stay as they are.
1. **Top ideas** (at most 8 lines): one line each.
2. **Each idea:** the name; inspiration or source; what a person can do with it that they could not before; how it uses what lab-os already has (name the code or page); the crazy version; evidence (links, verified or not); cost and effort (coding sessions of about 2 hours; hardware with prices); the main risk; the first experiment (one day or less); `New` or `Better approach to: …`.
3. **Cut list:** ideas you considered and cut, one line each with the reason (this shows the builder you looked).
4. **Method:** searches run, pages opened, sites that failed.

When done, reply with only the file path and the "Top ideas" list.
