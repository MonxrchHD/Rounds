import numpy as np
import pytest
from pgvector.psycopg import register_vector

from rounds.db import get_connection


@pytest.fixture
def db_conn():
    with get_connection() as conn:
        yield conn
        conn.rollback()


@pytest.fixture
def test_title():
    return "pytest sample document"


@pytest.fixture
def sample_chunks(db_conn, sample_document):
    register_vector(db_conn)
    document_id = sample_document

    zero_embedding = np.zeros(384)
    rows = [
        (document_id, 0, "Before the range", 10, 11, zero_embedding),
        (document_id, 1, "Spans the start", 16, 17, zero_embedding),
        (document_id, 2, "Inside the range", 17, 18, zero_embedding),
        (document_id, 3, "Spans the end", 18, 19, zero_embedding),
        (document_id, 4, "After the range", 20, 21, zero_embedding),
    ]
    db_conn.cursor().executemany(
        "INSERT INTO chunks (document_id, chunk_index, content, start_page_number, end_page_number, embedding) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        rows,
    )
    return db_conn


@pytest.fixture
def sample_document(db_conn, test_title):
    document_id = db_conn.execute(
        "INSERT INTO documents (title, source_type, status) VALUES (%s, %s, %s) RETURNING id",
        (test_title, "paste", "ready"),
    ).fetchone()[0]
    return document_id
