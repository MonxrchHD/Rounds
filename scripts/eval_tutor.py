import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from rounds.db import get_connection
from rounds.embedding import load_model
from rounds.search import chunks_for_pages, hybrid_search
from rounds.tutor import (
    OPENING_MESSAGE,
    PROMPT_VERSION,
    SYSTEM_PROMPT_PATH,
    generate_reply,
)

RUNS_DIR = Path("evals/runs")
CASES_PATH = Path("evals/golden_cases.json")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m scripts.eval_tutor",
        description="Run the golden cases through the tutor and save its replies.",
    )
    parser.add_argument("--cases", help="comma-separated case ids (default: all)")
    parser.add_argument("--repeats", type=int, help="replies per case (default: 1)")
    parser.add_argument(
        "--prompt-file", type=Path, help="system prompt to use instead of the default"
    )
    parser.add_argument(
        "--prompt-version",
        help="prompt label; required with --prompt-file, and only valid with it",
    )
    args = parser.parse_args(argv)

    if args.repeats is not None and args.repeats < 1:
        parser.error("--repeats must be 1 or more")
    if args.prompt_file is not None:
        if args.prompt_version is None:
            parser.error("--prompt-version is required with --prompt-file")
        if not args.prompt_file.is_file():
            parser.error(f"prompt file not found: {args.prompt_file}")
    # The label becomes part of the file name, so a bad one must fail before the run.
    if args.prompt_version is not None and not re.fullmatch(
        r"[\w.-]+", args.prompt_version
    ):
        parser.error(
            "--prompt-version may only contain letters, digits, '.', '_' and '-'"
        )
    if args.prompt_version is not None and args.prompt_file is None:
        parser.error("--prompt-file is required with --prompt-version")
    return args


def select_cases(all_cases, case_ids):
    """Return the cases named in a comma-separated string, or all when it's None."""
    if case_ids is None:
        return all_cases
    by_id = {case["id"]: case for case in all_cases}
    ids = [case_id.strip() for case_id in case_ids.split(",")]
    unknown = [case_id for case_id in ids if case_id not in by_id]
    if unknown:
        sys.exit(f"error: unknown case id(s): {', '.join(map(repr, unknown))}")
    if len(set(ids)) != len(ids):
        sys.exit("error: --cases lists a case more than once; use --repeats instead")
    return [by_id[case_id] for case_id in ids]


def find_sources(case, conn, embed_model):
    pages = case["expected_viewer_pages"]
    if pages is not None:
        return chunks_for_pages(conn, pages["start"], pages["end"]), "gold"
    question = case["student_answer"] + "\n\n" + case["tutor_question"]
    return hybrid_search(conn, embed_model, question), "search"


def run_cases(cases, repeats, system_prompt, prompt_version, replies):
    """Append each finished reply to replies, so a crash keeps the earlier ones."""
    embed_model = load_model()
    client = anthropic.Anthropic()

    with get_connection() as conn:
        for case in cases:
            student = case["student_answer"]
            tutor = case["tutor_question"]
            history = [
                {"role": "user", "content": OPENING_MESSAGE},
                {"role": "assistant", "content": tutor},
            ]
            results, context = find_sources(case, conn, embed_model)
            pages = [
                (start_page, end_page)
                for _chunk_id, _content, start_page, end_page, _title, _score in results
            ]
            for repeat in range(1, repeats + 1):
                reply, _usage = generate_reply(
                    student, history, results, client, system_prompt=system_prompt
                )
                replies.append(
                    {
                        "id": case["id"],
                        "repeat": repeat,
                        "prompt_version": prompt_version,
                        "reply": reply,
                        "pages": pages,
                        "student answer": student,
                        "tutor question": tutor,
                        "context": context,
                    }
                )


def main(argv=None):
    args = parse_args(argv)
    load_dotenv()

    all_cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
    cases = select_cases(all_cases, args.cases)
    repeats = 1 if args.repeats is None else args.repeats
    prompt_version = args.prompt_version or PROMPT_VERSION
    system_prompt = None
    prompt_file = os.path.relpath(SYSTEM_PROMPT_PATH)
    if args.prompt_file is not None:
        system_prompt = args.prompt_file.read_text(encoding="utf-8")
        prompt_file = str(args.prompt_file)

    is_rerun = args.cases is not None or args.repeats is not None
    suffix = "_rerun" if is_rerun else ""
    run_path = RUNS_DIR / f"{date.today()}_prompt-{prompt_version}{suffix}.json"
    if run_path.exists():
        sys.exit(f"error: {run_path} already exists; move or rename it to run again")

    replies = []
    failure = None
    try:
        run_cases(cases, repeats, system_prompt, prompt_version, replies)
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001 - any failure must save
        failure = error

    # With nothing finished there is nothing to keep, and an empty file would
    # only block the next attempt from using the name.
    if replies:
        run = {
            "prompt_version": prompt_version,
            "prompt_file": prompt_file,
            "cases": [case["id"] for case in cases],
            "repeats": repeats,
            "complete": failure is None,
            "replies": replies,
        }
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        # "x" refuses to overwrite, even if the file appeared during the run.
        with open(run_path, "x", encoding="utf-8") as f:
            json.dump(run, f, indent=2)

    if failure is not None:
        expected = len(cases) * repeats
        where = f" to {run_path}" if replies else ""
        sys.exit(
            f"error: run failed, saved {len(replies)} of {expected} replies{where}: "
            f"{type(failure).__name__}: {failure}"
        )
    print(f"Saved {len(replies)} replies to {run_path}")


if __name__ == "__main__":
    main()
