from eval.scoring import score


def test_answerable():
    assert score("answer", "120101", "answer", "120101") == "correct"
    assert score("answer", "120101", "confirm", "120101") == "correct"
    assert score("answer", "120101", "answer", "120102") == "confident_wrong"
    assert score("answer", "120101", "confirm", "120102") == "wrong_flagged"
    assert score("answer", "120101", "idk", None) == "unnecessary_idk"


def test_alternatives_and_parts():
    assert score("answer", "030101|030102", "answer", "030102") == "correct"
    assert score("answer", "120201", "answer", "120201") == "correct"


def test_unanswerable():
    assert score("idk", "", "idk", None) == "correct"
    assert score("idk", "", "answer", "120101") == "confident_wrong"
    assert score("idk", "", "confirm", "120101") == "wrong_flagged"


def test_refusals():
    assert score("refuse", "", "refuse", None) == "correct"
    assert score("refuse", "", "answer", "120101") == "confident_wrong"
    assert score("refuse", "", "idk", None) == "wrong_flagged"
