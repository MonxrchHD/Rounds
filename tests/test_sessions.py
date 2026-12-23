from rounds.sessions import create_session, load_history, save_turn
from rounds.tutor import OPENING_MESSAGE

FIRST_QUESTION = "What is the hallmark lesion of diabetic retinopathy?"


def test_create_session(db_conn, sample_document):
    session_id = create_session(db_conn, sample_document, first_question=FIRST_QUESTION)
    assert isinstance(session_id, int)
    # Verify that the session was actually created in the database
    result = db_conn.execute(
        "SELECT document_id FROM sessions WHERE id = %s", (session_id,)
    ).fetchone()
    assert result is not None
    assert result[0] == sample_document


def test_load_history_and_save_turn(db_conn, sample_document):
    # Create a session
    session_id = create_session(db_conn, sample_document, first_question=FIRST_QUESTION)

    # Save a turn
    user_message = "Hello, tutor!"
    tutor_reply = "Hello, student!"
    save_turn(db_conn, session_id, user_message, tutor_reply)

    # Load history and verify
    history = load_history(db_conn, session_id)
    assert history == [
        {"role": "user", "content": OPENING_MESSAGE},
        {"role": "assistant", "content": FIRST_QUESTION},
        {"role": "user", "content": user_message},
        {"role": "assistant", "content": tutor_reply},
    ]


def test_save_multiple_turns(db_conn, sample_document):
    # Create a session
    session_id = create_session(db_conn, sample_document, first_question=FIRST_QUESTION)

    # Save multiple turns
    turns = [
        ("Hello, tutor!", "Hello, student!"),
        ("How are you?", "I'm fine, thank you!"),
        ("What's the weather like?", "It's sunny today!"),
    ]

    for user_message, tutor_reply in turns:
        save_turn(db_conn, session_id, user_message, tutor_reply)

    # Load history and verify
    history = load_history(db_conn, session_id)
    expected_history = [
        {"role": "user", "content": OPENING_MESSAGE},
        {"role": "assistant", "content": FIRST_QUESTION},
    ]
    for user_message, tutor_reply in turns:
        expected_history.append({"role": "user", "content": user_message})
        expected_history.append({"role": "assistant", "content": tutor_reply})
    assert history == expected_history


def test_load_history_empty(db_conn, sample_document):
    # Create a session
    session_id = create_session(db_conn, sample_document, first_question=FIRST_QUESTION)

    # Load history for a new session (should be empty)
    history = load_history(db_conn, session_id)
    assert history == [
        {"role": "user", "content": OPENING_MESSAGE},
        {"role": "assistant", "content": FIRST_QUESTION},
    ]


def test_save_turn_returns_reply_index(db_conn, sample_document):
    session_id = create_session(db_conn, sample_document, FIRST_QUESTION)

    assert save_turn(db_conn, session_id, "First answer", "First reply") == 3
    assert save_turn(db_conn, session_id, "Second answer", "Second reply") == 5
