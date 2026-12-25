# DraftPilot Agent

A Jarvis like writing assistant built by Aryanmouli Cherupalli. Rough words in, clear writing out.

DraftPilot understands plain language commands, plans the tool call, uses its tools, and reports back only after checking the real stored state. It never sends, posts, or publishes anything itself. Approving a publish request only marks a draft ready; publishing stays your step.

## What it does

- Drafts with titles, word counts, append, and duplicate refusal
- Readability analysis with filler, weasel word, passive voice, long sentence, and repeated word checks, plus your own banned words
- Proofreading checks for double spaces, repeated words, spacing, capitalization, and ending punctuation
- Outlines and headline ideas that use your remembered audience
- Rewrites: shorten filler, make formal, make casual, each showing what changed
- Extractive summaries built from your own sentences
- Tone estimate with the signal counts shown, never a hidden verdict
- Keyword counts and exact keyword density
- APA and MLA citation formatting
- Daily word goal, session logging, and writing streak
- Preference memory for tone, audience, and banned words, viewable and clearable
- Approval inbox with risk labels and consequence lines for publishing marks, deleting drafts, and clearing memory; approve, edit, reject, or snooze, with 48 hour expiry
- Reminders, follow up tracking, and a daily writing briefing
- Voice input and output where the platform allows, with typed fallback said plainly

## How it works

One engine, two homes. The desktop agent is Python standard library only in `desktop/agent.py`, with a Tkinter window in `desktop/app.py` and a command line in `desktop/cli.py`. The mobile and web app is Expo and React Native, mirroring the same engine in `lib/engine.js`, so both sides behave the same and both are tested.

Gemini governs general questions when a key is present. On desktop the key comes from the `GEMINI_API_KEY` environment variable only. On mobile you paste your own free key and it stays on your device. On web the key lives in the server environment. With no working key, DraftPilot says plainly that it is in offline demo mode, and every local writing tool still works. A fake key falls back honestly to demo mode.

## Run it

Desktop, from source:

```bash
python desktop/cli.py "drafts"
python desktop/cli.py
python desktop/app.py
```

Windows exe: download `DraftPilot.exe` from the Releases page of this repo (tag `exe-v1.0.0`), built by GitHub Actions with PyInstaller, and double click it. No install needed. For live Gemini answers, set `GEMINI_API_KEY` in your environment before launching. The exe is unsigned, so Windows SmartScreen may ask you to confirm the first time.

Android: download `DraftPilot.apk` from the Releases page (tag `apk-v1.0.0`), built by GitHub Actions with Expo prebuild. It is signed with a debug key, so Android may ask you to allow installing from your browser or files the first time.

Mobile and web, from source:

```bash
npm install
npm run web
npm run android
```

## Example session

Real output from a local run; the full session is in `examples/trial-session.txt`.

```text
you> analyze draft 1
[offline demo mode] plan: run analyze locally on the text
Words: 25 in 2 sentences (average 12.5 words each, about 1 minute read).
Readability: 62/100, standard, clear for most readers.
Passive voice hints: 1 (was written).
Filler words: really x1, just x1, basically x1.
Weasel words to make specific: many.
Long sentences over 25 words: 0.
Most repeated content words: none stand out.
Your banned words present: synergy.

you> publish draft 1
Approval #1 created (high risk): Mark draft #1 'Launch Notes' ready to publish.
Consequence: The draft is marked ready only. DraftPilot never posts anything
itself; you publish it where you choose.
```

## Tests

```bash
python -m pytest tests/test_agent.py -q   # 23 passed
npm test                                   # 11 passed
npm run typecheck
npm run lint
npx expo export --platform web
```

## Tech

Python 3 standard library, Tkinter, PyInstaller, TypeScript, Expo, React Native, Gemini API with offline demo fallback, GitHub Actions for the exe and APK releases, Vercel ready web export.

## License

MIT License. Copyright (c) 2026 Aryanmouli Cherupalli.
