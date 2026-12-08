"""Command-line interface.

  python cli.py "How many days of annual leave do I get?"
  python cli.py --retriever embed          (interactive; empty line to quit)
  python cli.py --debug "..."              (also show scores and runner-up rules)
"""

import argparse

from src.assistant import make_assistant


def show(result: dict, debug: bool) -> None:
    print(f"\n[{result['status'].upper()}]")
    print(result["message"])
    if debug and result["top_score"] is not None:
        print(f"\n  top score = {result['top_score']:.3f}   gap to 2nd = {result['gap']:.3f}")
        for chunk_id, score in result["candidates"]:
            print(f"    {chunk_id:>10}  {score:.3f}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the Public Service Rules 2021.")
    parser.add_argument("question", nargs="*")
    parser.add_argument("--retriever", choices=["tfidf", "tfidf2", "embed"], default="tfidf")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    assistant = make_assistant(args.retriever)

    if args.question:
        show(assistant.answer(" ".join(args.question)), args.debug)
        return

    print("Ask about appointments, discipline, leave or sick leave. Empty line to quit.")
    while question := input("> ").strip():
        show(assistant.answer(question), args.debug)


if __name__ == "__main__":
    main()
