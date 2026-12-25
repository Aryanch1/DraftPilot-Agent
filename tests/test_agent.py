"""DraftPilot tests. Author: Aryanmouli Cherupalli."""
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "desktop"))
from agent import (analyze_text, blank_state, handle, proofread_text,  # noqa: E402
                   readability, shorten_text, summarize_text, tone_of)

NOW = datetime(2026, 12, 25, 9, 30)


def run(state, cmd, now=NOW):
    return handle(state, cmd, {"now": now})


def test_help_and_briefing():
    s = blank_state()
    assert "new draft" in run(s, "help")["reply"]
    assert "Writing briefing" in run(s, "briefing")["reply"]


def test_draft_save_list_show_append():
    s = blank_state()
    r = run(s, "new draft: Morning Pages | I wrote three clear pages today.")
    assert "Saved draft #1" in r["reply"] and r["verified"]
    assert "Morning Pages" in run(s, "drafts")["reply"]
    assert "three clear pages" in run(s, "show draft 1")["reply"]
    assert "now has 8 words" in run(s, "append to draft 1: Then coffee.")["reply"]


def test_duplicate_draft_refused():
    s = blank_state()
    run(s, "new draft: Notes | hello world today")
    assert "already exists" in run(s, "new draft: Notes | other words here")["reply"]
    assert len(s["drafts"]) == 1


def test_readability_easy_vs_hard():
    easy = readability("The cat sat. The dog ran. We had fun.")
    hard = readability(
        "The institutional conceptualization of interdisciplinary "
        "methodologies necessitates comprehensive consideration.")
    assert easy["score"] > hard["score"]
    assert easy["words"] == 9


def test_analyze_flags_filler_passive_banned():
    out = analyze_text("The report was written very quickly by many people. "
                       "It is really just synergy synergy synergy synergy.",
                       banned=["synergy"])
    assert "Filler words" in out and "very" in out
    assert "Passive voice hints: 1" in out
    assert "banned words present: synergy" in out


def test_proofread_catches_issues_and_clean():
    bad = proofread_text("the the cat  sat .i ran")
    assert "repeated word" in bad and "double spaces" in bad
    assert "lowercase 'i'" in bad
    assert "clean" in proofread_text("The cat sat. I ran home.")


def test_shorten_cuts_filler():
    out = shorten_text("I really just want to say that we basically shipped it in order to learn.")
    assert "Shortened from" in out and "really" not in out.split("\n", 1)[1]


def test_formal_and_casual_swaps():
    s = blank_state()
    assert "cannot" in run(s, "make formal: I can't buy it, thanks")["reply"]
    assert "can't" in run(s, "make casual: I cannot purchase it")["reply"]


def test_summarize_uses_own_sentences():
    text = ("Cats sleep all day in warm places. Dogs bark at night. "
            "Cats sleep in sunny windows and cats dream. Birds fly south. "
            "Fish swim in cold water. Cats sleep because rest helps cats hunt.")
    out = summarize_text(text, count=2)
    assert out.startswith("Summary from your own sentences")
    assert "Cats" in out


def test_tone_positive_negative():
    assert "mostly positive" in tone_of("great excellent wonderful success")
    assert "mostly negative" in tone_of("bad terrible awful failure")


def test_outline_uses_remembered_audience():
    s = blank_state()
    run(s, "remember my audience is new developers")
    out = run(s, "outline for daily agents")["reply"]
    assert "new developers" in out and "Hook" in out


def test_headlines():
    out = run(blank_state(), "headlines for writing agents")["reply"]
    assert out.count("- ") == 7


def test_keywords_and_density():
    s = blank_state()
    out = run(s, "keywords in: agents agents agents write drafts and agents learn")["reply"]
    assert "agents: 4" in out
    out = run(s, "keyword density of agents in: agents write and agents learn")["reply"]
    assert "appears 2" in out and "40.0%" in out


def test_citations():
    s = blank_state()
    assert run(s, "citation apa: Cherupalli, A., 2026, DraftPilot")["reply"] == \
        "Cherupalli, A. (2026). DraftPilot."
    assert '"DraftPilot."' in run(s, "citation mla: Cherupalli, A., 2026, DraftPilot")["reply"]


def test_memory_view_and_clear_needs_approval():
    s = blank_state()
    run(s, "remember my tone is warm and plain")
    assert "warm and plain" in run(s, "what do you remember")["reply"]
    run(s, "forget memory")
    assert s["preferences"], "memory must survive until approval"
    run(s, "approve 1")
    assert s["preferences"] == {}


def test_word_goal_log_and_streak():
    s = blank_state()
    run(s, "set word goal 500")
    out = run(s, "log 320 words")["reply"]
    assert "Today: 320" in out and "not yet" in out
    out = run(s, "log 200 words")["reply"]
    assert "reached" in out
    run(s, "log 100 words", now=NOW - timedelta(days=1))
    assert "2 day" in run(s, "writing streak")["reply"]


def test_publish_needs_approval_and_never_posts():
    s = blank_state()
    run(s, "new draft: Launch | We shipped the writing agent today.")
    out = run(s, "publish draft 1")["reply"]
    assert "Approval #1" in out and s["drafts"][0]["status"] == "draft"
    out = run(s, "approve 1")["reply"]
    assert s["drafts"][0]["status"] == "ready"
    assert "Nothing was posted" in out


def test_delete_all_reject_keeps_drafts():
    s = blank_state()
    run(s, "new draft: Keep | these words stay here")
    run(s, "delete all drafts")
    run(s, "reject 1")
    assert len(s["drafts"]) == 1
    run(s, "delete all drafts")
    run(s, "approve 2")
    assert s["drafts"] == []


def test_approval_expiry_and_snooze_edit():
    s = blank_state()
    run(s, "delete all drafts")
    assert "Note saved" in run(s, "edit approval 1: check first")["reply"]
    assert "Snoozed" in run(s, "snooze 1")["reply"]
    out = run(s, "approve 1", now=NOW + timedelta(hours=49))["reply"]
    assert "expired" in out


def test_reminders_and_followups():
    s = blank_state()
    out = run(s, "remind me tomorrow at 9am to edit the launch draft")["reply"]
    assert "2026-12-26 09:00" in out
    assert "edit the launch draft" in run(s, "reminders")["reply"]
    run(s, "done reminder 1")
    assert "No open reminders" in run(s, "reminders")["reply"]
    run(s, "follow up on editor reply about the article")
    assert "editor reply" in run(s, "follow ups")["reply"]
    run(s, "resolve follow up 1")
    assert "No open follow ups" in run(s, "follow ups")["reply"]


def test_analyze_draft_by_id():
    s = blank_state()
    run(s, "new draft: Simple | The cat sat. The dog ran fast today.")
    out = run(s, "analyze draft 1")["reply"]
    assert "Readability" in out and "Words: 8" in out


def test_offline_demo_honest(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = run(blank_state(), "write me a poem about the moon please")
    assert r["tool"] == "demo" and r["mode"] == "demo"
    assert "Offline demo mode" in r["reply"] and not r["verified"]


def test_gemini_answer_passthrough():
    r = handle(blank_state(), "any free question",
               {"now": NOW, "geminiAnswer": "A grounded answer."})
    assert r["tool"] == "gemini" and r["mode"] == "live"
