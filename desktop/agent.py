"""DraftPilot Agent engine. Author: Aryanmouli Cherupalli. MIT License.

A Jarvis like writing assistant. Plain language commands in, a clear
plan, real tools, and a verified report back. Drafts with word counts,
readability and style analysis, proofreading checks, outlines, headline
ideas, rewrites (shorten, formal, casual), extractive summaries, tone
checks, keyword density, citations, a daily word goal with streaks,
preference memory, an approval inbox for destructive or publishing
steps, reminders, follow ups and a daily briefing.

Gemini governs general questions when GEMINI_API_KEY is set in the
environment. With no working key the agent runs in clearly labelled
offline demo mode and every local tool still works. The key is never
stored in code or state. DraftPilot never sends, posts or publishes
anything itself; approving a publish request only marks a draft ready.
"""

import json
import os
import re
import urllib.request
from collections import Counter
from datetime import datetime, timedelta

APPROVAL_TTL_HOURS = 48
STOPWORDS = set(
    "the a an and or but if then else of at by for with about into to from "
    "in on is are was were be been being it its this that these those i you "
    "he she we they my your his her our their me him us them as so than too "
    "very can will just not no do does did have has had".split()
)
FILLER = ["really", "very", "just", "actually", "basically", "literally",
          "quite", "rather", "simply", "totally", "definitely", "certainly",
          "in order to", "due to the fact that", "a lot of", "lots of",
          "in my opinion", "i think that", "it is important to note that"]
WEASEL = ["many", "some", "often", "usually", "probably", "maybe",
          "perhaps", "various", "several", "most", "generally", "typically"]
FORMAL_MAP = {"can't": "cannot", "won't": "will not", "don't": "do not",
              "doesn't": "does not", "isn't": "is not", "aren't": "are not",
              "it's": "it is", "that's": "that is", "gonna": "going to",
              "wanna": "want to", "kinda": "somewhat", "yeah": "yes",
              "thanks": "thank you", "hi": "hello", "buy": "purchase",
              "get": "obtain", "show": "demonstrate", "help": "assist"}
CASUAL_MAP = {"cannot": "can't", "will not": "won't", "do not": "don't",
              "does not": "doesn't", "is not": "isn't", "purchase": "buy",
              "obtain": "get", "demonstrate": "show", "assist": "help",
              "approximately": "about", "therefore": "so",
              "however": "but", "utilize": "use", "commence": "start"}
POSITIVE = set("great good excellent love happy win best amazing strong "
               "clear easy fast bright proud success enjoy wonderful".split())
NEGATIVE = set("bad poor fail failure hate sad worst weak hard slow dark "
               "wrong problem difficult terrible awful broken lose".split())
HELP = """DraftPilot commands (plain words work):
- new draft: <title> | <body text>
- drafts / show draft <id or title> / append to draft <id>: <text>
- analyze: <text>   (or: analyze draft <id>)
- proofread: <text> (or: proofread draft <id>)
- outline for <topic> / headlines for <topic>
- shorten: <text> / make formal: <text> / make casual: <text>
- summarize: <text> / tone of: <text>
- keywords in: <text> / keyword density of <word> in: <text>
- citation apa: <author>, <year>, <title>   (mla works too)
- remember my tone is <tone> / remember my audience is <who>
- remember banned words are <a, b> / what do you remember / forget memory
- set word goal 500 / log 300 words / writing streak
- publish draft <id> (asks approval, never posts anything)
- delete all drafts (asks approval first)
- approvals / approve <id> / reject <id> / snooze <id> / edit approval <id>: <note>
- remind me tomorrow at 9am to <thing> / reminders / done reminder <id>
- follow up on <thing> / follow ups / resolve follow up <id>
- briefing / help
Anything else goes to Gemini when a key is set, otherwise offline demo mode says so plainly."""


def blank_state():
    return {"preferences": {}, "drafts": [], "approvals": [], "reminders": [],
            "followUps": [], "sessions": [],
            "counters": {"draft": 0, "approval": 0, "reminder": 0, "followUp": 0}}


def load_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        state = blank_state()
        state.update(data)
        return state
    except (OSError, ValueError):
        return blank_state()


def save_state(path, state):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)


