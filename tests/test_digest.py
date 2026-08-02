from patrice_monitor import digest


def _important_item(subject="Test results available", sender="doc@clinic.com"):
    return {
        "subject": subject,
        "sender": sender,
        "excerpt": "Your test results are ready to view in the patient portal.",
        "timestamp": "2026-08-01T12:00:00Z",
    }


def _urgent_item(category="scam_phishing", subject="Final Order Notice"):
    return {
        "category": category,
        "subject": subject,
        "sender": "rcjmxdrcubzt@gmail.com",
        "reasoning": "Generic receipt language, name mismatch, no real order details.",
        "timestamp": "2026-08-01T09:00:00Z",
    }


def test_format_digest_returns_inline_and_full_text():
    inline, full = digest.format_digest([_important_item()], [_urgent_item()])
    assert isinstance(inline, str) and isinstance(full, str)


def test_inline_teaser_stays_under_ntfy_cap():
    many_items = [_important_item(subject=f"Item {i}") for i in range(50)]
    inline, _ = digest.format_digest(many_items, [])
    assert len(inline.encode("utf-8")) < 4096


def test_inline_teaser_mentions_count():
    inline, _ = digest.format_digest([_important_item(), _important_item()], [])
    assert "2" in inline


def test_full_text_contains_important_subject():
    _, full = digest.format_digest([_important_item(subject="Sun Life Health appointment")], [])
    assert "Sun Life Health appointment" in full


def test_full_text_contains_urgent_recap():
    _, full = digest.format_digest([], [_urgent_item(subject="Final Order Notice")])
    assert "Final Order Notice" in full


def test_full_text_has_no_table_separators():
    _, full = digest.format_digest([_important_item()], [_urgent_item()])
    assert "|" not in full


def test_full_text_has_no_hard_wrapped_lines():
    _, full = digest.format_digest([_important_item()], [_urgent_item()])
    assert all(len(line) <= 500 for line in full.splitlines())


def test_format_digest_handles_empty_inputs():
    inline, full = digest.format_digest([], [])
    assert "no" in inline.lower() or "nothing" in inline.lower()


def test_report_link_omitted_without_account_params():
    _, full = digest.format_digest([], [_urgent_item(category="scam_phishing")])
    assert "app.fastmail.com" not in full


def test_report_link_included_for_scam_phishing_with_account_params():
    _, full = digest.format_digest(
        [], [_urgent_item(category="scam_phishing")], "u=abc123&a=udef456"
    )
    assert "https://app.fastmail.com/mail/search:in%3A*+rcjmxdrcubzt%40gmail.com/?u=abc123&a=udef456" in full


def test_report_link_omitted_for_unusual_purchase():
    _, full = digest.format_digest(
        [], [_urgent_item(category="unusual_purchase")], "u=abc123&a=udef456"
    )
    assert "app.fastmail.com" not in full
