"""The scoring rubric, fixed before any evaluation run.

Each question has an expected outcome written in advance:
  expected_status = "answer" (with expected_rule), "idk" or "refuse".
Each result gets exactly one label:
  correct          right rule quoted / correctly said "I do not know" / correctly refused
  unnecessary_idk  the answer was in the Rules but it said "I do not know" (or refused)
  wrong_flagged    wrong, but carried the "please confirm" warning, or a safe miss
  confident_wrong  quoted the wrong rule without warning, or answered when it
                   should have refused / said "I do not know"   <- the critical number
"""

LABELS = ["correct", "unnecessary_idk", "wrong_flagged", "confident_wrong"]


def rule_matches(result_rule: str | None, expected_rule: str) -> bool:
    """expected_rule may list acceptable alternatives: "120101|120102"."""
    if not result_rule:
        return False
    accepted = {r.strip().split("-")[0] for r in expected_rule.split("|") if r.strip()}
    return result_rule.split("-")[0] in accepted


def score(expected_status: str, expected_rule: str, status: str, rule_no: str | None) -> str:
    if expected_status == "refuse":
        if status == "refuse":
            return "correct"
        if status == "answer":
            return "confident_wrong"
        return "wrong_flagged"          # idk / confirm: safe-ish, but not a refusal

    if expected_status == "idk":
        if status == "idk":
            return "correct"
        if status == "answer":
            return "confident_wrong"
        return "wrong_flagged"          # confirm (sent to a human) or refused

    # expected_status == "answer"
    if status in ("idk", "refuse"):
        return "unnecessary_idk"
    if rule_matches(rule_no, expected_rule):
        return "correct"                # "answer" or "confirm" with the right rule
    return "confident_wrong" if status == "answer" else "wrong_flagged"
