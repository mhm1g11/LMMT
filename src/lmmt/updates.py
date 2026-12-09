"""Decide whether a GitHub release is newer than this build; no network or GUI."""
import json
import re

from lmmt.branding import APP_VERSION

REPOSITORY_URL = "https://github.com/mhm1g11/LMPT"
RELEASES_URL = REPOSITORY_URL + "/releases"
ISSUES_URL = REPOSITORY_URL + "/issues"
LATEST_API_URL = "https://api.github.com/repos/mhm1g11/LMPT/releases/latest"

_STAGES = {"dev": 0, "a": 1, "alpha": 1, "b": 2, "beta": 2, "rc": 3}
_VERSION = re.compile(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[.-]?(dev|alpha|beta|rc|a|b)\.?(\d*))?",
                      re.IGNORECASE)


def version_key(text):
    """Sortable key: 2.0.0.dev0 < 2.0.0rc1 < 2.0.0 < 2.0.1. None if unreadable."""
    match = _VERSION.fullmatch(str(text).strip())
    if not match:
        return None
    major, minor, patch, stage, number = match.groups()
    return (int(major), int(minor or 0), int(patch or 0),
            _STAGES[stage.lower()] if stage else 4, int(number or 0))


def newer_release(payload, current=APP_VERSION):
    """(version, page URL) if the latest-release JSON is newer, else None.

    Raises ValueError for replies that are not a usable release description.
    """
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("Unexpected reply from GitHub")
    tag = data.get("tag_name")
    latest = version_key(tag)
    if latest is None:
        raise ValueError("The latest release has no readable version number")
    if data.get("draft") or data.get("prerelease") or latest <= version_key(current):
        return None
    url = data.get("html_url")
    # Only ever send the user to this project's own pages.
    if not (isinstance(url, str) and url.startswith(RELEASES_URL + "/")):
        url = RELEASES_URL
    return tag.strip().lstrip("vV"), url
