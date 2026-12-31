# Spec: rerun chosen eval cases with a chosen prompt

## Goal
The eval script can run chosen cases a chosen number of times with a chosen
prompt file. This is needed now to tell whether `npdr-02` and `npdr-06`,
which passed with prompt v3 and failed with v4, failed because of random
variation in Claude's replies or because of the v4 prompt change. The
result decides whether the welcome branch can merge as it is, or needs its
prompt fixed first. Tightening the hint rule happens either way, as its own
change.

## Decisions

**Options and defaults.** `scripts/eval_tutor.py` takes four optional
command-line options: `--cases` (comma-separated case ids), `--repeats`
(a whole number, 1 or more), `--prompt-file` (a path) and `--prompt-version`
(a label like `v3`). Leaving an option out means the current behavior: all
cases, 1 repeat, the default `tutor_system.md` and `PROMPT_VERSION`. Reason:
the plain command must keep running the full eval exactly as it does today,
so normal eval runs stay comparable.

**Prompt delivery.** `generate_reply` gets an optional `system_prompt`
argument, defaulting to `None`. When it's `None`, it calls
`load_system_prompt()` as today; when text is passed, it uses that text.
The eval script reads the chosen prompt file and passes its text in.
Reason: the API never passes the argument, so its behavior is unchanged;
the call site shows clearly when a different prompt is used; it's easy to
test; and it's the building block for choosing a prompt per session in the
later A/B test.

**Version label.** `--prompt-version` is required whenever `--prompt-file`
is given; the script fails with a clear error if it's missing. Reason:
`PROMPT_VERSION` describes the default prompt only, so using it for another
file would mislabel every reply. Each run file also records the prompt
file's path, so a wrong label can be caught later.

**Output file.** Each run writes one new file in `evals/runs/`, named
`<date>_prompt-<version>.json` for a full default run, matching the existing
files. A run that uses `--cases` or `--repeats` adds `_rerun` to the name.
The script never overwrites an existing file; if the name is taken, it
fails with a clear error. Reason: a rerun on the same day would otherwise
replace the full run that the labels refer to. The file holds the run's
settings (`prompt_version`, `prompt_file`, `cases`, `repeats`, `complete`)
and a list of replies, each with its case `id`, `repeat` number and
`prompt_version` alongside the fields a reply has today. All new runs use
this format; existing run files are left as they are. Reason: a reply copied
out of its file must still say which prompt and repeat produced it.

**Bad input and crashes.** The script fails with a clear error, before
calling the API, for an unknown case id, a missing prompt file, or a repeat
count below 1. If a call fails partway through a run, the script saves the
replies it finished with `"complete": false`, then exits with an error
saying how many of the expected cases × repeats replies were saved. Reason:
finished replies cost API calls, but a partial file must never be mistaken
for a full one.

## Interface

**Command line**
- Default, unchanged: `python -m scripts.eval_tutor`
- Rerun: `python -m scripts.eval_tutor --cases npdr-02,npdr-06 --repeats 5
  --prompt-file evals/prompts/tutor_system_v3.md --prompt-version v3`

**generate_reply**
- Before: `generate_reply(student_message, history, results, client)`
- After: `generate_reply(student_message, history, results, client, system_prompt=None)`

**Run file**
- Before: a list of replies
- After:
  `{"prompt_version": str, "prompt_file": str, "cases": list[str],
    "repeats": int, "complete": bool,
    "replies": [{"id": str, "repeat": int, "prompt_version": str, ...}]}`
  where `...` is the fields each reply has today

## Boundaries

In:
- `scripts/eval_tutor.py`: the four options, the new run file format, the
  error handling
- `rounds/tutor.py`: the optional `system_prompt` argument on `generate_reply`
- New tests for both
- After the tool is built, run `npdr-02` and `npdr-06` five times each with
  `evals/prompts/tutor_system_v3.md` (version `v3`) and with the current
  prompt (version `v4`), and save both runs. The agent does not label the
  runs; I label them myself.

Out:
- `rounds/api.py`
- `rounds/prompts/tutor_system.md`: the v4 prompt stays exactly as it is,
  since it's the thing being measured
- `evals/golden_cases.json`, including the known rubric problems
- `evals/prompts/tutor_system_v3.md`, which already exists

## Must not change
- `python -m scripts.eval_tutor` with no options runs all cases once with
  the default prompt and `PROMPT_VERSION`, as today
- `generate_reply` called without `system_prompt` sends exactly the same
  system prompt as today
- Existing files in `evals/runs/` are never modified or overwritten
- Every existing test passes without edits

## Done when
- A test calls `generate_reply` with `system_prompt="TEST PROMPT"` and a fake
  client, and checks that the fake client received `"TEST PROMPT"` as its
  system prompt
- A test calls `generate_reply` without `system_prompt` and checks the fake
  client received the contents of `tutor_system.md`
- Running with an unknown case id, a missing prompt file, `--repeats 0`, or
  `--prompt-file` without `--prompt-version` exits with an error and makes no
  API calls
- Running into an existing file name exits with an error and leaves the
  existing file unchanged
- Two rerun files exist in `evals/runs/`, one for v3 and one for v4, each with
  `"complete": true` and 10 replies: 5 for `npdr-02` and 5 for `npdr-06`, each
  labeled with its `repeat` and `prompt_version`
- `ruff check .` and the full test suite pass in CI
- I've labeled both rerun files and counted how many replies per case and
  version lead too much

## Revisit later
- A `--run-name` option, if the `_rerun` suffix proves too limiting
- Running several prompt versions in one command