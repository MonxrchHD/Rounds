from rounds.tutor import OPENING_MESSAGE


def create_session(conn, document_id, first_question):
    session_id = conn.execute(
        "INSERT INTO sessions (document_id) VALUES (%s) RETURNING id",
        (document_id,),
    ).fetchone()[0]
    save_turn(conn, session_id, OPENING_MESSAGE, first_question)
    return session_id


def load_history(conn, session_id):
    rows = conn.execute(
        "SELECT role, content FROM messages WHERE session_id = %s ORDER BY message_index",
        (session_id,),
    )
    records = rows.fetchall()
    return [{"role": role, "content": content} for role, content in records]


def save_turn(conn, session_id, user_message, tutor_reply):
    message_index = conn.execute(
        "SELECT COALESCE(MAX(message_index), -1) + 1 FROM messages WHERE session_id = %s",
        (session_id,),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO messages (session_id, message_index, role, content) VALUES (%s, %s, %s, %s)",
        (session_id, message_index, "user", user_message),
    )
    conn.execute(
        "INSERT INTO messages (session_id, message_index, role, content) VALUES (%s, %s, %s, %s)",
        (session_id, message_index + 1, "assistant", tutor_reply),
    )
    conn.execute(
        "UPDATE sessions SET updated_at = now() WHERE id = %s",
        (session_id,),
    )
    return message_index + 1  # Return the index of the assistant's message
