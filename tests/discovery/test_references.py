import pytest

from youtube_mcp.discovery.references import parse_video_reference
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError

ID = "fATEvid0001"


@pytest.mark.parametrize(
    "reference",
    [
        ID,
        f" {ID}\n",
        f"https://www.youtube.com/watch?v={ID}",
        f"http://youtube.com/watch?list=PLsample&v={ID}&t=12#chapter",
        f"https://m.youtube.com/watch?v={ID}",
        f"https://music.youtube.com/watch?v={ID}",
        f"https://youtu.be/{ID}?si=tracking&t=1",
        f"https://www.youtube.com/shorts/{ID}",
        f"https://youtube.com/embed/{ID}",
        f"https://youtube.com/live/{ID}",
        f"https://WWW.YOUTUBE.COM/watch?v={ID}",
        "aB_09-zX123",
    ],
)
def test_equivalent_supported_references(reference):
    assert parse_video_reference(reference) == ("aB_09-zX123" if reference == "aB_09-zX123" else ID)


@pytest.mark.parametrize(
    "reference",
    [
        "",
        "  ",
        None,
        123,
        "short",
        ID + "x",
        "abcdefghijé",
        "youtube.com/watch?v=" + ID,
        f"https://youtube.com.evil.test/watch?v={ID}",
        f"https://youtube.com@evil.test/watch?v={ID}",
        f"https://user@youtube.com/watch?v={ID}",
        f"https://youtube.com:443/watch?v={ID}",
        f"https://youtube.com:/watch?v={ID}",
        f"ftp://youtube.com/watch?v={ID}",
        f"https://youtube.com/watch?v={ID}&v={ID}",
        f"https://youtube.com/watch?v=&v={ID}",
        f"https://youtube.com/watch?V={ID}",
        "https://youtube.com/playlist?list=abc",
        f"https://youtu.be/{ID}/extra",
        f"https://youtu.be/{ID}?v={ID}",
        f"https://youtube.com/shorts/{ID}?v={ID}",
        f"https://youtube.com/watch?v={ID}%0a",
        f"https://you\ntube.com/watch?v={ID}",
        "https://[invalid/watch?v=" + ID,
    ],
)
def test_rejects_ambiguous_or_unsupported_references(reference):
    with pytest.raises(YouTubeMcpError) as exc:
        parse_video_reference(reference)
    assert exc.value.info.category == ErrorCategory.INVALID_INPUT
