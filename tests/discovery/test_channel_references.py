import pytest

from youtube_mcp.discovery.channel_references import parse_channel_reference
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError

ID = "UCAAAAAAAAAAAAAAAAAAAAAA"


@pytest.mark.parametrize(
    "reference",
    [
        ID,
        f" {ID}\n",
        f"https://youtube.com/channel/{ID}",
        f"https://WWW.YOUTUBE.COM/channel/{ID}/videos?view=0#title",
        f"http://m.youtube.com/channel/{ID}/",
        f"https://music.youtube.com/channel/{ID}",
    ],
)
def test_id_forms(reference):
    assert parse_channel_reference(reference).kind == "id"
    assert parse_channel_reference(reference).value == ID


@pytest.mark.parametrize(
    "reference,expected",
    [
        ("@fixture-seed", "@fixture-seed"),
        ("@Mixed.Case_123", "@Mixed.Case_123"),
        ("https://youtube.com/@fixture-seed", "@fixture-seed"),
        ("https://www.youtube.com/@fixture-seed/streams?si=tracking", "@fixture-seed"),
        ("https://youtube.com/%40fixture-seed/", "@fixture-seed"),
        ("https://youtube.com/@%E6%97%A5%E6%9C%AC", "@日本"),
        ("@हिन्दी", "@हिन्दी"),
    ],
)
def test_handle_forms_preserve_unicode_and_case(reference, expected):
    assert parse_channel_reference(reference).kind == "handle"
    assert parse_channel_reference(reference).value == expected


@pytest.mark.parametrize(
    "reference",
    [
        "",
        "  ",
        None,
        4,
        "UCshort",
        ID + "x",
        "@",
        "@bad/name",
        "@bad name",
        "@.bad",
        "@bad.",
        "@bad😀",
        "@" + "a" * 31,
        "@a\u200bb",
        "youtube.com/@handle",
        f"https://youtube.com.evil.test/channel/{ID}",
        "https://user@youtube.com/@handle",
        "https://youtube.com:443/@handle",
        "ftp://youtube.com/@handle",
        "https://youtu.be/@handle",
        "https://youtube.com/@handle/unknown",
        "https://youtube.com/@handle//",
        "https://youtube.com/@bad%2Fhandle",
        "https://youtube.com/@bad%00handle",
        "https://youtube.com/@%FF",
        "https://[bad/@handle",
        "https://youtube.com/watch?v=fATEvid0001",
        "https://you\ntube.com/@handle",
        "https://youtube.com/c/Legacy",
        "https://youtube.com/user/Legacy",
    ],
)
def test_bad_or_legacy_references_have_actionable_error(reference):
    with pytest.raises(YouTubeMcpError) as exc:
        parse_channel_reference(reference)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
    assert "handle or ID" in exc.value.info.recovery
