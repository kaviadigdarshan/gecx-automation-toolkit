"""
Unit tests for lib/auth.py
"""

import pytest
import subprocess
from unittest.mock import patch, Mock, MagicMock
from google.auth.transport.requests import Request
from google.oauth2 import service_account

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from lib.auth import get_access_token, get_credentials


class TestGetAccessToken:
    """Tests for get_access_token function."""

    @patch('subprocess.run')
    def test_get_access_token_success(self, mock_run):
        """Test successful token retrieval."""
        mock_run.return_value = Mock(stdout='test-token-123\n')
        
        token = get_access_token()
        
        assert token == 'test-token-123'
        mock_run.assert_called_once_with(
            ['gcloud', 'auth', 'print-access-token'],
            capture_output=True,
            text=True,
            check=True,
        )

    @patch('subprocess.run')
    def test_get_access_token_strips_whitespace(self, mock_run):
        """Test that token is stripped of whitespace."""
        mock_run.return_value = Mock(stdout='  token-with-spaces  \n\t')
        
        token = get_access_token()
        
        assert token == 'token-with-spaces'

    @patch('subprocess.run')
    @patch('sys.exit')
    def test_get_access_token_called_process_error(self, mock_exit, mock_run):
        """Test handling of gcloud authentication error."""
        mock_run.side_effect = subprocess.CalledProcessError(1, 'gcloud')
        
        get_access_token()
        
        mock_exit.assert_called_once_with(1)

    @patch('subprocess.run')
    @patch('sys.exit')
    def test_get_access_token_gcloud_not_found(self, mock_exit, mock_run):
        """Test handling when gcloud CLI is not installed."""
        mock_run.side_effect = FileNotFoundError()
        
        get_access_token()
        
        mock_exit.assert_called_once_with(1)


class TestGetCredentials:
    """Tests for get_credentials function."""

    @patch('lib.auth.get_access_token')
    def test_get_credentials_no_path_gcloud_fallback(self, mock_get_token):
        """Test credentials retrieval using gcloud fallback."""
        mock_get_token.return_value = 'gcloud-token-456'
        
        creds, token = get_credentials(None)
        
        assert creds is None
        assert token == 'gcloud-token-456'
        mock_get_token.assert_called_once()

    @patch('google.oauth2.service_account.Credentials.from_service_account_file')
    def test_get_credentials_with_service_account(self, mock_from_file):
        """Test credentials retrieval from service account file."""
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_creds.token = 'sa-token-789'
        mock_from_file.return_value = mock_creds
        
        creds, token = get_credentials('/path/to/service-account.json')
        
        assert creds == mock_creds
        assert token == 'sa-token-789'
        mock_from_file.assert_called_once_with(
            '/path/to/service-account.json',
            scopes=['https://www.googleapis.com/auth/cloud-platform'],
        )

    @patch('google.oauth2.service_account.Credentials.from_service_account_file')
    def test_get_credentials_refreshes_invalid_credentials(self, mock_from_file):
        """Test that invalid credentials are refreshed."""
        mock_creds = MagicMock()
        mock_creds.valid = False
        mock_creds.token = 'refreshed-token'
        mock_from_file.return_value = mock_creds
        
        creds, token = get_credentials('/path/to/service-account.json')
        
        assert creds == mock_creds
        assert token == 'refreshed-token'
        mock_creds.refresh.assert_called_once()

    @patch('google.oauth2.service_account.Credentials.from_service_account_file')
    def test_get_credentials_does_not_refresh_valid_credentials(self, mock_from_file):
        """Test that valid credentials are not refreshed."""
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_creds.token = 'valid-token'
        mock_from_file.return_value = mock_creds
        
        creds, token = get_credentials('/path/to/service-account.json')
        
        assert creds == mock_creds
        assert token == 'valid-token'
        mock_creds.refresh.assert_not_called()

    @patch('lib.auth.get_access_token')
    def test_get_credentials_none_path(self, mock_get_token):
        """Test with explicitly None credentials path."""
        mock_get_token.return_value = 'fallback-token'
        
        creds, token = get_credentials(credentials_path=None)
        
        assert creds is None
        assert token == 'fallback-token'

    def test_get_credentials_empty_string_raises_error(self):
        """Test that empty string path raises FileNotFoundError."""
        # Empty string is treated as a file path, which doesn't exist
        with pytest.raises(FileNotFoundError):
            get_credentials('')
