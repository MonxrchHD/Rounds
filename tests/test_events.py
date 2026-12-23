import psycopg
import pytest

from rounds.events import save_event
from rounds.sessions import create_session
from rounds.tutor import MODEL, PROMPT_VERSION

FIRST_QUESTION = "What is the earliest hallmark lesion of diabetic retinopathy?"
USAGE = {"input_tokens": 100, "output_tokens": 20}
RESULTS = [
    (11, "Content A", 15, 16, "Title", 0.0323),
    (12, "Content B", 22, 24, "Title", 0.0291),
]


def test_save_event_stores_turn_details(db_conn, sample_document):
    session_id = create_session(db_conn, sample_document, FIRST_QUESTION)

    event_id = save_event(db_conn, session_id, 3, 1500, USAGE, RESULTS)

    row = db_conn.execute(
        "SELECT session_id, message_index, latency_ms, prompt_version, model_version, "
        "input_tokens, output_tokens FROM events WHERE id = %s",
        (event_id,),
    ).fetchone()
    assert row == (session_id, 3, 1500, PROMPT_VERSION, MODEL, 100, 20)


def test_save_event_stores_chunks_in_rank_order(db_conn, sample_document):
    session_id = create_session(db_conn, sample_document, FIRST_QUESTION)

    event_id = save_event(db_conn, session_id, 3, 1500, USAGE, RESULTS)

    rows = db_conn.execute(
        "SELECT rank, chunk_id, start_page_number, end_page_number, score "
        "FROM event_chunks WHERE event_id = %s ORDER BY rank",
        (event_id,),
    ).fetchall()
    assert [row[:4] for row in rows] == [(1, 11, 15, 16), (2, 12, 22, 24)]
    assert [row[4] for row in rows] == pytest.approx([0.0323, 0.0291])


def test_save_event_rejects_duplicate_turn(db_conn, sample_document):
    session_id = create_session(db_conn, sample_document, FIRST_QUESTION)
    save_event(db_conn, session_id, 3, 1500, USAGE, RESULTS)

    with pytest.raises(psycopg.errors.UniqueViolation):
        save_event(db_conn, session_id, 3, 1500, USAGE, RESULTS)
