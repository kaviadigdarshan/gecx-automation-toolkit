"""Shared utility functions for the GECX automation toolkit."""

import re
from datetime import datetime
from typing import List

from tabulate import tabulate


def format_size(size_bytes: int) -> str:
    """Convert a byte count to a human-readable string.

    Uses 1024 as the divisor and formats to 2 decimal places.

    Args:
        size_bytes: The size in bytes.

    Returns:
        A human-readable size string (e.g. '1.50 KB', '3.27 MB').
    """
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size_bytes) < 1024.0 or unit == "TB":
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} TB"


def format_timestamp(iso_string: str) -> str:
    """Parse an ISO 8601 datetime string into a readable format.

    Args:
        iso_string: An ISO 8601 datetime string.

    Returns:
        The formatted string as 'YYYY-MM-DD HH:MM:SS', or the original
        string if parsing fails.
    """
    try:
        dt = datetime.fromisoformat(iso_string)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return iso_string


def sanitize_filename(name: str) -> str:
    """Sanitize a string for safe use as a filename.

    Replaces spaces with underscores, removes characters that are not
    alphanumeric, underscores, hyphens, or dots, and truncates to 100
    characters.

    Args:
        name: The raw filename string.

    Returns:
        The sanitized filename.
    """
    name = name.replace(" ", "_")
    name = re.sub(r"[^a-zA-Z0-9_.\-]", "", name)
    return name[:100]


def build_parent(project: str, location: str, app: str) -> str:
    """Build a GECX parent resource path.

    Args:
        project: GCP project ID.
        location: GCP location (e.g. 'global').
        app: GECX application ID.

    Returns:
        The parent resource string in the form
        'projects/{project}/locations/{location}/apps/{app}'.
    """
    return f"projects/{project}/locations/{location}/apps/{app}"


def print_banner(title: str, char: str = "=", width: int = 80) -> None:
    """Print a visual banner with a title centered between separator lines.

    Args:
        title: The title text to display.
        char: The character used for the separator lines (default '=').
        width: The total width of the banner (default 80).
    """
    line = char * width
    print(line)
    print(title)
    print(line)


def print_summary_table(headers: List[str], rows: List[list]) -> None:
    """Print a formatted table to stdout using the tabulate library.

    Args:
        headers: A list of column header strings.
        rows: A list of rows, where each row is a list of cell values.
    """
    print(tabulate(rows, headers=headers, tablefmt="grid"))
