# 61. The voice of J.A.R.V.I.S. after `tts-1-hd`

Research only, 2026-12-17. Nothing here is a plan or a decision. "Verified" means that I opened the page or the model card. "Unverified" means search text only. I did not listen to samples. I did not run models or programs that use API keys.

## Short answers
1. **Yes, `tts-1-hd` stops on 2027-01-06**, in 20 days. OpenAI has no way to keep `fable` after that date. OpenAI's closest path to a British male voice is a **voice from a text description** ("prompt-to-voice"). It is free to make and open to all API customers, but it works **only with GPT-Live** ($0.05 a minute).
2. **The realtime models can read text, but they are not text-to-speech models.** `gpt-realtime-2.1-mini` reads well (#675). GPT-Live's own guide says: when the exact words are necessary, play the audio from the application. Gemini Live has no text-only reading mode.
3. **An accent change by instruction in the middle of a session works** (instructions can change at any time). **The voice cannot change** after the first audio. Accent drift towards American is reported for OpenAI realtime and is strong for Gemini 3.8 Live. ChatGPT's voice mode uses GPT-Live-1.1.
4. **One live model for all voice is not the best design for lab-os.** Keep one voice of record: a text-to-speech voice that speaks every answer. A live model can come later for conversation mode only.
5. **Better voices exist now.** Local and free: **Phonon 31M** (Apache 2.0, 7 British male voices, ranks above Kokoro) and **Ming-3.0-tts 0.5B** (MIT, a British male voice `UK_George`, and voice design from a text). Cloud: **Gemini 3.8 Flash TTS** (rank 8 of all voices, British voices, $0.015 a minute, the code path exists) and **ElevenLabs v4 Turbo** (rank 2, $6 a month).

## 1. `tts-1-hd`, `fable` and OpenAI's other paths
- **The end date.** `tts-1`, `tts-1-hd` and `gpt-4o-mini-tts` all stop on **2027-01-06**. The replacement for each is `gpt-realtime-2.1-mini` (verified: [deprecations](https://developers.openai.com/api/docs/deprecations)). `gpt-realtime` and `gpt-realtime-mini` stop on 2027-01-20.
- **`fable` goes away.** The text-to-speech guide says: if you use `fable`, `nova` or `onyx`, "choose a different voice before migrating" to the Realtime API. It recommends `marin` or `cedar` (verified: [text to speech](https://developers.openai.com/api/docs/guides/text-to-speech.md)). `gpt-realtime-2.1-mini` refuses `voice: fable` (#675, GOTCHAS).
- **No newer OpenAI text-to-speech model.** The price page lists only `tts-1`, `tts-1-hd` and `gpt-4o-mini-tts` for speech (verified: [pricing](https://developers.openai.com/api/docs/pricing)). `gpt-realtime-2.1-mini` "isn't a supported model for `/v1/audio/speech`" (verified, text-to-speech guide).
- **`gpt-audio-1.5`** (Chat Completions with audio out) is not on the deprecation list. Its model page names no voices (verified: [model page](https://developers.openai.com/api/docs/models/gpt-audio-1.5)). Audio out costs $64 for 1 million tokens, about 3 times `gpt-realtime-2.1-mini`. I found no evidence that it has `fable` after 2027-01-06. Not tested.
- **OpenAI custom voices** (verified: [custom voices](https://developers.openai.com/api/docs/guides/custom-voices.md)):

| | From a text description | From a recording |
|---|---|---|
| Who may use it | "Generally available" to all API customers | "Only eligible customers"; contact OpenAI Sales |
| What it needs | A text only. No reference recording | A consent recording (the speaker reads a fixed phrase) and a sample of up to 60 s, from **the same person** |
| Where it works | **GPT-Live only.** "They aren't supported by the Text to Speech, Realtime, or Chat Completions APIs" | GPT-Live, Text to Speech API, Realtime (`gpt-realtime-2.1-mini`), Chat Completions with audio |
| Cost | "Creating a prompt-generated voice is free". Speech bills at GPT-Live's session rate ($0.05 a minute active) | Not published |
| Limits | 100 voices for each organization | 20 voices for each organization |

- **A British male voice from OpenAI:** a text description such as "a man in his fifties, a refined British (Received Pronunciation) accent, calm, low, dry, formal" is allowed. OpenAI's rules say: "Don't request imitation of a named person, public figure, or fictional character." So the description must not say "J.A.R.V.I.S." or name an actor (verified, custom voices). The accent is part of the voice, not only an instruction. This is the strongest OpenAI defence against drift (see 3).
- **The recording path** needs a real British man who gives consent (for example a staff member or a paid voice actor), and OpenAI's approval. The guide does not say which text-to-speech model a recording voice uses after 2027-01-06 (unverified gap).

## 2. Do the live models do plain text-to-speech?
- **`gpt-realtime-2.1-mini`:** #675 measured 27 of 29 texts word for word, first sound after 0.33–0.56 s, about $0.026 a minute (`docs/dev/voice-models.md`). Its model page calls it a "distilled reasoning model for faster, lower-cost realtime voice interactions". It has tools and image input. Its knowledge cutoff is 2024-09-30 (verified: [model page](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini)). The page does not recommend it for text-to-speech.
- **GPT-Live 1.1:** endpoint `v1/live/sessions` only. "Speech generation" is "Not supported" (verified: [model page](https://developers.openai.com/api/docs/models/gpt-live-1.1)). To read a fixed text, send `session.instructions.append` with "read this exactly". The guide adds: "When exact wording or verified delivery is required, use application-controlled playback" (verified: [Live prompting](https://developers.openai.com/api/docs/guides/live-prompting.md)). It bills for the session's time, also when it waits.
- **Gemini Live (`gemini-3.8-live`):** a conversation model. Users on Vertex asked for text out plus their own text-to-speech and got "Unsupported modality for Vertex Live API" (verified: [Google forum](https://discuss.ai.google.dev/t/gemini-live-3-8-follows-british-english-accent-instructions-less-consistently-than-3-1-flash-live/184558)). Google's text-to-speech models are the right tool for reading.

| Path for one 15 s answer | First sound | Cost of the speech | Reads word for word |
|---|---|---|---|
| `tts-1-hd` (today) | 2.0–3.1 s | about $0.007 | Yes |
| `gpt-realtime-2.1-mini` as a reader | 0.33–0.56 s | about $0.0066 | 27 of 29 (#675) |
| GPT-Live as a reader | Not measured | $0.0125 for 15 s of session, plus set-up time | Not promised; OpenAI says play it yourself |
| Gemini 3.8 Flash TTS | Not measured (it streams) | about $0.004 ($16.49 for 1 million characters) | Yes: "treats the `text` field strictly as a verbatim transcript" |
| Local Phonon or Kokoro | Kokoro 0.33–0.53 s (#675); Phonon streams 80 ms frames | $0 | Yes |

## 3. Accent changes in the middle of a conversation, and drift
- **What the API allows (OpenAI Realtime):** `session.update` "may [be sent] at any time to update any field except for `voice` and `model`". "`voice` can be updated only if there have been no other audio outputs yet." `response.create` can carry `instructions` that "override the Session's configuration for this Response only" (verified: [client events](https://developers.openai.com/api/reference/resources/realtime/client-events.md)). So "speak British now" works as an instruction change. A change to another voice needs a new session.
- **GPT-Live:** `gpt-live-1.1` "supports custom voices with English accents"; put the accent in `session.instructions`, for example "Speak British English" (verified, custom voices). Its model page says it "maintains a more consistent accent and voice across languages" (verified). `session.instructions.append` changes instructions during a session (verified, Live prompting).
- **How ChatGPT's voice mode does it:** ChatGPT Voice runs on GPT-Live-1.1 (Plus, Pro, Business) and GPT-Live-1.1 Quip (Free, Go), since 2026-10-22 (verified: [Mixed News](https://mixed-news.com/en/chatgpt-voice-gpt-live-1-1-new-voices-german-japanese-hindi/)). GPT-Live delegates hard requests to a frontier model in the background (verified: [Introducing GPT-Live](https://openai.com/index/introducing-gpt-live)). The accent is generated by the speech model itself, so a spoken request can change it at once. That is the same mechanism as an API instruction. OpenAI publishes no detail on how ChatGPT keeps it.
- **Drift evidence:**
  - OpenAI forum, Realtime: one user's accent held in the first exchange, then went "back to an American Accent"; another wrote that "Use only British English accent" did not help; a third found the accent "very inconsistent" until he cleaned up the instructions (unverified, search text of [Accent Consistency](https://community.openai.com/t/realtime-api-accent-consistency/1113429) and [British English accent](https://community.openai.com/t/british-english-accent-in-real-time-api/1024026)).
  - OpenAI forum, 2026-03: a UK builder asked for British realtime voices; the reply (2026-06) gave no plan or date (verified: [thread](https://community.openai.com/t/timeline-for-british-uk-accent-voices-in-realtime-api/1377415)).
  - Gemini 3.8 Live: "can't stick to one accent for more than a few words"; in 10–15 min sessions it "drifts towards US English, sometimes mid-sentence". Google: "We are looking into this issue" (verified: [thread](https://discuss.ai.google.dev/t/3-8-live-accent-drifts-mid-sentence/187193), 2026-10 to 2026-11). A second thread: the accent held with a short prompt and no tools, and drifted with long prompts and tool declarations (verified, link in 2).
  - lab-os itself: `gpt-4o-mini-tts` with a style text drifted between answers (GOTCHAS, 2026-11-20).
- **Conclusion:** an accent that comes only from an instruction drifts, more with long prompts and tools (and lab-os prompts are long). An accent that is part of the voice (a designed or recorded voice, or a fixed local voice file) does not depend on the prompt. I found no paper that measures accent drift in live models.

## 4. One live model for typed and spoken messages?
The builder's idea: each voice exchange is a conversation; one message is a conversation of one round trip, and the live model speaks the answer.

| | Today's shape (text model, then a text-to-speech voice) | One live model for everything |
|---|---|---|
| Wait to the first sound | About 4 s today; with a local streamed voice, the text model's first sentence plus about 0.4 s | GPT-Live: 2.4 s median at the listener in an outside test, plus 0.9–1.1 s for a tool call ([arXiv 2611.19118](https://arxiv.org/abs/2611.19118), from report 11, verified there) |
| Cost per answer (15 s spoken) | $0.001 with a local voice; $0.004 with Gemini Flash TTS | `gpt-realtime-2.1-mini` about $0.007; GPT-Live about $0.02 for a short session, plus the backend model |
| Cost per hour of talk | About $0.20 with a local voice (hearing $0.0045 a minute plus `gpt-6-luna`); about $1 with `tts-1-hd` | `gpt-realtime-2.1-mini` $1.20–1.40; GPT-Live $3.00 plus the backend (ideas.md, "Voice: an existing framework") |
| Quality of the answer | The main text model with all lab-os tools, pictures and the task loop | `gpt-realtime-2.1-mini` is a distilled model (cutoff 2024-09); GPT-Live hands hard work to a backend, so the brain is still a text model |
| Same voice each time | Yes, with a fixed voice | The voice is fixed for a session; the accent can drift (3) |
| Text from elsewhere (task reports, greetings, STOP messages) | Read word for word | Not promised; OpenAI says to play exact text from the application |
| Without the internet | A local voice works | Does not work |
| Typed message with no sound wanted | No voice cost | Must open a session or skip the live model |

- **Who builds it which way:** OpenAI's GPT-Live is itself a split design: a fast speaking front and a "backend agent" for tools and reasoning (verified: [Live guide](https://developers.openai.com/api/docs/guides/live.md)). LiveKit Agents offers a "half-cascade": the realtime model gives text, and a separate text-to-speech voice speaks, so that "you can speak exact scripts and choose any supported voice" (verified search text, [LiveKit realtime models](https://docs.livekit.io/agents/models/realtime/); example `realtime_with_tts.py`).
- **The recommended design: one voice of record.** Every answer, typed or spoken, and every message from the task loop goes through **one text-to-speech voice** (local first, a cloud voice as the option). The text model stays the brain. Stream the text model's sentences into the voice, so the first sound comes after the first sentence. This keeps the builder's goal (one steady voice, one path) and also keeps word-for-word reports, offline use and low cost. **Later, for conversation mode only:** a live model can listen and decide turns, with text output into the same voice (the half-cascade). Then barge-in and turn-taking improve, and the voice does not change. Report 11's reflex layer and echo canceller come before this.

## 5. Better British male voices (December 2026)
The ranks are from the Artificial Analysis TTS arena, all models (verified: [leaderboard](https://artificialanalysis.ai/text-to-speech/leaderboard), [open weights](https://artificialanalysis.ai/text-to-speech/leaderboard/provider-voice/open-weights), read 2026-12-17). For scale: `tts-1-hd` Elo 1109 (rank 48), Kokoro 1060 (rank 71).

### Local and free
| Model | Elo | License | British male | Voice from a text | Hardware | Sample |
|---|---|---|---|---|---|---|
| **Phonon 31M English** (Gradium, 2026-10, built on Kyutai's Pocket TTS) | 1104 | Apache 2.0 (weights and the voices repo) | 7: Alfie, Hugh, Edwin, Spencer, Toby, Teddy, Reuben | No (design and cloning are in Gradium's cloud studio) | "a laptop CPU"; 64.5 MB; streams 80 ms frames; `uvx ptts` | [Hugh](https://huggingface.co/gradium/phonon-voices/resolve/main/samples/en/en-gb/male/2_hugh_YyKcxPG7iIgS3jsK.ogg), [Edwin](https://huggingface.co/gradium/phonon-voices/resolve/main/samples/en/en-gb/male/3_edwin_zUCxzrOrugTSis03.ogg), [all voices](https://huggingface.co/gradium/phonon-voices), [browser demo](https://huggingface.co/spaces/gradium/phonon) |
| **Ming-3.0-tts 0.5B** (inclusionAI, 2026-09) | 1175 | MIT | `UK_George` ("British, audiobooks, formal announcements") | **Yes**, from a natural-language description; also follows a reference clip | Tested on H800/H20; 0.5B, a GGUF build exists; should fit the RTX 5070 (unverified) | [model card](https://huggingface.co/inclusionAI/Ming-3.0-tts-0.5B), [voice list](https://github.com/inclusionAI/Ming-3.0-tts/blob/main/cookbooks/instruction_en.md) |
| Qwen3-TTS 1.7B VoiceDesign (2026-01) | not ranked | Apache 2.0 | By description | Yes | GPU | [model card](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign) |
| Maya1 | 1047 | Apache 2.0 | By description (its card shows a British male example) | Yes | GPU | [model card](https://huggingface.co/maya-research/maya1) |
| Fish Audio Drama 3 (2026-10) | 1279 (best open) | Fish Audio research/community licence (read it first) | By cloning only | No | Measured on H200 | [model card](https://huggingface.co/fishaudio/drama-3) |
| Breeze TTS 2 | 1232 | Research and non-commercial only | By description | Yes | H100: 3.1 times real time | [model card](https://huggingface.co/BreezeBlue/Breeze-TTS-2) |
| Voxtral 4B TTS | 1094 | CC BY-NC 4.0 | Preset voices | No | GPU | [model card](https://huggingface.co/mistralai/Voxtral-4B-TTS-2603) |

All licences: verified from the model cards. Speeds on the lab desktop: not measured.

- **A fixed designed voice (an idea):** design the voice once from a text with Ming-3.0-tts ("a calm British man in his fifties, dry, formal, low"). Keep the best clip. Then give Ming that clip as its reference for every answer. The clip is the lab's own synthetic output, so no real person's voice is used. The card says: "With a reference clip it follows that voice" (verified). Do not describe a named character or actor.
- **Reference recordings:** Fish Drama 3, OpenAI's recording voices and Gradium cloning need a recording. Use only a voice that the lab has rights to, with the speaker's consent.

### Cloud
| Service | Elo (rank) | Price | British male | Voice from a text | Account |
|---|---|---|---|---|---|
| **Gemini 3.8 Flash TTS** | 1287 (8) | $16.49 per 1M characters, about $0.015 a minute; Flash-Lite 1269 (12), $11.03 | Choose from the Extended Voice Library with its `accent` filter (British) | Yes (3.8 models) | The lab has a Gemini key; the free key allows 10 requests a day, so the main voice needs billing |
| **ElevenLabs Eleven v4 Turbo** | 1345 (2) | $0.04 per 1,000 characters, about $0.037 a minute; Starter $6 a month; free tier 20,000 Turbo characters, no Voice Library voices in the API | Yes ("George" in #675) | Yes, `POST /v1/text-to-voice/design` | New account |
| Cartesia Sonic 3.6 | 1296 (7) | $49 per 1M; Pro $5 a month (100,000 characters); free plan is not for commercial use | Not confirmed | Not confirmed | New account |
| Alibaba Qwen-Audio-3.1-TTS-Plus | 1357 (1) | $19.31 per 1M | Not checked | Not checked | New account |
| Azure Speech | HD 2.5: 1159 (33); Neural: 1033 (85) | HD $22, Neural $15 per 1M; 0.5M Neural characters free each month (unverified) | `en-GB-Ryan:DragonHDLatestNeural`, `en-GB-Ollie:DragonHDLatestNeural`, Thomas, Oliver, Ryan and 5 more | No | New account |
| Hume Octave 2 | 1060 (70) | $87.50 per 1M; free 10,000 characters (unverified) | By description | Yes | New account |
| Google Cloud Chirp 3 HD | 1062 (69) | $30 per 1M | Not checked | No | Google Cloud billing |

Sources: Gemini ([speech generation](https://aistudio.google.com/docs/speech-generation), verified: "Avoid putting age, gender, names, or permanent accent changes in `speech_metadata.style`"; use a regional voice or voice design); ElevenLabs ([API pricing](https://elevenlabs.io/pricing/api), verified; [voice design API](https://elevenlabs.io/docs/api-reference/text-to-voice/design), search text); Cartesia ([pricing](https://cartesia.ai/pricing), verified); Azure ([voice list](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts), verified); Hume (third-party price pages, unverified).

- **Gemini note:** the new request puts the text in `text` and the delivery in `speech_metadata.style`. This fixes the #675 problem where Gemini read the style sentence aloud. The request shape may differ from today's `generateContent` code in `speech.py`; check it before the build.

## Recommendation (ranked)
1. **Before 2027-01-06: a local British voice for J.A.R.V.I.S.** Listen to Phonon `Hugh`, `Edwin` and `Reuben`, and Ming-3.0-tts `UK_George`, beside Kokoro `bm_fable`. Phonon is the smallest and runs on the processor, with a permissive licence. It costs nothing, works offline, reads word for word and cannot drift.
2. **If the local voices are not good enough: Gemini 3.8 Flash TTS with a British voice from the Extended Voice Library.** It ranks far above `tts-1-hd`, costs about half as much, and lab-os already has the Gemini key and code path. Keep the local voice as the fallback.
3. **For the best quality, with a new account: ElevenLabs v4 Turbo** with a voice designed from a text. About $6 a month for light use.
4. **Later, for conversation mode only: a live model with text output into the same voice** (section 4). If the builder wants OpenAI's own voice instead, use GPT-Live with a British voice made from a text description, never an instruction-only accent.
5. **Do not use** `gpt-realtime-2.1-mini` or Gemini Live as the main voice: no British voice, accent drift, and no promise of word-for-word reading.

## Method
- **Repo (read only, `origin/main`):** `docs/dev/voice-models.md`, `docs/plan/ideas.md` ("Voice: an existing framework"), `src/lab_os/ai/voices.py`, `src/lab_os/ai/speech.py`, `config/models.yaml` (`voices`), `docs/dev/GOTCHAS.md` (grep "drift", "accent"), `docs/dev/driving-model.md` (RTX 5070); `origin/impromptu-research:research/round2/11-conversation.md`.
- **Searches:** OpenAI custom voices pricing; Realtime accent drift (OpenAI forum); `session.update` voice lock; ChatGPT voice mode GPT-Live; TTS Arena open weights December 2026; Azure en-GB voices pricing; Hume Octave pricing; Cartesia British voice; ElevenLabs voice design; LiveKit half-cascade.
- **Pages opened:** OpenAI deprecations, pricing, text-to-speech guide, custom voices guide, Live guide, Live prompting guide, Realtime client events, model pages (`gpt-live-1.1`, `gpt-realtime-2.1-mini`, `gpt-audio-1.5`), Introducing GPT-Live; Mixed News (GPT-Live-1.1); OpenAI forum thread 1377415; Google forum threads 187193 and 184558; Artificial Analysis leaderboards (all and open weights); Gemini speech generation; ElevenLabs API pricing; Cartesia pricing; Azure language support. Hugging Face model cards through `curl` (Ming-3.0-tts, Phonon 31M and phonon-voices, Drama 3, Breeze TTS 2, Qwen3-TTS VoiceDesign, Maya1, Voxtral 4B TTS) and the Ming voice list on GitHub.
- **Failed or not used:** Google Cloud Chirp 3 HD page (redirect; not followed). Azure pricing (prices hidden in search results). Hume's own price page (not reached). OpenAI forum threads 1113429 and 1024026 (search text only). I did not listen to any sample.
