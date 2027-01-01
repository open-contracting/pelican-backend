import pytest

from pelican.util.settings import before_breadcrumb


@pytest.mark.parametrize(
    ("crumb", "expected"),
    [
        ({"message": "text"}, {"message": "text"}),
        ({"data": {"http.query": ""}}, {"data": {"http.query": ""}}),
        ({"data": {"http.query": "access_key=abc"}}, {"data": {"http.query": "access_key=[Filtered]"}}),
        ({"data": {"http.query": "access_key=abc&b=c"}}, {"data": {"http.query": "access_key=[Filtered]&b=c"}}),
    ],
)
def test_before_breadcrumb(crumb, expected):
    assert before_breadcrumb(crumb, {}) == expected