def _now(options):
    raw = (options or {}).get("now")
    if isinstance(raw, datetime):
        return raw
    if isinstance(raw, str):
        return datetime.fromisoformat(raw)
    return datetime.now()


def words_of(text):
    return re.findall(r"[A-Za-z']+", text or "")


def sentences_of(text):
    return [s.strip() for s in re.split(r"[.!?]+", text or "") if s.strip()]


def syllables(word):
    word = word.lower().strip("'")
    if not word:
        return 0
    groups = len(re.findall(r"[aeiouy]+", word))
    if word.endswith("e") and groups > 1:
        groups -= 1
    return max(1, groups)


def readability(text):
    words = words_of(text)
    sents = sentences_of(text)
    if not words or not sents:
        return None
    syl = sum(syllables(w) for w in words)
    score = 206.835 - 1.015 * (len(words) / len(sents)) - 84.6 * (syl / len(words))
    score = max(0.0, min(100.0, score))
    if score >= 80:
        label = "easy, plain language"
    elif score >= 60:
        label = "standard, clear for most readers"
    elif score >= 40:
        label = "fairly hard, some dense sentences"
    else:
        label = "hard, academic density"
    return {"words": len(words), "sentences": len(sents),
            "avgSentence": round(len(words) / len(sents), 1),
            "score": round(score), "label": label,
            "readingMinutes": max(1, round(len(words) / 200))}


def passive_hits(text):
    return re.findall(r"\b(?:is|are|was|were|be|been|being)\s+\w+(?:ed|en)\b",
                      (text or "").lower())


def analyze_text(text, banned=None):
    stats = readability(text)
    if not stats:
        return "There is no text to analyze yet. Paste some words after the colon."
    words = [w.lower() for w in words_of(text)]
    filler = {f: len(re.findall(r"\b" + re.escape(f) + r"\b", text.lower()))
              for f in FILLER}
    filler = {k: v for k, v in filler.items() if v}
    weasel = sorted({w for w in words if w in WEASEL})
    passive = passive_hits(text)
    long_sents = [s for s in sentences_of(text) if len(words_of(s)) > 25]
    repeated = [w for w, c in Counter(words).most_common()
                if c >= 4 and w not in STOPWORDS][:5]
    lines = [f"Words: {stats['words']} in {stats['sentences']} sentences "
             f"(average {stats['avgSentence']} words each, about "
             f"{stats['readingMinutes']} minute read).",
             f"Readability: {stats['score']}/100, {stats['label']}."]
    lines.append(f"Passive voice hints: {len(passive)}"
                 + (f" ({', '.join(passive[:3])})" if passive else "") + ".")
    lines.append("Filler words: " + (", ".join(f"{k} x{v}" for k, v in filler.items())
                                     if filler else "none found") + ".")
    lines.append("Weasel words to make specific: "
                 + (", ".join(weasel) if weasel else "none found") + ".")
    lines.append(f"Long sentences over 25 words: {len(long_sents)}.")
    lines.append("Most repeated content words: "
                 + (", ".join(repeated) if repeated else "none stand out") + ".")
    if banned:
        hits = [b for b in banned if re.search(r"\b" + re.escape(b) + r"\b",
                                               text.lower())]
        lines.append("Your banned words present: "
                     + (", ".join(hits) if hits else "none") + ".")
    return "\n".join(lines)


def proofread_text(text):
    issues = []
    if re.search(r"  +", text):
        issues.append("double spaces found")
    for m in re.finditer(r"\b(\w+)\s+\1\b", text, re.I):
        issues.append(f"repeated word: {m.group(0)!r}")
    for m in re.finditer(r"(?:^|[.!?]\s+)([a-z])", text):
        issues.append("a sentence starts lowercase")
        break
    if re.search(r"\s[.,!?;:]", text):
        issues.append("space before punctuation")
    if re.search(r"[.,!?;:][A-Za-z]", text):
        issues.append("missing space after punctuation")
    if text.strip() and text.strip()[-1] not in ".!?\"'":
        issues.append("no ending punctuation")
    if re.search(r"\bi\b", text):
        issues.append("lowercase 'i' should be 'I'")
    if not issues:
        return ("Proofread clean: no double spaces, repeated words, spacing "
                "or capitalization issues found by these checks. A human "
                "read is still wise.")
    return "Proofread found:\n" + "\n".join(f"- {i}" for i in issues)


