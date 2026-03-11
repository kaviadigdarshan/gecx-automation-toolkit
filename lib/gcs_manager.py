"""Google Cloud Storage manager for GECX app exports."""

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from google.cloud import storage


class GCSManager:
    """Manages Google Cloud Storage operations for storing and retrieving exports.

    Supports both service account and default credential authentication,
    and provides helpers for versioned upload/download of JSON exports.
    """

    def __init__(
        self, bucket_name: str, credentials_path: Optional[str] = None
    ) -> None:
        """Initialize the GCS manager.

        Args:
            bucket_name: Name of the GCS bucket to operate on.
            credentials_path: Optional path to a service account JSON key file.
                If None, uses application default credentials.
        """
        if credentials_path:
            self.client = storage.Client.from_service_account_json(credentials_path)
        else:
            self.client = storage.Client()
        self.bucket = self.client.bucket(bucket_name)

    @staticmethod
    def parse_gcs_uri(gcs_uri: str) -> Tuple[str, str]:
        """Parse a gs:// URI into bucket name and blob path.

        Args:
            gcs_uri: A GCS URI in the form gs://bucket/path/to/object.

        Returns:
            A tuple of (bucket_name, blob_path).

        Raises:
            ValueError: If the URI does not match the expected gs:// format.
        """
        match = re.match(r"^gs://([^/]+)/(.+)$", gcs_uri)
        if not match:
            raise ValueError(f"Invalid GCS URI format: {gcs_uri}")
        return match.group(1), match.group(2)

    @staticmethod
    def generate_filename(prefix: str) -> str:
        """Generate a timestamped JSON filename.

        Args:
            prefix: The filename prefix (e.g. 'export', 'backup').

        Returns:
            A filename in the form '{prefix}_{YYYYMMDD_HHMMSS}.json'.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{timestamp}.json"

    @staticmethod
    def get_gcs_path(prefix: str, filename: str) -> str:
        """Build a GCS object path from a folder prefix and filename.

        Args:
            prefix: The folder prefix (e.g. 'exports/my-app').
            filename: The filename.

        Returns:
            The combined path '{prefix}/{filename}'.
        """
        return f"{prefix}/{filename}"

    def upload_export(
        self, folder_prefix: str, data_dict: Dict[str, Any]
    ) -> Tuple[str, str]:
        """Upload a JSON export to GCS.

        Generates a timestamped filename, serializes the data as
        indented JSON (UTF-8), and uploads it to the bucket.

        Args:
            folder_prefix: The folder prefix under which to store the file.
            data_dict: The data to serialize and upload.

        Returns:
            A tuple of (blob_name, gs_uri) where blob_name is the full
            object path and gs_uri is the gs:// URI.
        """
        filename = self.generate_filename("export")
        blob_name = self.get_gcs_path(folder_prefix, filename)
        blob = self.bucket.blob(blob_name)
        blob.upload_from_string(
            json.dumps(data_dict, indent=2), content_type="application/json"
        )
        gs_uri = f"gs://{self.bucket.name}/{blob_name}"
        return blob_name, gs_uri

    def download_export(self, blob_name: str) -> Dict[str, Any]:
        """Download and parse a JSON export from GCS.

        Args:
            blob_name: The full object path within the bucket.

        Returns:
            The parsed JSON content as a dict.
        """
        blob = self.bucket.blob(blob_name)
        content = blob.download_as_text(encoding="utf-8")
        return json.loads(content)

    def download_from_uri(self, gcs_uri: str) -> Dict[str, Any]:
        """Download and parse a JSON export from a gs:// URI.

        Args:
            gcs_uri: A GCS URI in the form gs://bucket/path/to/object.

        Returns:
            The parsed JSON content as a dict.
        """
        bucket_name, blob_path = self.parse_gcs_uri(gcs_uri)
        bucket = self.client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        content = blob.download_as_text(encoding="utf-8")
        return json.loads(content)

    def list_versions(
        self, prefix: str, id_pattern: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List versioned export blobs under a prefix, newest first.

        Parses timestamps from filenames matching the pattern
        ``*_YYYYMMDD_HHMMSS.json`` and returns metadata for each blob.

        Args:
            prefix: The folder prefix to list (e.g. 'exports/my-app').
            id_pattern: Optional regex pattern to filter blob names.

        Returns:
            A list of dicts sorted by timestamp (newest first), each with keys:
            blob_name, timestamp, timestamp_str, size_bytes, created, gs_uri.
        """
        blobs = self.client.list_blobs(self.bucket, prefix=f"{prefix}/")
        versions: List[Dict[str, Any]] = []

        for blob in blobs:
            if id_pattern and not re.search(id_pattern, blob.name):
                continue

            ts_match = re.search(r"(\d{8}_\d{6})\.json$", blob.name)
            if not ts_match:
                continue

            timestamp_str = ts_match.group(1)
            timestamp = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S")

            versions.append(
                {
                    "blob_name": blob.name,
                    "timestamp": timestamp,
                    "timestamp_str": timestamp_str,
                    "size_bytes": blob.size,
                    "created": blob.time_created,
                    "gs_uri": f"gs://{self.bucket.name}/{blob.name}",
                }
            )

        versions.sort(key=lambda v: v["timestamp"], reverse=True)
        return versions

    def get_latest_version(self, prefix: str) -> Optional[Dict[str, Any]]:
        """Get the most recent versioned export under a prefix.

        Args:
            prefix: The folder prefix to search.

        Returns:
            A version metadata dict (see list_versions), or None if no
            versions are found.
        """
        versions = self.list_versions(prefix)
        return versions[0] if versions else None

    def get_specific_version(
        self, prefix: str, version_str: str
    ) -> Optional[Dict[str, Any]]:
        """Get a specific versioned export by its timestamp string.

        Args:
            prefix: The folder prefix to search.
            version_str: The timestamp string to match (e.g. '20260312_143000').

        Returns:
            A version metadata dict (see list_versions), or None if no
            matching version is found.
        """
        versions = self.list_versions(prefix)
        for version in versions:
            if version["timestamp_str"] == version_str:
                return version
        return None
