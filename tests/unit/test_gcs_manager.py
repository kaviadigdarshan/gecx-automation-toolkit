"""
Unit tests for lib/gcs_manager.py
"""

import json
import pytest
from datetime import datetime
from unittest.mock import Mock, MagicMock, patch, call

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from lib.gcs_manager import GCSManager


class TestGCSManager:
    """Tests for GCSManager class."""

    @patch('lib.gcs_manager.storage.Client')
    def test_init_with_credentials_path(self, mock_client_class):
        """Test initialization with service account credentials."""
        mock_client = MagicMock()
        mock_client_class.from_service_account_json.return_value = mock_client
        mock_bucket = MagicMock()
        mock_client.bucket.return_value = mock_bucket
        
        manager = GCSManager('test-bucket', credentials_path='/path/to/creds.json')
        
        mock_client_class.from_service_account_json.assert_called_once_with('/path/to/creds.json')
        mock_client.bucket.assert_called_once_with('test-bucket')
        assert manager.client == mock_client
        assert manager.bucket == mock_bucket

    @patch('lib.gcs_manager.storage.Client')
    def test_init_without_credentials_path(self, mock_client_class):
        """Test initialization with default credentials."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_client.bucket.return_value = mock_bucket
        
        manager = GCSManager('test-bucket')
        
        mock_client_class.assert_called_once_with()
        mock_client.bucket.assert_called_once_with('test-bucket')
        assert manager.client == mock_client
        assert manager.bucket == mock_bucket

    def test_parse_gcs_uri_valid(self):
        """Test parsing valid GCS URI."""
        bucket, path = GCSManager.parse_gcs_uri('gs://my-bucket/path/to/file.json')
        
        assert bucket == 'my-bucket'
        assert path == 'path/to/file.json'

    def test_parse_gcs_uri_with_multiple_slashes(self):
        """Test parsing GCS URI with nested path."""
        bucket, path = GCSManager.parse_gcs_uri('gs://bucket-name/folder/subfolder/file.txt')
        
        assert bucket == 'bucket-name'
        assert path == 'folder/subfolder/file.txt'

    def test_parse_gcs_uri_invalid_no_gs_prefix(self):
        """Test parsing invalid URI without gs:// prefix."""
        with pytest.raises(ValueError, match='Invalid GCS URI format'):
            GCSManager.parse_gcs_uri('http://bucket/path')

    def test_parse_gcs_uri_invalid_no_path(self):
        """Test parsing invalid URI without path."""
        with pytest.raises(ValueError, match='Invalid GCS URI format'):
            GCSManager.parse_gcs_uri('gs://bucket-only')

    def test_parse_gcs_uri_invalid_empty(self):
        """Test parsing empty URI."""
        with pytest.raises(ValueError, match='Invalid GCS URI format'):
            GCSManager.parse_gcs_uri('')

    @patch('lib.gcs_manager.datetime')
    def test_generate_filename(self, mock_datetime):
        """Test filename generation with timestamp."""
        mock_datetime.now.return_value.strftime.return_value = '20260317_083000'
        
        filename = GCSManager.generate_filename('export')
        
        assert filename == 'export_20260317_083000.json'
        mock_datetime.now.return_value.strftime.assert_called_once_with('%Y%m%d_%H%M%S')

    @patch('lib.gcs_manager.datetime')
    def test_generate_filename_different_prefix(self, mock_datetime):
        """Test filename generation with different prefix."""
        mock_datetime.now.return_value.strftime.return_value = '20260317_120000'
        
        filename = GCSManager.generate_filename('backup')
        
        assert filename == 'backup_20260317_120000.json'

    def test_get_gcs_path(self):
        """Test GCS path construction."""
        path = GCSManager.get_gcs_path('exports/my-app', 'export_20260317.json')
        
        assert path == 'exports/my-app/export_20260317.json'

    def test_get_gcs_path_no_prefix(self):
        """Test GCS path with empty prefix."""
        path = GCSManager.get_gcs_path('', 'file.json')
        
        assert path == '/file.json'

    @patch('lib.gcs_manager.storage.Client')
    @patch('lib.gcs_manager.GCSManager.generate_filename')
    def test_upload_export(self, mock_generate_filename, mock_client_class):
        """Test uploading export data."""
        mock_generate_filename.return_value = 'export_20260317_083000.json'
        
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_bucket.name = 'test-bucket'
        mock_client.bucket.return_value = mock_bucket
        mock_blob = MagicMock()
        mock_bucket.blob.return_value = mock_blob
        
        manager = GCSManager('test-bucket')
        data_dict = {'key': 'value', 'number': 123}
        
        blob_name, gs_uri = manager.upload_export('exports/my-app', data_dict)
        
        assert blob_name == 'exports/my-app/export_20260317_083000.json'
        assert gs_uri == 'gs://test-bucket/exports/my-app/export_20260317_083000.json'
        
        mock_bucket.blob.assert_called_once_with('exports/my-app/export_20260317_083000.json')
        
        # Verify upload was called with correct JSON
        uploaded_content = mock_blob.upload_from_string.call_args[0][0]
        assert json.loads(uploaded_content) == data_dict
        assert mock_blob.upload_from_string.call_args[1]['content_type'] == 'application/json'

    @patch('lib.gcs_manager.storage.Client')
    def test_download_export(self, mock_client_class):
        """Test downloading export data."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_client.bucket.return_value = mock_bucket
        mock_blob = MagicMock()
        mock_bucket.blob.return_value = mock_blob
        
        test_data = {'downloaded': True, 'value': 456}
        mock_blob.download_as_text.return_value = json.dumps(test_data)
        
        manager = GCSManager('test-bucket')
        result = manager.download_export('exports/test.json')
        
        assert result == test_data
        mock_bucket.blob.assert_called_once_with('exports/test.json')
        mock_blob.download_as_text.assert_called_once_with(encoding='utf-8')

    @patch('lib.gcs_manager.storage.Client')
    def test_download_from_uri(self, mock_client_class):
        """Test downloading from GCS URI."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        # Setup bucket for initialization
        mock_init_bucket = MagicMock()
        
        # Setup bucket for download_from_uri
        mock_download_bucket = MagicMock()
        mock_client.bucket.side_effect = [mock_init_bucket, mock_download_bucket]
        
        mock_blob = MagicMock()
        mock_download_bucket.blob.return_value = mock_blob
        
        test_data = {'from_uri': True}
        mock_blob.download_as_text.return_value = json.dumps(test_data)
        
        manager = GCSManager('init-bucket')
        result = manager.download_from_uri('gs://other-bucket/path/to/file.json')
        
        assert result == test_data
        assert mock_client.bucket.call_count == 2
        mock_client.bucket.assert_any_call('other-bucket')
        mock_download_bucket.blob.assert_called_once_with('path/to/file.json')

    @patch('lib.gcs_manager.storage.Client')
    def test_list_versions(self, mock_client_class):
        """Test listing versioned exports."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_bucket.name = 'test-bucket'
        mock_client.bucket.return_value = mock_bucket
        
        # Create mock blobs
        blob1 = MagicMock()
        blob1.name = 'exports/app/export_20260317_100000.json'
        blob1.size = 1024
        blob1.time_created = datetime(2026, 3, 17, 10, 0, 0)
        
        blob2 = MagicMock()
        blob2.name = 'exports/app/export_20260317_090000.json'
        blob2.size = 2048
        blob2.time_created = datetime(2026, 3, 17, 9, 0, 0)
        
        blob3 = MagicMock()
        blob3.name = 'exports/app/other_file.txt'  # Should be filtered out
        
        mock_client.list_blobs.return_value = [blob1, blob2, blob3]
        
        manager = GCSManager('test-bucket')
        versions = manager.list_versions('exports/app')
        
        assert len(versions) == 2
        # Should be sorted by timestamp, newest first
        assert versions[0]['timestamp_str'] == '20260317_100000'
        assert versions[1]['timestamp_str'] == '20260317_090000'
        assert versions[0]['size_bytes'] == 1024
        assert versions[1]['size_bytes'] == 2048
        assert versions[0]['gs_uri'] == 'gs://test-bucket/exports/app/export_20260317_100000.json'

    @patch('lib.gcs_manager.storage.Client')
    def test_list_versions_with_pattern(self, mock_client_class):
        """Test listing versions with ID pattern filter."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_bucket.name = 'test-bucket'
        mock_client.bucket.return_value = mock_bucket
        
        blob1 = MagicMock()
        blob1.name = 'exports/app1_export_20260317_100000.json'
        blob1.size = 100
        blob1.time_created = datetime(2026, 3, 17, 10, 0, 0)
        
        blob2 = MagicMock()
        blob2.name = 'exports/app2_export_20260317_100000.json'
        blob2.size = 200
        blob2.time_created = datetime(2026, 3, 17, 10, 0, 0)
        
        mock_client.list_blobs.return_value = [blob1, blob2]
        
        manager = GCSManager('test-bucket')
        versions = manager.list_versions('exports', id_pattern='app1')
        
        assert len(versions) == 1
        assert 'app1' in versions[0]['blob_name']

    @patch('lib.gcs_manager.storage.Client')
    def test_get_latest_version(self, mock_client_class):
        """Test getting the latest version."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_bucket.name = 'test-bucket'
        mock_client.bucket.return_value = mock_bucket
        
        blob1 = MagicMock()
        blob1.name = 'exports/app/export_20260317_100000.json'
        blob1.size = 1024
        blob1.time_created = datetime(2026, 3, 17, 10, 0, 0)
        
        blob2 = MagicMock()
        blob2.name = 'exports/app/export_20260317_090000.json'
        blob2.size = 2048
        blob2.time_created = datetime(2026, 3, 17, 9, 0, 0)
        
        mock_client.list_blobs.return_value = [blob1, blob2]
        
        manager = GCSManager('test-bucket')
        latest = manager.get_latest_version('exports/app')
        
        assert latest is not None
        assert latest['timestamp_str'] == '20260317_100000'

    @patch('lib.gcs_manager.storage.Client')
    def test_get_latest_version_none(self, mock_client_class):
        """Test getting latest version when none exist."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_client.bucket.return_value = mock_bucket
        
        mock_client.list_blobs.return_value = []
        
        manager = GCSManager('test-bucket')
        latest = manager.get_latest_version('exports/app')
        
        assert latest is None

    @patch('lib.gcs_manager.storage.Client')
    def test_get_specific_version(self, mock_client_class):
        """Test getting a specific version by timestamp."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_bucket.name = 'test-bucket'
        mock_client.bucket.return_value = mock_bucket
        
        blob1 = MagicMock()
        blob1.name = 'exports/app/export_20260317_100000.json'
        blob1.size = 1024
        blob1.time_created = datetime(2026, 3, 17, 10, 0, 0)
        
        blob2 = MagicMock()
        blob2.name = 'exports/app/export_20260317_090000.json'
        blob2.size = 2048
        blob2.time_created = datetime(2026, 3, 17, 9, 0, 0)
        
        mock_client.list_blobs.return_value = [blob1, blob2]
        
        manager = GCSManager('test-bucket')
        version = manager.get_specific_version('exports/app', '20260317_090000')
        
        assert version is not None
        assert version['timestamp_str'] == '20260317_090000'
        assert version['size_bytes'] == 2048

    @patch('lib.gcs_manager.storage.Client')
    def test_get_specific_version_not_found(self, mock_client_class):
        """Test getting specific version that doesn't exist."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_bucket = MagicMock()
        mock_bucket.name = 'test-bucket'
        mock_client.bucket.return_value = mock_bucket
        
        blob1 = MagicMock()
        blob1.name = 'exports/app/export_20260317_100000.json'
        blob1.size = 1024
        blob1.time_created = datetime(2026, 3, 17, 10, 0, 0)
        
        mock_client.list_blobs.return_value = [blob1]
        
        manager = GCSManager('test-bucket')
        version = manager.get_specific_version('exports/app', '20260316_120000')
        
        assert version is None
