import json
import os

import httpx

API_URL = "http://127.0.0.1:8000"
CASES_PATH = "evals/golden_cases.json"
SEED_PATH = "evals/seed_sessions.json"
DOCUMENT_ID = 1
FOLLOW_UP = "I'm not sure about the next part. Can you give me a hint?"


def main():
    with open(CASES_PATH, encoding="utf-8") as f:
        cases = json.load(f)["cases"]

    seeded = []
    with httpx.Client(base_url=API_URL, timeout=120) as client:
        for case in cases:
            response = client.post(
                "/sessions",
                json={
                    "document_id": DOCUMENT_ID,
                    "tutor_first_question": case["tutor_question"],
                },
            )
            response.raise_for_status()
            session_id = response.json()["session_id"]

            for message in (case["student_answer"], FOLLOW_UP):
                turn = client.post(
                    f"/sessions/{session_id}/turns", json={"user_message": message}
                )
                turn.raise_for_status()

            seeded.append({"case_id": case["id"], "session_id": session_id})
            print(f"{case['id']:<10} session {session_id}: 2 turns")

    existing = []
    if os.path.exists(SEED_PATH):
        with open(SEED_PATH, encoding="utf-8") as f:
            existing = json.load(f)["sessions"]

    with open(SEED_PATH, "w", encoding="utf-8") as f:
        json.dump({"sessions": existing + seeded}, f, indent=2)
    print(f"Saved {len(seeded)} sessions to {SEED_PATH}")


if __name__ == "__main__":
    main()
