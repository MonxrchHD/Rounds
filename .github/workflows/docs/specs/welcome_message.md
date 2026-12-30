# Spec: student-started sessions with a welcome message

## Goal
A student can start their own session when they open Rounds. They see a
welcome message asking what they'd like to study, with a few suggested
topics. After they name a topic, the tutor asks its first question on that
topic and the session continues as normal. Today only a script can start a
session, because someone has to supply the tutor's first question.

## Decisions

**First question.** `StartSessionRequest` drops `tutor_first_question`;
`POST /sessions` takes only `document_id` and always starts the session with
`WELCOME_MESSAGE`. Reason: a client must not be able to choose the tutor's
first words. `create_session` keeps its `first_question` parameter, and
`scripts/seed_sessions.py` calls it directly with a database connection
instead of going through the API, so seeding golden cases still works.

**Welcome message.** `WELCOME_MESSAGE` lives in `tutor.py`, next to
`OPENING_MESSAGE`, so all of the tutor's fixed text is in one place. It asks
what the student wants to study and invites them to pick a suggested topic
or type their own. It does not list the topics itself.

**Suggestions format.** The suggestions are returned as a separate list,
not inside the welcome text, so the page can render each one as a button.

**Suggestions source.** `SUGGESTED_TOPICS` in `tutor.py`: a hand-written
list of 3 to 5 topics covered in chapters 1 and 3 of the atlas.

**Prompt.** Update `tutor_system.md` for sessions that start with the
welcome, and bump `PROMPT_VERSION` to `v4`. When the student's first message
names a topic the document covers, the tutor asks one opening question about
it, based on the retrieved pages, and cites the page. When the document
doesn't cover the topic, the tutor says so plainly and asks the student to
choose another. It does not repeat the suggested topics, since the page keeps
showing them as buttons. Two new golden cases check this, one for each.

**Hidden opening message.** `GET /sessions/{session_id}/messages` leaves out
`OPENING_MESSAGE`, to keep the backend's internal opening message out of what
clients receive. `load_history` still returns it, since `tutor_turn` needs
the full history for Claude.

## Interface

**POST /sessions**
- Before: request `{"document_id": int, "tutor_first_question": str}` → response `{"session_id": int}`
- After: request `{"document_id": int}` → response
  `{"session_id": int, "welcome_message": str, "suggestions": list[str]}`
  - `welcome_message` is `WELCOME_MESSAGE`
  - `suggestions` is `SUGGESTED_TOPICS`

**GET /sessions/{session_id}/messages**
- Response shape unchanged: `{"messages": [{"role": "user" | "assistant", "content": str}]}`
- It now leaves out `OPENING_MESSAGE`. For a new session it returns
  `[{"role": "assistant", "content": WELCOME_MESSAGE}]`.
- 404 with detail "Session not found" is unchanged.

## Boundaries

In:
- `rounds/tutor.py`, `rounds/api.py`, `rounds/prompts/tutor_system.md`
- `scripts/seed_sessions.py`
- `evals/golden_cases.json`: two new cases
- `tests/test_api.py`: update the tests that post `tutor_first_question`
  or expect `OPENING_MESSAGE` in the messages list
- Run the eval on the 14 cases with `v4` and save the run. The agent does
  not write the label file; I label the run myself.

Out:
- The frontend
- The database schema: no new tables or columns
- Retrieval code
- Generated suggestions

## Must not change
- `POST /sessions/{session_id}/turns`: request and response unchanged
- `load_history` still returns the full history, including `OPENING_MESSAGE`,
  since `tutor_turn` needs it as context for Claude
- All 12 existing golden cases still pass with `v4`. A failure means the
  work isn't done, not that the failure is acceptable
- Every turn is still logged to `events` and `event_chunks` the same way
- Every test file except `tests/test_api.py` passes without edits; in
  `test_api.py`, only the tests named in Boundaries change

## Done when
- `test_start_session_returns_welcome_and_suggestions`: `POST /sessions`
  with only `document_id` returns `welcome_message == WELCOME_MESSAGE`
  and `suggestions == SUGGESTED_TOPICS`
- `test_client_cannot_set_first_question`: `POST /sessions` that also sends
  `"tutor_first_question": "anything"`, then `GET .../messages`, returns
  only the welcome
- `test_new_session_messages_show_only_welcome` (updated from
  `test_new_session_messages_start_with_opening_pair`): a new session's
  messages are `[{"role": "assistant", "content": WELCOME_MESSAGE}]`
- `test_messages_after_turn_hide_opening_message` (updated from
  `test_messages_include_turn_after_opening_pair`): after one turn, three
  messages, starting with the welcome, with no `OPENING_MESSAGE`
- `test_start_session_and_add_turn` passes after updating only its session
  setup and expected history
- `SUGGESTED_TOPICS` has 3 to 5 entries, and `PROMPT_VERSION == "v4"`
- `golden_cases.json` has 14 cases, and the v4 eval run is saved with all
  14 replies
- `python scripts/seed_sessions.py` runs with the local API up, with no
  errors, and each seeded session's history starts with its golden case's
  `tutor_question`
- `ruff check .` and the full test suite pass in CI
- I've labeled the v4 run, and all 14 cases pass by my labels

## Revisit later
- Suggestions generated from the document, or from topics a student has
  struggled with, once Rounds has user accounts.