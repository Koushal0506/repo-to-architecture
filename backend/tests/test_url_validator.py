"""Tests for strict GitHub URL validation and SSRF prevention."""

import pytest

from app.services.url_validator import InvalidRepoURL, parse_github_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "http://github.com/octocat/Hello-World",
        "file:///etc/passwd",
        "ssh://github.com/octocat/Hello-World.git",
        "git@github.com:octocat/Hello-World.git",
        "https://localhost/octocat/Hello-World",
        "https://127.0.0.1/octocat/Hello-World",
        "https://169.254.169.254/latest/meta-data",
        "https://github.com.evil.com/octocat/Hello-World",
        "https://gist.github.com/octocat/Hello-World",
        "https://user:pass@github.com/octocat/Hello-World",
        "https://github.com:443/octocat/Hello-World",
        "https://github.com/octocat/Hello-World?tab=repositories",
        "https://github.com/octocat/Hello-World#readme",
        "https://github.com/octocat/Hello%20World",
        "https://github.com/octocat/Hello-World\n",
        " https://github.com/octocat/Hello-World",
        "https://github.com/octocat",
        "https://github.com/../etc",
        "https://github.com/octocat/Hello-World/blob/main/README.md",
    ],
)
def test_bad_urls_rejected(bad_url: str) -> None:
    with pytest.raises(InvalidRepoURL):
        parse_github_url(bad_url)


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        (
            "https://github.com/octocat/Hello-World",
            ("octocat", "Hello-World", "https://github.com/octocat/Hello-World"),
        ),
        (
            "https://github.com/octocat/Hello-World.git",
            ("octocat", "Hello-World", "https://github.com/octocat/Hello-World"),
        ),
        (
            "https://github.com/octocat/Hello-World/",
            ("octocat", "Hello-World", "https://github.com/octocat/Hello-World"),
        ),
        (
            "https://github.com/octocat/Hello-World/tree/main",
            ("octocat", "Hello-World", "https://github.com/octocat/Hello-World"),
        ),
        (
            "https://github.com/tiangolo/fastapi/tree/master/docs",
            ("tiangolo", "fastapi", "https://github.com/tiangolo/fastapi"),
        ),
        (
            "https://github.com/owner_1.test/repo-2.name/",
            ("owner_1.test", "repo-2.name", "https://github.com/owner_1.test/repo-2.name"),
        ),
    ],
)
def test_good_urls_normalized(raw_url: str, expected: tuple[str, str, str]) -> None:
    assert parse_github_url(raw_url) == expected