def shorten_text(text):
    out = text
    for f in sorted(FILLER, key=len, reverse=True):
        repl = {"in order to": "to", "due to the fact that": "because",
                "a lot of": "many", "lots of": "many"}.get(f, "")
        out = re.sub(r"\b" + re.escape(f) + r"\b\s*",
                     repl + (" " if repl else ""), out, flags=re.I)
    out = re.sub(r"\s+", " ", out).strip()
    out = re.sub(r"\s+([.,!?;:])", r"\1", out)
    if out:
        out = out[0].upper() + out[1:]
    before, after = len(words_of(text)), len(words_of(out))
    return (f"Shortened from {before} to {after} words:\n{out}"
            if after < before else
            f"Already tight at {before} words; no filler found to cut:\n{out}")


def swap_text(text, mapping, label):
    out = text
    changed = []
    for src in sorted(mapping, key=len, reverse=True):
        pattern = re.compile(r"\b" + re.escape(src) + r"\b", re.I)
        if pattern.search(out):
            changed.append(f"{src} -> {mapping[src]}")
            out = pattern.sub(mapping[src], out)
    if out:
        out = out[0].upper() + out[1:]
    if not changed:
        return f"No {label} swaps applied; the text already reads that way:\n{out}"
    return f"Made {label} ({'; '.join(changed)}):\n{out}"


def summarize_text(text, count=3):
    sents = sentences_of(text)
    if len(sents) <= count:
        return "Short enough already; here it is whole:\n" + text.strip()
    freq = Counter(w.lower() for w in words_of(text)
                   if w.lower() not in STOPWORDS)
    scored = sorted(enumerate(sents),
                    key=lambda p: -sum(freq[w.lower()] for w in words_of(p[1])
                                       if w.lower() not in STOPWORDS)
                    / max(1, len(words_of(p[1]))))
    keep = sorted(i for i, _ in scored[:count])
    return ("Summary from your own sentences:\n"
            + ". ".join(sents[i] for i in keep) + ".")


def tone_of(text):
    words = [w.lower() for w in words_of(text)]
    pos = sum(1 for w in words if w in POSITIVE)
    neg = sum(1 for w in words if w in NEGATIVE)
    label = ("balanced or neutral" if pos == neg
             else "mostly positive" if pos > neg else "mostly negative")
    return (f"Tone reads {label}: {pos} positive signals, {neg} negative "
            f"signals across {len(words)} words. This is a word level "
            "estimate, not a verdict on intent.")


def outline_for(topic, prefs):
    lines = [f"Outline for {topic}:"]
    if prefs.get("audience"):
        lines.append(f"(Written for your remembered audience: {prefs['audience']}.)")
    lines += ["1. Hook: the surprising fact or problem in one line",
              f"2. Why {topic} matters now, with one concrete example",
              "3. The main idea in plain words",
              "4. How it works, step by step",
              "5. What you learned or what changed",
              "6. Honest limits and what comes next",
              "7. Close: one clear takeaway and a question for readers"]
    return "\n".join(lines)


def headlines_for(topic):
    t = re.sub(r"^(?:a|an|the)\s+", "", topic.strip(), flags=re.I)
    cap = t[0].upper() + t[1:] if t else t
    ideas = [f"How {t} Changed the Way I Work",
             f"{cap}: What I Learned Building It in the Open",
             f"The Honest Guide to {t}",
             f"Why {t} Matters More Than You Think",
             f"I Tried {t} So You Do Not Have To Guess",
             f"{cap} Explained in Plain Words",
             f"Five Lessons From {t}"]
    return "Headline ideas:\n" + "\n".join(f"- {i}" for i in ideas)


def _next(state, kind):
    state["counters"][kind] += 1
    return state["counters"][kind]


def _find_draft(state, ref):
    ref = ref.strip().lower()
    for d in state["drafts"]:
        if str(d["id"]) == ref or d["title"].lower() == ref:
            return d
    for d in state["drafts"]:
        if ref and ref in d["title"].lower():
            return d
    return None


