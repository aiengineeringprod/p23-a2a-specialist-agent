"""Unit tests for inbound message validation, idempotency keys and fingerprints."""

import pytest

from app.a2a.errors import A2AError
from app.task.idempotency import fingerprint, resolve_key
from app.task.messages import MAX_DATA_BYTES, parse_message, strip_control


def base(parts, **extra):
    body = {
        "kind": "message",
        "messageId": "m-1",
        "role": "user",
        "parts": parts,
        "metadata": {"skillId": "summarize_document"},
    }
    body.update(extra)
    return body


def text_part(text):
    return {"kind": "text", "text": text}


def test_valid_text_message_is_accepted():
    message = parse_message(base([text_part("hello")]), max_chars=100)
    assert message.parts[0].text == "hello"


def test_control_characters_are_stripped_and_whitespace_trimmed():
    message = parse_message(base([text_part("  a\x00b\x07c  ")]), max_chars=100)
    assert message.parts[0].text == "abc"


def test_strip_control_keeps_printable_and_newlines():
    assert strip_control("line1\nline2\tok") == "line1\nline2\tok"


def test_text_limit_boundary_is_inclusive():
    parse_message(base([text_part("x" * 10)]), max_chars=10)
    with pytest.raises(A2AError) as info:
        parse_message(base([text_part("x" * 11)]), max_chars=10)
    assert info.value.code == -32602


def test_zero_and_twenty_one_parts_are_refused_and_twenty_is_accepted():
    with pytest.raises(A2AError):
        parse_message(base([]), max_chars=100)
    with pytest.raises(A2AError):
        parse_message(base([text_part("a")] * 21), max_chars=100)
    parse_message(base([text_part("a")] * 20), max_chars=100)


def test_file_parts_are_refused_with_content_type_code():
    part = {"kind": "file", "file": {"uri": "https://example.invalid/x"}}
    with pytest.raises(A2AError) as info:
        parse_message(base([part]), max_chars=100)
    assert info.value.code == -32005
    assert info.value.category == "validation"


def test_agent_role_from_client_is_refused():
    with pytest.raises(A2AError) as info:
        parse_message(base([text_part("hi")], role="agent"), max_chars=100)
    assert info.value.code == -32602


def test_whitespace_only_text_is_refused():
    with pytest.raises(A2AError):
        parse_message(base([text_part("   \x00 ")]), max_chars=100)


def test_data_part_size_boundary():
    small = {"kind": "data", "data": {"v": "x" * 100}}
    parse_message(base([small]), max_chars=100)
    big = {"kind": "data", "data": {"v": "x" * (MAX_DATA_BYTES + 10)}}
    with pytest.raises(A2AError):
        parse_message(base([big]), max_chars=100)


def test_extra_fields_are_ignored_and_cannot_change_identity():
    body = base([text_part("hi")], status={"state": "completed"}, tenantId="other-tenant")
    message = parse_message(body, max_chars=100)
    assert not hasattr(message, "tenant_id")
    assert message.parts[0].text == "hi"


def test_non_object_message_is_invalid_params():
    with pytest.raises(A2AError) as info:
        parse_message("not a message", max_chars=100)
    assert info.value.code == -32602


def test_error_message_never_echoes_client_content():
    with pytest.raises(A2AError) as info:
        parse_message(base([text_part("secret-client-text")], role=123), max_chars=100)
    assert "secret-client-text" not in info.value.message


def test_fingerprint_is_stable_across_key_order_and_changes_with_content():
    a = fingerprint({"x": 1, "y": {"b": 2, "a": 1}})
    b = fingerprint({"y": {"a": 1, "b": 2}, "x": 1})
    assert a == b
    assert a != fingerprint({"x": 2, "y": {"a": 1, "b": 2}})


def test_idempotency_key_prefers_header_and_falls_back_to_message_id():
    assert resolve_key("header-key", "msg-1") == "header-key"
    assert resolve_key(None, "msg-1") == "msg-1"


@pytest.mark.parametrize(("value", "valid"), [("k", True), ("x" * 128, True), ("x" * 129, False)])
def test_idempotency_key_length_boundary(value, valid):
    if valid:
        assert resolve_key(value, "ignored") == value
    else:
        with pytest.raises(A2AError):
            resolve_key(value, "ignored")
