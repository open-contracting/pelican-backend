from unittest.mock import patch

import pytest

from pelican.util import settings


@pytest.mark.parametrize(
    ("key", "event", "expected"),
    [
        (None, {"message": "text"}, {"message": "text"}),
        ("", {"message": "text"}, {"message": "text"}),
        ("abc", {"message": "text"}, {"message": "text"}),
        (
            "abc",
            {"breadcrumbs": {"values": [{"data": {"http.query": "access_key=abc&base=EUR"}}]}},
            {"breadcrumbs": {"values": [{"data": {"http.query": "access_key=[Filtered]&base=EUR"}}]}},
        ),
        (
            "abc",
            {"exception": {"values": [{"stacktrace": {"frames": [{"vars": {"url": "'/?access_key=abc'"}}]}}]}},
            {"exception": {"values": [{"stacktrace": {"frames": [{"vars": {"url": "'/?access_key=[Filtered]'"}}]}}]}},
        ),
    ],
)
def test_before_send(key, event, expected):
    with patch.object(settings, "FIXER_IO_API_KEY", key):
        assert settings.before_send(event, {}) == expected