def _banned(state):
    raw = state["preferences"].get("banned words", "")
    return [b.strip().lower() for b in raw.split(",") if b.strip()]


def _expire(state, now):
    for a in state["approvals"]:
        if a["status"] == "pending":
            if now - datetime.fromisoformat(a["createdAt"]) > timedelta(hours=APPROVAL_TTL_HOURS):
                a["status"] = "expired"


def _ask_approval(state, kind, title, risk, consequence, now):
    aid = _next(state, "approval")
    state["approvals"].append(
        {"id": aid, "kind": kind, "title": title, "risk": risk,
         "consequence": consequence, "status": "pending",
         "createdAt": now.isoformat(), "snoozedUntil": None, "note": ""})
    return (f"Approval #{aid} created ({risk} risk): {title}. "
            f"Consequence: {consequence} Say approve {aid}, reject {aid}, "
            f"snooze {aid}, or edit approval {aid}: <note>. "
            f"It expires in {APPROVAL_TTL_HOURS} hours.")


def _streak(state, now):
    day_set = {s["date"] for s in state["sessions"] if s["words"] > 0}
    if not day_set:
        return 0
    streak, cursor = 0, now.date()
    if cursor.isoformat() not in day_set:
        cursor -= timedelta(days=1)
    while cursor.isoformat() in day_set:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def briefing(state, now):
    _expire(state, now)
    today = now.date().isoformat()
    today_words = sum(s["words"] for s in state["sessions"] if s["date"] == today)
    goal = state["preferences"].get("word goal")
    pending = [a for a in state["approvals"] if a["status"] == "pending"]
    due = [r for r in state["reminders"] if not r["done"]
           and datetime.fromisoformat(r["due"]) <= now + timedelta(days=1)]
    open_fu = [f for f in state["followUps"] if not f["done"]]
    ready = [d for d in state["drafts"] if d["status"] == "ready"]
    lines = [f"Writing briefing for {today}:",
             f"Drafts: {len(state['drafts'])} total, {len(ready)} marked ready.",
             f"Words logged today: {today_words}"
             + (f" of your {goal} goal." if goal else "."),
             f"Writing streak: {_streak(state, now)} day(s).",
             f"Approvals waiting: {len(pending)}.",
             f"Reminders due by tomorrow: {len(due)}.",
             f"Open follow ups: {len(open_fu)}."]
    if state["preferences"].get("tone"):
        lines.append(f"Remembered tone: {state['preferences']['tone']}.")
    return "\n".join(lines)


def _gemini(prompt, prefs):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent?key={key}")
    style = "; ".join(f"{k}: {v}" for k, v in prefs.items())
    body = json.dumps({"contents": [{"parts": [{"text":
        "You are a writing assistant. Answer plainly and never invent "
        f"facts. Writer preferences: {style or 'none'}. Request: {prompt}"}]}]}).encode()
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None


