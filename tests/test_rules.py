from supplement_label_check.rules import Rule, Source, evaluate

SOURCE = Source("Example section", "https://example.org", "2026-12-01")


def test_groups_use_alternatives_and_report_partial_line_numbers():
    rule = Rule(
        "TEST", "Test cue", "Check the heading and value.", (SOURCE,),
        ((r"^dose:", r"^posologie:"), (r"\b\d+ mg\b",)),
    )

    partial = evaluate("Title\r\nPosologie: only\n", (rule,))[0]
    assert (partial.status, partial.line_ranges) == ("missing", ((2, 2),))

    full = evaluate("Title\r\nPosologie: details\rTake 25 mg\r", (rule,))[0]
    assert (full.status, full.line_ranges) == ("present", ((2, 2), (3, 3)))


def test_decomposed_french_matches_case_insensitively():
    rule = Rule("TEST", "Expiry", "Check the date.", (SOURCE,), ((r"^p\u00e9remption",),))

    finding = evaluate("Title\nPE\u0301REMPTION", (rule,))[0]

    assert (finding.status, finding.line_ranges) == ("present", ((2, 2),))


def test_unconditional_manual_check_has_no_text_evidence():
    rule = Rule("TEST", "Artwork", "Review original packaging.", (SOURCE,))

    finding = evaluate("Artwork\nEverything present", (rule,))[0]

    assert (finding.rule, finding.status, finding.line_ranges) == (rule, "review", ())


def test_evidence_line_numbers_are_sorted_and_unique():
    rule = Rule(
        "TEST", "Test cue", "Check two spellings.", (SOURCE,),
        ((r"^third",), (r"^first",), (r"^THIRD",)),
    )

    finding = evaluate("First\nSecond\nThird\nThird again", (rule,))[0]

    assert (finding.status, finding.line_ranges) == ("present", ((1, 1), (3, 3)))


def test_first_cue_records_whole_multiline_match_and_excludes_trailing_newline():
    rule = Rule(
        "TEST", "Quantity", "Check the amount.", (SOURCE,),
        ((r"^ingredient\n[^\n]+\n\d+ mg\n",),),
    )

    finding = evaluate("Header\r\nIngredient\r\nVitamin C\r100 mg\nIngredient\nVitamin C\n50 mg\n", (rule,))[0]

    assert (finding.status, finding.line_ranges) == ("present", ((2, 4),))


def test_context_matcher_can_report_ambiguous_evidence_in_a_review():
    def match_context(normalized_text):
        assert normalized_text == "Title\nContext\n2 units"
        return "review", ((14, 21),)

    rule = Rule("TEST", "Quantity", "Check the package.", (SOURCE,), matcher=match_context)

    finding = evaluate("Title\r\nContext\r2 units", (rule,))[0]

    assert (finding.status, finding.line_ranges) == ("review", ((3, 3),))
