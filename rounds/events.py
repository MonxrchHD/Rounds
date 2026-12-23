from rounds.tutor import MODEL, PROMPT_VERSION


def save_event(conn, session_id, message_index, latency_ms, usage, results):
    event_id = conn.execute(
        "INSERT INTO events (session_id, message_index, latency_ms, prompt_version, model_version, input_tokens, output_tokens) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (
            session_id,
            message_index,
            latency_ms,
            PROMPT_VERSION,
            MODEL,
            usage["input_tokens"],
            usage["output_tokens"],
        ),
    ).fetchone()[0]
    for rank, (
        chunk_id,
        _content,
        start_page,
        end_page,
        _title,
        rrf_score,
    ) in enumerate(results, start=1):
        conn.execute(
            "INSERT INTO event_chunks (event_id, rank, start_page_number, end_page_number, score, chunk_id) VALUES (%s, %s, %s, %s, %s, %s)",
            (
                event_id,
                rank,
                start_page,
                end_page,
                rrf_score,
                chunk_id,
            ),
        )
    return event_id
