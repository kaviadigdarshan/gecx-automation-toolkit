"""
Unit tests for lib/gecx_client.py
"""

import pytest
from unittest.mock import Mock, MagicMock, patch, call

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from lib.gecx_client import GECXClient, build_parent, BASE_URL


class TestBuildParent:
    """Tests for build_parent helper function."""

    def test_build_parent(self):
        """Test building parent resource path."""
        parent = build_parent('my-project', 'global', 'my-app')
        
        assert parent == 'projects/my-project/locations/global/apps/my-app'

    def test_build_parent_with_different_location(self):
        """Test with non-global location."""
        parent = build_parent('test-proj', 'us-central1', 'test-app')
        
        assert parent == 'projects/test-proj/locations/us-central1/apps/test-app'


class TestGECXClient:
    """Tests for GECXClient class."""

    @patch('lib.gecx_client.get_credentials')
    def test_init_with_service_account(self, mock_get_credentials):
        """Test initialization with service account."""
        mock_creds = MagicMock()
        mock_get_credentials.return_value = (mock_creds, 'sa-token-123')
        
        client = GECXClient(credentials_path='/path/to/creds.json')
        
        assert client._credentials == mock_creds
        assert client._using_service_account is True
        assert client.session.headers['Authorization'] == 'Bearer sa-token-123'
        mock_get_credentials.assert_called_once_with('/path/to/creds.json')

    @patch('lib.gecx_client.get_credentials')
    def test_init_without_credentials(self, mock_get_credentials):
        """Test initialization with gcloud fallback."""
        mock_get_credentials.return_value = (None, 'gcloud-token-456')
        
        client = GECXClient()
        
        assert client._credentials is None
        assert client._using_service_account is False
        assert client.session.headers['Authorization'] == 'Bearer gcloud-token-456'
        mock_get_credentials.assert_called_once_with(None)

    @patch('lib.gecx_client.get_credentials')
    @patch('lib.gecx_client.get_access_token')
    def test_refresh_token_with_gcloud(self, mock_get_token, mock_get_credentials):
        """Test token refresh using gcloud."""
        mock_get_credentials.return_value = (None, 'initial-token')
        mock_get_token.return_value = 'refreshed-token'
        
        client = GECXClient()
        client._refresh_token()
        
        assert client.session.headers['Authorization'] == 'Bearer refreshed-token'
        mock_get_token.assert_called_once()

    @patch('lib.gecx_client.get_credentials')
    def test_refresh_token_with_service_account(self, mock_get_credentials):
        """Test token refresh using service account."""
        mock_creds = MagicMock()
        mock_creds.token = 'refreshed-sa-token'
        mock_get_credentials.return_value = (mock_creds, 'initial-token')
        
        client = GECXClient(credentials_path='/path/to/creds.json')
        client._refresh_token()
        
        assert client.session.headers['Authorization'] == 'Bearer refreshed-sa-token'
        mock_creds.refresh.assert_called_once()

    @patch('lib.gecx_client.get_credentials')
    def test_make_request_success(self, mock_get_credentials):
        """Test successful API request."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = '{"result": "success"}'
        mock_response.json.return_value = {"result": "success"}
        
        with patch.object(client.session, 'request', return_value=mock_response):
            result = client._make_request('GET', 'https://api.example.com/test')
        
        assert result == {"result": "success"}

    @patch('lib.gecx_client.get_credentials')
    def test_make_request_empty_response(self, mock_get_credentials):
        """Test request with empty response body."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = ''
        
        with patch.object(client.session, 'request', return_value=mock_response):
            result = client._make_request('GET', 'https://api.example.com/test')
        
        assert result == {}

    @patch('lib.gecx_client.get_credentials')
    def test_make_request_401_retry(self, mock_get_credentials):
        """Test automatic retry on 401 response."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        
        # First response: 401
        mock_401_response = Mock()
        mock_401_response.status_code = 401
        
        # Second response: 200
        mock_200_response = Mock()
        mock_200_response.status_code = 200
        mock_200_response.text = '{"retried": true}'
        mock_200_response.json.return_value = {"retried": True}
        
        with patch.object(client.session, 'request', side_effect=[mock_401_response, mock_200_response]):
            with patch.object(client, '_refresh_token') as mock_refresh:
                result = client._make_request('GET', 'https://api.example.com/test')
        
        assert result == {"retried": True}
        mock_refresh.assert_called_once()

    @patch('lib.gecx_client.get_credentials')
    def test_make_request_error(self, mock_get_credentials):
        """Test request error handling."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.text = 'Internal Server Error'
        
        with patch.object(client.session, 'request', return_value=mock_response):
            with pytest.raises(Exception, match='Request failed with status 500'):
                client._make_request('GET', 'https://api.example.com/test')

    @patch('lib.gecx_client.get_credentials')
    def test_list_all_single_page(self, mock_get_credentials):
        """Test pagination with single page."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        
        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = {
                'items': [{'id': 1}, {'id': 2}],
                'nextPageToken': None
            }
            
            result = client._list_all('https://api.example.com/list', 'items')
        
        assert len(result) == 2
        assert result[0]['id'] == 1
        mock_request.assert_called_once()

    @patch('lib.gecx_client.get_credentials')
    def test_list_all_multiple_pages(self, mock_get_credentials):
        """Test pagination with multiple pages."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        
        with patch.object(client, '_make_request') as mock_request:
            mock_request.side_effect = [
                {'items': [{'id': 1}], 'nextPageToken': 'page2'},
                {'items': [{'id': 2}], 'nextPageToken': 'page3'},
                {'items': [{'id': 3}], 'nextPageToken': None}
            ]
            
            result = client._list_all('https://api.example.com/list', 'items', page_size=1)
        
        assert len(result) == 3
        assert result[0]['id'] == 1
        assert result[2]['id'] == 3
        assert mock_request.call_count == 3

    @patch('lib.gecx_client.get_credentials')
    def test_list_evaluations(self, mock_get_credentials):
        """Test listing evaluations."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        
        with patch.object(client, '_list_all') as mock_list:
            mock_list.return_value = [{'name': 'eval1'}, {'name': 'eval2'}]
            
            result = client.list_evaluations('my-project', 'global', 'my-app')
        
        assert len(result) == 2
        expected_url = f'{BASE_URL}/projects/my-project/locations/global/apps/my-app/evaluations'
        mock_list.assert_called_once_with(expected_url, 'evaluations')

    @patch('lib.gecx_client.get_credentials')
    def test_get_evaluation(self, mock_get_credentials):
        """Test getting single evaluation."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        
        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = {'name': 'eval1', 'status': 'COMPLETED'}
            
            result = client.get_evaluation('projects/p/locations/l/apps/a/evaluations/e')
        
        assert result['name'] == 'eval1'
        expected_url = f'{BASE_URL}/projects/p/locations/l/apps/a/evaluations/e'
        mock_request.assert_called_once_with('GET', expected_url)

    @patch('lib.gecx_client.get_credentials')
    def test_create_evaluation(self, mock_get_credentials):
        """Test creating evaluation."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        parent = 'projects/p/locations/l/apps/a'
        body = {'displayName': 'Test Eval'}
        
        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = {'name': 'eval123'}
            
            result = client.create_evaluation(parent, body, evaluation_id='test-eval')
        
        assert result['name'] == 'eval123'
        expected_url = f'{BASE_URL}/{parent}/evaluations'
        mock_request.assert_called_once_with(
            'POST', expected_url, json=body, params={'evaluationId': 'test-eval'}
        )

    @patch('lib.gecx_client.get_credentials')
    def test_create_evaluation_without_id(self, mock_get_credentials):
        """Test creating evaluation without explicit ID."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        parent = 'projects/p/locations/l/apps/a'
        body = {'displayName': 'Test Eval'}
        
        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = {'name': 'eval123'}
            
            result = client.create_evaluation(parent, body)
        
        expected_url = f'{BASE_URL}/{parent}/evaluations'
        mock_request.assert_called_once_with(
            'POST', expected_url, json=body, params={}
        )

    @patch('lib.gecx_client.get_credentials')
    def test_list_evaluation_results(self, mock_get_credentials):
        """Test listing evaluation results."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        eval_name = 'projects/p/locations/l/apps/a/evaluations/e'
        
        with patch.object(client, '_list_all') as mock_list:
            mock_list.return_value = [{'id': 'result1'}, {'id': 'result2'}]
            
            result = client.list_evaluation_results(eval_name)
        
        assert len(result) == 2
        expected_url = f'{BASE_URL}/{eval_name}/results'
        mock_list.assert_called_once_with(expected_url, 'results')

    @patch('lib.gecx_client.get_credentials')
    def test_export_app(self, mock_get_credentials):
        """Test exporting app."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        
        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = {'blob': 'export-data'}
            
            result = client.export_app('my-project', 'global', 'my-app')
        
        assert result['blob'] == 'export-data'
        expected_url = f'{BASE_URL}/projects/my-project/locations/global/apps/my-app:export'
        mock_request.assert_called_once_with('POST', expected_url)

    @patch('lib.gecx_client.get_credentials')
    def test_import_app(self, mock_get_credentials):
        """Test importing app."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        body = {'blob': 'import-data'}
        
        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = {'status': 'imported'}
            
            result = client.import_app('my-project', 'global', 'my-app', body)
        
        assert result['status'] == 'imported'
        expected_url = f'{BASE_URL}/projects/my-project/locations/global/apps/my-app:import'
        mock_request.assert_called_once_with('POST', expected_url, json=body)

    @patch('lib.gecx_client.get_credentials')
    def test_list_tools(self, mock_get_credentials):
        """Test listing tools."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        
        with patch.object(client, '_list_all') as mock_list:
            mock_list.return_value = [{'name': 'tool1'}]
            
            result = client.list_tools('proj', 'global', 'app')
        
        expected_url = f'{BASE_URL}/projects/proj/locations/global/apps/app/tools'
        mock_list.assert_called_once_with(expected_url, 'tools')

    @patch('lib.gecx_client.get_credentials')
    def test_create_app_version(self, mock_get_credentials):
        """Test creating app version."""
        mock_get_credentials.return_value = (None, 'token')
        
        client = GECXClient()
        body = {'versionConfig': {}}
        
        with patch.object(client, '_make_request') as mock_request:
            mock_request.return_value = {'name': 'version1'}
            
            result = client.create_app_version('proj', 'global', 'app', body)
        
        expected_url = f'{BASE_URL}/projects/proj/locations/global/apps/app/versions'
        mock_request.assert_called_once_with('POST', expected_url, json=body)
