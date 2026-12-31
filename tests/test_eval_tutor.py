import json
from contextlib import nullcontext
from datetime import date

import pytest

from rounds.tutor import PROMPT_VERSION
from scripts import eval_tutor

CASES = [
    {
        "id": case_id,
        "student_answer": f"Answer {case_id}",
        "tutor_question": f"Question {case_id}",
        "expected_viewer_pages": pages,
    }
    for case_id, pages in [("a-01", {"start": 1, "end": 2}), ("a-02", None)]
]
RESULTS = [(1, "Content", 1, 2, "Title", 0.5)]


@pytest.fixture
def calls(monkeypatch, tmp_path):
    """Isolate the script from the database, model and API; return the API calls."""
    calls = []

    def fake_generate_reply(student, history, results, client, system_prompt=None):
        calls.append(system_prompt)
        return f"Reply {len(calls)}", {}

    cases_path = tmp_path / "cases.json"
    cases_path.write_text(json.dumps({"cases": CASES}), encoding="utf-8")
    monkeypatch.setattr(eval_tutor, "CASES_PATH", cases_path)
    monkeypatch.setattr(eval_tutor, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(eval_tutor, "load_dotenv", lambda: None)
    monkeypatch.setattr(eval_tutor, "load_model", lambda: None)
    monkeypatch.setattr(eval_tutor.anthropic, "Anthropic", lambda: None)
    monkeypatch.setattr(eval_tutor, "get_connection", lambda: nullcontext())
    monkeypatch.setattr(eval_tutor, "chunks_for_pages", lambda *args: RESULTS)
    monkeypatch.setattr(eval_tutor, "hybrid_search", lambda *args: RESULTS)
    monkeypatch.setattr(eval_tutor, "generate_reply", fake_generate_reply)
    return calls


def run_path(version, suffix=""):
    return eval_tutor.RUNS_DIR / f"{date.today()}_prompt-{version}{suffix}.json"


def test_default_run_covers_all_cases_once(calls):
    eval_tutor.main([])

    run = json.loads(run_path(PROMPT_VERSION).read_text(encoding="utf-8"))
    replies = run.pop("replies")
    assert run == {
        "prompt_version": PROMPT_VERSION,
        "prompt_file": "rounds/prompts/tutor_system.md",
        "cases": ["a-01", "a-02"],
        "repeats": 1,
        "complete": True,
    }
    assert calls == [None, None]
    assert replies[0] == {
        "id": "a-01",
        "repeat": 1,
        "prompt_version": PROMPT_VERSION,
        "reply": "Reply 1",
        "pages": [[1, 2]],
        "student answer": "Answer a-01",
        "tutor question": "Question a-01",
        "context": "gold",
    }
    assert replies[1]["context"] == "search"


def test_rerun_uses_chosen_cases_repeats_and_prompt(calls, tmp_path):
    prompt = tmp_path / "old.md"
    prompt.write_text("OLD PROMPT", encoding="utf-8")

    eval_tutor.main(
        ["--cases", "a-02", "--repeats", "3"]
        + ["--prompt-file", str(prompt), "--prompt-version", "v0"]
    )

    run = json.loads(run_path("v0", "_rerun").read_text(encoding="utf-8"))
    assert calls == ["OLD PROMPT"] * 3
    assert run["prompt_file"] == str(prompt)
    assert run["cases"] == ["a-02"]
    assert run["repeats"] == 3
    assert run["complete"] is True
    assert [(r["id"], r["repeat"], r["prompt_version"]) for r in run["replies"]] == [
        ("a-02", 1, "v0"),
        ("a-02", 2, "v0"),
        ("a-02", 3, "v0"),
    ]


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--cases", "a-01,nope"], "unknown case id(s): 'nope'"),
        (["--cases", "a-01,a-01"], "more than once"),
        (["--repeats", "0"], "--repeats must be 1 or more"),
        (
            ["--prompt-file", "missing.md", "--prompt-version", "v0"],
            "prompt file not found: missing.md",
        ),
        (["--prompt-file", __file__], "--prompt-version is required"),
        (["--prompt-version", "../v0"], "--prompt-version may only contain"),
        (["--prompt-version", "v0"], "--prompt-file is required with --prompt-version"),
    ],
)
def test_bad_input_fails_before_any_api_call(calls, capsys, argv, message):
    with pytest.raises(SystemExit) as error:
        eval_tutor.main(argv)

    assert error.value.code not in (0, None)
    # argparse prints its message; sys.exit(message) carries it in the code.
    assert message in capsys.readouterr().err + str(error.value.code)
    assert calls == []
    assert not eval_tutor.RUNS_DIR.exists()


def test_existing_run_file_is_not_overwritten(calls):
    path = run_path(PROMPT_VERSION)
    path.parent.mkdir()
    path.write_text("original", encoding="utf-8")

    with pytest.raises(SystemExit, match="already exists"):
        eval_tutor.main([])

    assert path.read_text(encoding="utf-8") == "original"
    assert calls == []


def fail_on_call(monkeypatch, number):
    working = eval_tutor.generate_reply
    count = 0

    def generate_reply(*args, **kwargs):
        nonlocal count
        count += 1
        if count == number:
            raise RuntimeError("API down")
        return working(*args, **kwargs)

    monkeypatch.setattr(eval_tutor, "generate_reply", generate_reply)


def test_crash_partway_saves_finished_replies(calls, monkeypatch):
    fail_on_call(monkeypatch, 4)

    with pytest.raises(SystemExit, match="saved 3 of 4 replies.*API down"):
        eval_tutor.main(["--repeats", "2"])

    run = json.loads(run_path(PROMPT_VERSION, "_rerun").read_text(encoding="utf-8"))
    assert run["complete"] is False
    assert [(r["id"], r["repeat"]) for r in run["replies"]] == [
        ("a-01", 1),
        ("a-01", 2),
        ("a-02", 1),
    ]


def test_crash_on_first_call_leaves_the_name_free(calls, monkeypatch):
    fail_on_call(monkeypatch, 1)

    with pytest.raises(SystemExit, match="saved 0 of 2 replies"):
        eval_tutor.main([])

    assert not run_path(PROMPT_VERSION).exists()
