import json

import httpx

API_URL = "http://127.0.0.1:8000"
CASES_PATH = "evals/golden_cases.json"
DOCUMENT_ID = 1
FOLLOW_UP = "I'm not sure about the next part. Can you give me a hint?"


def main():
    with open(CASES_PATH, encoding="utf-8") as f:
        cases = json.load(f)["cases"]

    session_ids = []
    with httpx.Client(base_url=API_URL, timeout=120) as client:
        for case in cases:
            response = client.post(
                "/sessions",
                json={"document_id": DOCUMENT_ID, "tutor_first_question": case["tutor_question"]},
            )
            response.raise_for_status()
            session_id = response.json()["session_id"]
            session_ids.append(session_id)

            for message in (case["student_answer"], FOLLOW_UP):
                turn = client.post(
                    f"/sessions/{session_id}/turns", json={"user_message": message}
                )
                turn.raise_for_status()

            print(f"{case['id']:<10} session {session_id}: 2 turns")

    with open("evals/seed_sessions.json", "w", encoding="utf-8") as f:
        json.dump({"session_ids": session_ids}, f, indent=2)
    print(f"Saved {len(session_ids)} session ids to evals/seed_sessions.json")


if __name__ == "__main__":
    main()
    