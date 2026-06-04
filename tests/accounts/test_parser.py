from imap_viewer.accounts.parser import Account, parse_accounts


def test_parses_a_simple_line():
    result = parse_accounts("alice@example.com:secret:imap.example.com:993")
    assert result.accounts == [
        Account("alice@example.com", "secret", "imap.example.com", 993, use_ssl=True)
    ]
    assert result.skipped_lines == []
    assert result.duplicates_removed == 0


def test_password_may_contain_colons():
    result = parse_accounts("bob@x.com:pa:ss:wo:rd:imap.x.com:143")
    acc = result.accounts[0]
    assert acc.password == "pa:ss:wo:rd"
    assert acc.host == "imap.x.com"
    assert acc.port == 143
    assert acc.use_ssl is False  # 143 -> STARTTLS


def test_non_143_port_uses_ssl():
    result = parse_accounts("c@x.com:p:imap.x.com:1993")
    assert result.accounts[0].use_ssl is True


def test_blank_and_whitespace_lines_are_ignored():
    result = parse_accounts("\n   \n a@x.com:p:h:993 \n")
    assert len(result.accounts) == 1
    assert result.skipped_lines == []


def test_malformed_lines_are_reported_not_raised():
    text = "good@x.com:p:h:993\nnotenoughfields\nb@x.com:p:h:notaport"
    result = parse_accounts(text)
    assert len(result.accounts) == 1
    assert result.skipped_lines == [2, 3]  # 1-based line numbers


def test_duplicate_emails_first_wins():
    text = "a@x.com:p1:h1:993\na@x.com:p2:h2:993"
    result = parse_accounts(text)
    assert len(result.accounts) == 1
    assert result.accounts[0].password == "p1"
    assert result.duplicates_removed == 1


def test_repr_hides_password():
    acc = Account("a@x.com", "topsecret", "h", 993, use_ssl=True)
    assert "topsecret" not in repr(acc)
