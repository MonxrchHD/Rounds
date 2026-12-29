from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from rounds import api
from rounds.sessions import load_history
from rounds.tutor import OPENING_MESSAGE, PROMPT_VERSION

FIRST_QUESTION = "What is the earliest hallmark lesion of diabetic retinopathy?"
STUDENT_MESSAGE = "Microaneurysms, because the pericytes are lost."


@pytest.fixture
def api_client(monkeypatch, db_conn):
    monkeypatch.setattr(api, "get_connection", lambda: nullcontext(db_conn))
    monkeypatch.setitem(api.resources, "embedding_model", None)
    monkeypatch.setitem(api.resources, "client", None)

    def fake_tutor_turn(student_message, history, conn, _embed_model, _client):
        reply = f"Fake reply to: {student_message}"
        results = [
            (1, "Fake content 1", 1, 2, "Fake title 1", 0.9),
            (2, "Fake content 2", 3, 4, "Fake title 2", 0.8),
        ]
        usage = {"input_tokens": 100, "output_tokens": 20}
        return reply, results, usage

    monkeypatch.setattr(api, "tutor_turn", fake_tutor_turn)
    return TestClient(api.app)


def test_session_not_found(api_client):
    response = api_client.post(
        "/sessions/9999999/turns", json={"user_message": "Hello"}
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Session not found"}


def test_start_session_and_add_turn(api_client, sample_document, db_conn):
    # Start a new session
    response = api_client.post(
        "/sessions",
        json={
            "document_id": sample_document,
            "tutor_first_question": FIRST_QUESTION,
        },
    )
    assert response.status_code == 200
    session_id = response.json()["session_id"]

    response = api_client.post(
        f"/sessions/{session_id}/turns", json={"user_message": STUDENT_MESSAGE}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == f"Fake reply to: {STUDENT_MESSAGE}"
    assert body["pages"] == [
        {"start_page": 1, "end_page": 2},
        {"start_page": 3, "end_page": 4},
    ]

    assert load_history(db_conn, session_id) == [
        {"role": "user", "content": OPENING_MESSAGE},
        {"role": "assistant", "content": FIRST_QUESTION},
        {"role": "user", "content": STUDENT_MESSAGE},
        {"role": "assistant", "content": f"Fake reply to: {STUDENT_MESSAGE}"},
    ]
    events = db_conn.execute(
        "SELECT id, message_index, latency_ms, prompt_version, input_tokens, output_tokens "
        "FROM events WHERE session_id = %s",
        (session_id,),
    ).fetchall()
    assert len(events) == 1

    event_id, message_index, latency_ms, prompt_version, input_tokens, output_tokens = (
        events[0]
    )
    assert message_index == 3
    assert latency_ms >= 0
    assert prompt_version == PROMPT_VERSION
    assert (input_tokens, output_tokens) == (100, 20)

    ranks = db_conn.execute(
        "SELECT rank FROM event_chunks WHERE event_id = %s ORDER BY rank",
        (event_id,),
    ).fetchall()
    assert ranks == [(1,), (2,)]


def test_allowed_site_gets_cors_headers(api_client):
    response = api_client.post(
        "/sessions/9999999/turns",
        json={"user_message": "Hello"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    print(response.status_code)


def test_other_sites_gets_no_cors_headers(api_client):
    response = api_client.post(
        "/sessions/9999999/turns",
        json={"user_message": "Hello"},
        headers={"Origin": "http://example.com"},
    )
    assert "access-control-allow-origin" not in response.headers


def test_new_session_messages_start_with_opening_pair(api_client, sample_document):
    response = api_client.post(
        "/sessions",
        json={"document_id": sample_document, "tutor_first_question": FIRST_QUESTION},
    )
    assert response.status_code == 200
    session_id = response.json()["session_id"]
    assert isinstance(session_id, int)
    response = api_client.get(f"/sessions/{session_id}/messages")
    assert response.status_code == 200
    messages = response.json()["messages"]
    assert messages == [
        {"role": "user", "content": OPENING_MESSAGE},
        {"role": "assistant", "content": FIRST_QUESTION},
    ]


def test_get_messages_for_nonexistent_session(api_client):
    response = api_client.get("/sessions/9999999/messages")
    assert response.status_code == 404
    assert response.json()["detail"] == "Session not found"


def test_messages_include_turn_after_opening_pair(api_client, sample_document):
    response = api_client.post(
        "/sessions",
        json={"document_id": sample_document, "tutor_first_question": FIRST_QUESTION},
    )
    assert response.status_code == 200
    session_id = response.json()["session_id"]
    assert isinstance(session_id, int)

    response = api_client.post(
        f"/sessions/{session_id}/turns", json={"user_message": STUDENT_MESSAGE}
    )
    assert response.status_code == 200

    response = api_client.get(f"/sessions/{session_id}/messages")
    assert response.status_code == 200
    messages = response.json()["messages"]
    assert messages == [
        {"role": "user", "content": OPENING_MESSAGE},
        {"role": "assistant", "content": FIRST_QUESTION},
        {"role": "user", "content": STUDENT_MESSAGE},
        {"role": "assistant", "content": f"Fake reply to: {STUDENT_MESSAGE}"},
    ]
