"""Strict GitHub repository URL validator to prevent SSRF and injection."""

import re
from urllib.parse import urlsplit

# Owner and repo names: 1-100 chars of letters, digits, '-', '_', '.'
_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
# Reject any ASCII control character or whitespace anywhere in the URL
_BAD_CHARS_RE = re.compile(r"[\s\x00-\x1f\x7f]")


class InvalidRepoURL(ValueError):
    """Raised when a repository URL is invalid or unsafe."""


def parse_github_url(url: str) -> tuple[str, str, str]:
    """Validate a public GitHub HTTPS URL and return (owner, repo, canonical_url).

    Allowed forms:
    - https://github.com/<owner>/<repo>
    - https://github.com/<owner>/<repo>.git
    - https://github.com/<owner>/<repo>/
    - https://github.com/<owner>/<repo>/tree/<branch>...

    All other schemes, hosts, subdomains, IPs, ports, userinfo, queries,
    fragments, URL-encoded tricks, and whitespace/control chars are rejected.
    """
    if not isinstance(url, str) or not url:
        raise InvalidRepoURL("Repository URL must be a non-empty string.")

    if _BAD_CHARS_RE.search(url):
        raise InvalidRepoURL("Repository URL must not contain whitespace or control characters.")

    if "%" in url:
        raise InvalidRepoURL("Repository URL must not contain URL-encoded characters.")

    if "@" in url:
        raise InvalidRepoURL("Repository URL must not contain userinfo or SSH syntax.")

    parsed = urlsplit(url)

    if parsed.scheme.lower() != "https":
        raise InvalidRepoURL("Only https:// GitHub repository URLs are allowed.")

    # Strict host check: must be exact github.com with no port or userinfo.
    if parsed.netloc.lower() != "github.com":
        raise InvalidRepoURL("Only public github.com repositories are allowed.")

    if parsed.query or "?" in url:
        raise InvalidRepoURL("Repository URL must not contain query parameters.")

    if parsed.fragment or "#" in url:
        raise InvalidRepoURL("Repository URL must not contain URL fragments.")

    if not parsed.path.startswith("/"):
        raise InvalidRepoURL("Repository URL must include /<owner>/<repo>.")

    parts = parsed.path.strip("/").split("/")

    # Accept /<owner>/<repo> or /<owner>/<repo>/tree/<branch>...
    if len(parts) == 2:
        owner, raw_repo = parts
    elif len(parts) >= 4 and parts[2] == "tree" and all(parts[3:]):
        owner, raw_repo = parts[0], parts[1]
    else:
        raise InvalidRepoURL(
            "URL must match https://github.com/<owner>/<repo> "
            "(optionally with .git or /tree/<branch>)."
        )

    repo = raw_repo[:-4] if raw_repo.endswith(".git") else raw_repo

    if not _is_valid_segment(owner) or not _is_valid_segment(repo):
        raise InvalidRepoURL(
            "Owner and repository names must be 1-100 characters "
            "(letters, digits, '-', '_', '.') and cannot be '.' or '..'."
        )

    canonical_url = f"https://github.com/{owner}/{repo}"
    return owner, repo, canonical_url


def _is_valid_segment(value: str) -> bool:
    """Return True if a GitHub owner or repo name is syntactically safe."""
    if value in ("", ".", ".."):
        return False
    return bool(_SEGMENT_RE.match(value))
