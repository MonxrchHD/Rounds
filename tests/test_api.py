from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from rounds import api
from rounds.sessions import load_history
from rounds.tutor import OPENING_MESSAGE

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
        return reply, results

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
