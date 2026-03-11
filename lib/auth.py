"""Authentication utilities for GCP access."""

import subprocess
import sys
from typing import Optional, Tuple

from google.auth.transport.requests import Request
from google.oauth2 import service_account


def get_access_token() -> str:
    """Retrieve a GCP access token using the gcloud CLI.

    Runs 'gcloud auth print-access-token' and returns the token string.

    Returns:
        str: The access token from gcloud.

    Raises:
        SystemExit: If gcloud is not installed or the user is not authenticated.
    """
    try:
        result = subprocess.run(
            ["gcloud", "auth", "print-access-token"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError:
        print("❌ Failed to get access token. Please run 'gcloud auth login' first.")
        sys.exit(1)
    except FileNotFoundError:
        print("❌ gcloud not found. Please install the Google Cloud SDK.")
        sys.exit(1)


def get_credentials(
    credentials_path: Optional[str] = None,
) -> Tuple:
    """Load GCP credentials from a service account JSON file or fall back to gcloud.

    If credentials_path is provided, loads service account credentials from the
    JSON file with the cloud-platform scope and refreshes them if needed.
    If credentials_path is None, obtains a token via the gcloud CLI instead.

    Args:
        credentials_path: Optional path to a service account JSON key file.

    Returns:
        A tuple of (credentials_object, token_string). When using gcloud CLI
        fallback, credentials_object is None.
    """
    if credentials_path is not None:
        credentials = service_account.Credentials.from_service_account_file(
            credentials_path,
            scopes=["https://www.googleapis.com/auth/cloud-platform"],
        )
        if not credentials.valid:
            credentials.refresh(Request())
        return credentials, credentials.token

    token = get_access_token()
    return None, token
