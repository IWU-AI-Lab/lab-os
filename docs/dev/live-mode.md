# The live mode

One open call with a model that hears, sees and speaks (issue #756). The hub's **Live** button starts and ends it. The normal voice (push-to-talk, the wake word, conversation mode) does not change.

## How it works
| Part | File | What it does |
|---|---|---|
| The page | `src/lab_os/web/live.js`, the Live part of `design.html` | The microphone, the camera, the voice, the Live panel. It silences the voice when it hears a person |
| The session | `src/lab_os/hub/live.py` | One session at a time, the permitted tools, corrections, the words in the conversation, the cost, the end |
| The interface | `src/lab_os/ai/live.py` | `LiveService`: what each service must do. The page and the tools do not know which one runs |
| The services | `src/lab_os/ai/live_services/gemini.py`, `openai.py` | One file for each service |
| The settings | `config/models.yaml` → `live` | The model, the voice, the prices, the note. The first entry is the default. An assistant's own voice wins: `live_speakers:` in its persona file |

- **The sound's way.** With Gemini, the sound and the pictures go through the brain (`relay`). With OpenAI, they go between the page and OpenAI (`webrtc`), because GPT-Live takes a camera only that way. The brain makes the connection with its key, so the page gets no key.
- **The tools.** `permitted` in `hub/live.py` permits the tools that only read, the page tools (`open_page`, `open_on_device`, `bring_back`, `set_up_the_room`) and each robot's stop. The brain refuses every other tool, also when the model asks for it.
- **"Done" is true.** For `open_page`, the page tells the brain when the window is open. Only then does the model get the result.
- **Corrections.** Each tool call runs in the background. When the person speaks again and asks for the same kind of thing, the brain cancels the call that still runs. All page tools are one kind.
- **The end.** The session ends with the button, after 3 minutes in which nobody speaks, when the page closes, and at the monthly budget (a paid service only).

**To add a service:** write one file in `src/lab_os/ai/live_services/` with a class `Service(LiveService)`. Add one entry in `config/models.yaml` → `live`, with the file's name as `service`.

## The measurements (2026-12-23)
The same recorded sentences went to both services, from a hub page in Chrome on a laptop. The robots were simulated (`lab-os serve --simulate`). Times are the median, with the fastest and the slowest try in brackets.

| | Gemini (`gemini-live-1`) | OpenAI (`gpt-live-1.2`) | Tries for each |
|---|---|---|---|
| End of your sentence → first sound | 2.4 s (1.6 to 3.0) | 2.0 s (1.8 to 2.4) | 12 |
| End of your sentence → the page is open | 1.8 s (1.0 to 2.0) | 2.5 s (1.5 to 3.3) | 12 |
| You interrupt → the voice stops | 0.19 s (0.17 to 0.20) | 0.17 s (0.15 to 0.19) | 10 |
| "Open the SO-101 Monitor", then "No, the Command Center" → the Command Center is open at the end | 10 of 10 | 10 of 10 | 10 |
| Cost for each minute | $0 (free key) | $0.051 (the camera adds $0.02) | |

- "First sound" is any word of the answer. OpenAI often says "One moment" first, and then opens the page. Gemini opens the page first, and then speaks.
- The page needs about 0.7 s of the opening time to close the window that is open before.
- The page itself silences the voice after 0.15 s of speech. So the stop time is almost the same for both services.
- "What do you see?" with the camera on got a right answer, and "Move the arm to the home pose" got a refusal: one try for each service. Nothing moved.
- The OpenAI tests cost $0.52.

**What broke:**
- **Gemini:** in the first run, 2 of 10 corrections failed. Gemini said "opening the Command Center" and did not call the tool. The instructions now say that only the tool call does the work, and that it comes first. The second run (the table) had no failure.
- **OpenAI:** nothing failed. Its transcript has spaces before the commas. The brain removes them.

**Not measured:** a real room, with a loudspeaker near the microphone and with other people. Lab step VO.34 checks this.

## Limits
- Gemini's free key permits 20 sessions a day and ends a session after about one hour. The page then shows a sentence.
- OpenAI bills at least 15 s for each session.
- OpenAI's camera needs a browser with H.264. Some Chromium builds do not have it. The Camera switch then says so.
