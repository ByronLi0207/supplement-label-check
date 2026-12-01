from supplement_label_check.rules import Rule, Source, evaluate

SOURCE = Source("Example section", "https://example.org", "2026-12-01")


def test_groups_use_alternatives_and_report_partial_line_numbers():
    rule = Rule(
        "TEST", "Test cue", "Check the heading and value.", (SOURCE,),
        ((r"^dose:", r"^posologie:"), (r"\b\d+ mg\b",)),
    )

    partial = evaluate("Title\r\nPosologie: only\n", (rule,))[0]
    assert (partial.status, partial.lines) == ("missing", (2,))

    full = evaluate("Title\r\nPosologie: details\rTake 25 mg\r", (rule,))[0]
    assert (full.status, full.lines) == ("present", (2, 3))


def test_decomposed_french_matches_case_insensitively():
    rule = Rule("TEST", "Expiry", "Check the date.", (SOURCE,), ((r"^p\u00e9remption",),))

    finding = evaluate("Title\nPE\u0301REMPTION", (rule,))[0]

    assert (finding.status, finding.lines) == ("present", (2,))


def test_unconditional_manual_check_has_no_text_evidence():
    rule = Rule("TEST", "Artwork", "Review original packaging.", (SOURCE,))

    finding = evaluate("Artwork\nEverything present", (rule,))[0]

    assert (finding.rule, finding.status, finding.lines) == (rule, "review", ())


def test_evidence_line_numbers_are_sorted_and_unique():
    rule = Rule(
        "TEST", "Test cue", "Check two spellings.", (SOURCE,),
        ((r"^third",), (r"^first",), (r"^THIRD",)),
    )

    finding = evaluate("First\nSecond\nThird\nThird again", (rule,))[0]

    assert (finding.status, finding.lines) == ("present", (1, 3))
