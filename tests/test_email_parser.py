from comms_agent.parsers.email_parser import (
    parse_raw_email,
    reconstruct_thread,
    strip_quoted_content,
)

RAW = (
    "From: Maria Lopez <maria@site.com>\n"
    "To: David Chen <david@site.com>, Sam <sam@site.com>\n"
    "CC: boss@site.com\n"
    "Subject: Re: Schedule\n"
    "Message-ID: <m2@site.com>\n"
    "In-Reply-To: <m1@site.com>\n"
    "Date: Mon, 13 Jul 2026 10:00:00 +0000\n\n"
    "Sounds good, I'll start Monday.\n\n"
    "On Mon, 13 Jul 2026, David Chen wrote:\n"
    "> Can you start next week?\n"
    "> Thanks\n"
    "-----Original Message-----\n"
    "From: someone\n"
    "old content here\n"
)


def test_parse_headers_and_recipients():
    msg = parse_raw_email(RAW)
    assert msg.message_id == "<m2@site.com>"
    assert msg.in_reply_to == "<m1@site.com>"
    assert "david@site.com" in msg.to and "sam@site.com" in msg.to
    assert msg.cc == ["boss@site.com"]
    assert "Maria Lopez" in msg.sender


def test_strip_quoted_content_removes_history_and_signature():
    body = "Real reply line.\n> quoted\nOn X wrote:\n> more\n-- \nSignature"
    cleaned = strip_quoted_content(body)
    assert "Real reply line." in cleaned
    assert "quoted" not in cleaned
    assert "Signature" not in cleaned


def test_reconstruct_thread_orders_and_dedupes():
    msg = parse_raw_email(RAW)
    thread = reconstruct_thread([msg])
    assert thread.messages[0].unique_body.strip() == "Sounds good, I'll start Monday."
    assert "old content here" not in thread.context_text()
    assert "maria@site.com" in thread.participants


def test_html_body_is_converted_to_text():
    raw = (
        "From: a@b.com\nSubject: hi\nMessage-ID: <h1>\nContent-Type: text/html\n\n"
        "<div>Hello<br>world</div><script>x=1</script>"
    )
    msg = parse_raw_email(raw)
    assert "Hello" in msg.body and "world" in msg.body
    assert "script" not in msg.body.lower()