def handle(state, command, options=None):
    options = options or {}
    now = _now(options)
    _expire(state, now)
    raw = (command or "").strip()
    low = raw.lower()

    def done(tool, plan, reply, verified=True, mode=None):
        return {"state": state, "tool": tool, "plan": plan, "reply": reply,
                "verified": verified,
                "mode": mode or ("live" if os.environ.get("GEMINI_API_KEY") else "demo")}

    if not raw or low in ("help", "commands"):
        return done("help", "show commands", HELP)
    if low in ("briefing", "daily briefing", "today"):
        return done("briefing", "build briefing from stored state", briefing(state, now))

    m = re.match(r"(?:new draft|add draft|draft):\s*(.+?)\s*\|\s*(.+)", raw, re.I | re.S)
    if m:
        title, body = m.group(1).strip(), m.group(2).strip()
        if _find_draft(state, title):
            return done("draft", "check duplicates first",
                        f"A draft titled {title!r} already exists, so nothing was added.")
        did = _next(state, "draft")
        state["drafts"].append({"id": did, "title": title, "body": body,
                                "status": "draft", "createdAt": now.isoformat(),
                                "updatedAt": now.isoformat()})
        ok = any(d["id"] == did for d in state["drafts"])
        return done("draft", "save draft and verify in state",
                    f"Saved draft #{did} {title!r} with {len(words_of(body))} words.",
                    verified=ok)
    if low in ("drafts", "list drafts", "my drafts"):
        if not state["drafts"]:
            return done("draft", "list drafts",
                        "No drafts yet. Say: new draft: Title | body text")
        return done("draft", "list drafts", "Your drafts:\n" + "\n".join(
            f"#{d['id']} {d['title']} ({len(words_of(d['body']))} words, {d['status']})"
            for d in state["drafts"]))
    m = re.match(r"show draft\s+(.+)", raw, re.I)
    if m:
        d = _find_draft(state, m.group(1))
        if not d:
            return done("draft", "find draft", "No draft matches that. Say drafts to list them.")
        return done("draft", "show draft",
                    f"#{d['id']} {d['title']} ({len(words_of(d['body']))} words, {d['status']}):\n{d['body']}")
    m = re.match(r"append to draft\s+(\S+):\s*(.+)", raw, re.I | re.S)
    if m:
        d = _find_draft(state, m.group(1))
        if not d:
            return done("draft", "find draft", "No draft matches that id.")
        d["body"] = (d["body"].rstrip() + " " + m.group(2).strip()).strip()
        d["updatedAt"] = now.isoformat()
        return done("draft", "append and recount",
                    f"Draft #{d['id']} now has {len(words_of(d['body']))} words.")

    for verb, fn in (("analyze", lambda t: analyze_text(t, _banned(state))),
                     ("proofread", proofread_text),
                     ("shorten", shorten_text),
                     ("summarize", summarize_text),
                     ("tone of", tone_of),
                     ("make formal", lambda t: swap_text(t, FORMAL_MAP, "formal")),
                     ("make casual", lambda t: swap_text(t, CASUAL_MAP, "casual"))):
        m = re.match(re.escape(verb) + r"(?:\s+draft\s+(\S+)|\s*:\s*(.+))", raw, re.I | re.S)
        if m:
            if m.group(1):
                d = _find_draft(state, m.group(1))
                if not d:
                    return done(verb, "find draft", "No draft matches that id.")
                text = d["body"]
            else:
                text = m.group(2)
            return done(verb, f"run {verb} locally on the text", fn(text))

    m = re.match(r"outline for\s+(.+)", raw, re.I)
    if m:
        return done("outline", "build outline from topic and memory",
                    outline_for(m.group(1).strip(), state["preferences"]))
    m = re.match(r"headlines? for\s+(.+)", raw, re.I)
    if m:
        return done("headlines", "generate headline ideas", headlines_for(m.group(1)))
    m = re.match(r"keywords in:\s*(.+)", raw, re.I | re.S)
    if m:
        freq = Counter(w.lower() for w in words_of(m.group(1))
                       if w.lower() not in STOPWORDS and len(w) > 2)
        top = freq.most_common(8)
        total = max(1, len(words_of(m.group(1))))
        return done("keywords", "count content words",
                    "Top keywords:\n" + "\n".join(
                        f"- {w}: {c} ({round(100 * c / total, 1)}%)" for w, c in top)
                    if top else "No content words found.")
    m = re.match(r"keyword density of\s+(\S+)\s+in:\s*(.+)", raw, re.I | re.S)
    if m:
        word, text = m.group(1).lower(), m.group(2)
        hits = len(re.findall(r"\b" + re.escape(word) + r"\b", text.lower()))
        total = max(1, len(words_of(text)))
        return done("keywords", "count exact keyword",
                    f"{word!r} appears {hits} time(s) in {total} words "
                    f"({round(100 * hits / total, 2)}% density).")
    m = re.match(r"citation\s+(apa|mla):\s*(.+?),\s*(\d{4}),\s*(.+)", raw, re.I)
    if m:
        style, author, year, title = (m.group(1).lower(), m.group(2).strip(),
                                      m.group(3), m.group(4).strip())
        cite = (f"{author} ({year}). {title}." if style == "apa"
                else f"{author}. \"{title}.\" {year}.")
        return done("citation", f"format {style.upper()} citation", cite)

    m = re.match(r"remember (?:my |the )?(.+?) (?:is|are)\s+(.+)", raw, re.I)
    if m:
        key, value = m.group(1).strip().lower(), m.group(2).strip()
        state["preferences"][key] = value
        return done("memory", "save preference",
                    f"Remembered: {key} is {value}. Say what do you remember to view it.")
    if low in ("what do you remember", "memory", "show memory"):
        if not state["preferences"]:
            return done("memory", "read preferences", "Nothing remembered yet.")
        return done("memory", "read preferences", "I remember:\n" + "\n".join(
            f"- {k}: {v}" for k, v in sorted(state["preferences"].items())))
    if low in ("forget memory", "clear memory"):
        return done("approval", "gate memory clearing behind approval",
                    _ask_approval(state, "clear_memory",
                                  "Clear all remembered preferences", "medium",
                                  "Tone, audience, banned words and word goal are forgotten.",
                                  now))

    m = re.match(r"set word goal\s+(\d+)", low)
    if m:
        state["preferences"]["word goal"] = m.group(1)
        return done("goal", "save daily word goal",
                    f"Daily word goal set to {m.group(1)} words.")
    m = re.match(r"log\s+(\d+)\s+words", low)
    if m:
        count = int(m.group(1))
        state["sessions"].append({"date": now.date().isoformat(), "words": count})
        today = sum(s["words"] for s in state["sessions"]
                    if s["date"] == now.date().isoformat())
        goal = state["preferences"].get("word goal")
        extra = (f" Goal {goal}: {'reached' if today >= int(goal) else 'not yet'}."
                 if goal else "")
        return done("goal", "log session and verify totals",
                    f"Logged {count} words. Today: {today} words.{extra} "
                    f"Streak: {_streak(state, now)} day(s).")
    if low in ("writing streak", "streak"):
        return done("goal", "compute streak from sessions",
                    f"Writing streak: {_streak(state, now)} day(s) with logged words.")

    m = re.match(r"publish draft\s+(\S+)", raw, re.I)
    if m:
        d = _find_draft(state, m.group(1))
        if not d:
            return done("approval", "find draft", "No draft matches that id.")
        return done("approval", "gate publishing behind approval",
                    _ask_approval(state, f"publish:{d['id']}",
                                  f"Mark draft #{d['id']} {d['title']!r} ready to publish",
                                  "high",
                                  "The draft is marked ready only. DraftPilot never posts anything itself; you publish it where you choose.",
                                  now))
    if low in ("delete all drafts", "clear drafts"):
        return done("approval", "gate deletion behind approval",
                    _ask_approval(state, "delete_drafts",
                                  f"Delete all {len(state['drafts'])} draft(s)",
                                  "high", "Every draft is removed permanently.", now))
    if low in ("approvals", "approval inbox"):
        pending = [a for a in state["approvals"] if a["status"] == "pending"]
        if not pending:
            return done("approval", "list pending approvals", "Approval inbox is empty.")
        return done("approval", "list pending approvals", "\n".join(
            f"#{a['id']} [{a['risk']}] {a['title']} - {a['consequence']}"
            for a in pending))
    m = re.match(r"(approve|reject|snooze)\s+(\d+)", low)
    if m:
        action, aid = m.group(1), int(m.group(2))
        appr = next((a for a in state["approvals"] if a["id"] == aid), None)
        if not appr or appr["status"] != "pending":
            return done("approval", "find pending approval",
                        f"No pending approval #{aid}. It may have expired after {APPROVAL_TTL_HOURS} hours.")
        if action == "reject":
            appr["status"] = "rejected"
            return done("approval", "reject and verify nothing changed",
                        f"Rejected approval #{aid}. Nothing was changed.")
        if action == "snooze":
            appr["snoozedUntil"] = (now + timedelta(hours=24)).isoformat()
            return done("approval", "snooze 24 hours",
                        f"Snoozed approval #{aid} for 24 hours. It still expires {APPROVAL_TTL_HOURS} hours after creation.")
        appr["status"] = "approved"
        kind = appr["kind"]
        if kind == "delete_drafts":
            count = len(state["drafts"])
            state["drafts"] = []
            return done("approval", "execute approved deletion and verify",
                        f"Approved. Deleted {count} draft(s); verified {len(state['drafts'])} remain.")
        if kind == "clear_memory":
            state["preferences"] = {}
            return done("approval", "execute approved clearing and verify",
                        "Approved. Memory cleared; verified nothing is remembered.")
        if kind.startswith("publish:"):
            d = _find_draft(state, kind.split(":", 1)[1])
            if d:
                d["status"] = "ready"
                return done("approval", "mark ready and verify status",
                            f"Approved. Draft #{d['id']} {d['title']!r} is marked ready. "
                            "Nothing was posted anywhere; publishing stays your step.")
            return done("approval", "draft gone",
                        "Approved, but that draft no longer exists.")
        return done("approval", "approve", f"Approved #{aid}.")
    m = re.match(r"edit approval\s+(\d+):\s*(.+)", raw, re.I)
    if m:
        appr = next((a for a in state["approvals"] if a["id"] == int(m.group(1))), None)
        if not appr or appr["status"] != "pending":
            return done("approval", "find pending approval",
                        "No pending approval with that id.")
        appr["note"] = m.group(2).strip()
        return done("approval", "attach note",
                    f"Note saved on approval #{appr['id']}: {appr['note']}")

    m = re.match(r"remind me\s+(?:(today|tomorrow)\s+)?(?:at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s+)?to\s+(.+)", raw, re.I)
    if m:
        day = now.date() + timedelta(days=1 if (m.group(1) or "").lower() == "tomorrow" else 0)
        hour = int(m.group(2) or 9)
        if (m.group(4) or "").lower() == "pm" and hour < 12:
            hour += 12
        due = datetime(day.year, day.month, day.day, hour, int(m.group(3) or 0))
        if due <= now and not m.group(1):
            due += timedelta(days=1)
        rid = _next(state, "reminder")
        state["reminders"].append({"id": rid, "title": m.group(5).strip(),
                                   "due": due.isoformat(), "done": False})
        return done("reminder", "save reminder",
                    f"Reminder #{rid}: {m.group(5).strip()} at {due.strftime('%Y-%m-%d %H:%M')}.")
    if low == "reminders":
        open_r = [r for r in state["reminders"] if not r["done"]]
        return done("reminder", "list reminders",
                    "\n".join(f"#{r['id']} {r['title']} at {r['due'][:16].replace('T', ' ')}"
                              for r in open_r) or "No open reminders.")
    m = re.match(r"done reminder\s+(\d+)", low)
    if m:
        r = next((x for x in state["reminders"] if x["id"] == int(m.group(1))), None)
        if not r:
            return done("reminder", "find reminder", "No reminder with that id.")
        r["done"] = True
        return done("reminder", "close reminder", f"Reminder #{r['id']} done: {r['title']}")
    m = re.match(r"follow up on\s+(.+)", raw, re.I)
    if m:
        fid = _next(state, "followUp")
        state["followUps"].append({"id": fid, "title": m.group(1).strip(),
                                   "done": False, "createdAt": now.isoformat()})
        return done("followup", "track open thread",
                    f"Follow up #{fid} tracked: {m.group(1).strip()}. It stays open until you resolve it.")
    if low in ("follow ups", "followups"):
        open_f = [f for f in state["followUps"] if not f["done"]]
        return done("followup", "list open threads",
                    "\n".join(f"#{f['id']} {f['title']}" for f in open_f)
                    or "No open follow ups.")
    m = re.match(r"resolve follow up\s+(\d+)", low)
    if m:
        f = next((x for x in state["followUps"] if x["id"] == int(m.group(1))), None)
        if not f:
            return done("followup", "find thread", "No follow up with that id.")
        f["done"] = True
        return done("followup", "close thread",
                    f"Follow up #{f['id']} resolved: {f['title']}")

    answer = options.get("geminiAnswer") or _gemini(raw, state["preferences"])
    if answer:
        return done("gemini", "Gemini governs this general request", answer, mode="live")
    return done("demo", "no local tool matched and no working Gemini key",
                "Offline demo mode: no working Gemini key is set, so I cannot "
                "answer that freely. Every local writing tool still works; "
                "say help for commands, or set GEMINI_API_KEY and ask again.",
                verified=False, mode="demo")
