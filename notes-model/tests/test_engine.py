import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import clean_notes, extractive_pointers, sentences, split_pointers, tidy_point  # noqa: E402

MINUTES = """Weekly sync with the data team, 12 Nov.
- Priya showed the new dashboard. It loads slowly on large datasets.
- We discussed that the logo could be bigger.
- It was decided to cache the daily aggregates instead of recomputing them every time.
- Rahul will write the caching job by Friday.
- The client demo moved to the 14th, I need to prepare slides before that.
- Risk: logs from March are missing, this may delay the evaluation.
- Unit tests for the ETL still have no owner.
- Coffee machine is broken again but nobody minded much really.
Next meeting Tuesday 11am."""


def test_clean_notes_flattens_bullets_and_quotes():
    out = clean_notes("- First point\n\u2022 Second \u201cquoted\u201d point\n\n3) Third")
    assert out == 'First point. Second "quoted" point. Third.'


def test_sentences_do_not_split_on_abbreviations():
    s = sentences("Dr. Rao reviewed the plan. He agreed with e.g. the budget.")
    assert s == ["Dr. Rao reviewed the plan.", "He agreed with e.g. the budget."]


def test_split_pointers_handles_every_style_a_model_might_use():
    expect = ["Fix the login bug", "Ship v2 on Friday"]
    assert split_pointers("Fix the login bug<extra_id_0>Ship v2 on Friday</s>") == expect
    assert split_pointers("Fix the login bug <extra_id_0> Ship v2 on Friday </s><pad><pad>") == expect
    assert split_pointers("- Fix the login bug - Ship v2 on Friday") == expect
    assert split_pointers("1. Fix the login bug 2. Ship v2 on Friday") == expect
    assert split_pointers("\u2022 Fix the login bug\n\u2022 Ship v2 on Friday") == expect
    assert split_pointers("Fix the login bug. Ship v2 on Friday.") == expect


def test_split_pointers_drops_duplicates_junk_and_empty():
    assert split_pointers("<pad> <pad>") == []
    assert split_pointers("") == []
    assert split_pointers("Same thing<extra_id_0>same thing<extra_id_0>ok<extra_id_0>Another real point") == ["Same thing", "Another real point"]


def test_tidy_point_removes_filler_and_shortens():
    assert tidy_point("We discussed that the deployment is blocked.") == "The deployment is blocked"
    long = "The team will migrate the old reporting service to the new platform, including all the legacy dashboards and the scheduled exports that finance still uses every month"
    out = tidy_point(long)
    assert len(out.split()) <= 22 and out.startswith("The team will migrate")


def test_extractive_keeps_decisions_actions_risks_and_drops_chatter():
    pts = extractive_pointers(MINUTES)
    joined = " | ".join(pts).lower()
    assert 3 <= len(pts) <= 10
    for must in ("cache the daily aggregates", "rahul will write", "march are missing"):
        assert must in joined, f"missing: {must}"
    assert "logo" not in joined and "coffee" not in joined
    assert not any(p.lower().startswith("we discussed") for p in pts)


def test_extractive_short_notes_keep_everything_in_order():
    pts = extractive_pointers("Deploy finished on Monday. Sana will update the docs by Friday.")
    assert [p.split()[0] for p in pts] == ["Deploy", "Sana"]


def test_extractive_empty():
    assert extractive_pointers("") == []
    assert extractive_pointers("ok.") == []
