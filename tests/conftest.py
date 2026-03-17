"""
Pytest configuration and shared fixtures for GECX Automation Toolkit tests.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, Mock

import pytest

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture
def mock_credentials():
    """Mock Google Cloud credentials."""
    mock_creds = MagicMock()
    mock_creds.token = "mock_token_12345"
    mock_creds.expired = False
    mock_creds.valid = True
    return mock_creds


@pytest.fixture
def sample_project_config():
    """Sample GCP project configuration."""
    return {
        'project': 'test-project-123',
        'location': 'us-central1',
        'app': 'test-app-456',
    }


@pytest.fixture
def sample_evaluation():
    """Sample evaluation resource."""
    return {
        'name': 'projects/test-project/locations/us/apps/app123/evaluations/eval456',
        'displayName': 'Test Evaluation',
        'state': 'ACTIVE',
        'dataset': 'projects/test-project/locations/us/apps/app123/datasets/ds789',
        'turns': [
            {
                'userInput': {'text': 'Hello'},
            },
            {
                'expectation': {
                    'agentResponse': {
                        'role': 'Root agent',
                        'chunks': [{'text': 'Hi there!'}],
                    }
                }
            }
        ],
        'createTime': '2024-01-01T00:00:00Z',
        'updateTime': '2024-01-02T00:00:00Z',
    }


@pytest.fixture
def sample_evaluation_run():
    """Sample evaluation run resource."""
    return {
        'name': 'projects/test-project/locations/us/apps/app123/evaluationRuns/run789',
        'state': 'SUCCEEDED',
        'createTime': '2024-01-01T00:00:00Z',
        'endTime': '2024-01-01T01:00:00Z',
        'metrics': {
            'totalTestCases': 10,
            'testCaseCount': 10,
            'passRate': 0.8,
        }
    }


@pytest.fixture
def sample_evaluation_result():
    """Sample evaluation result resource."""
    return {
        'name': 'projects/test-project/locations/us/apps/app123/evaluations/eval456/results/res123',
        'status': 'PASSED',
        'metrics': {
            'accuracy': 0.95,
        },
        'expected': {
            'tool': 'search_tool',
            'toolName': 'Search',
        },
        'actual': {
            'tool': 'search_tool',
            'toolName': 'Search',
        },
        'conversation': [
            {'role': 'user', 'content': 'Hello'},
            {'role': 'agent', 'content': 'Hi!'},
        ],
    }


@pytest.fixture
def sample_tool():
    """Sample tool resource."""
    return {
        'name': 'projects/test-project/locations/us/apps/app123/tools/tool001',
        'displayName': 'Search Tool',
        'description': 'Searches for information',
        'type': 'FUNCTION',
        'typeIdentifier': 'search_function',
    }


@pytest.fixture
def sample_export_bundle():
    """Sample export bundle with evaluations."""
    return {
        'evaluations': [
            {
                'displayName': 'Test Case 1',
                'dataset': 'projects/p/locations/l/apps/a/datasets/ds1',
                'turns': [
                    {'userInput': {'text': 'Test 1'}},
                    {'expectation': {'agentResponse': {'chunks': [{'text': 'Response 1'}]}}},
                ],
            },
            {
                'displayName': 'Test Case 2',
                'dataset': 'projects/p/locations/l/apps/a/datasets/ds2',
                'turns': [
                    {'userInput': {'text': 'Test 2'}},
                    {'expectation': {'agentResponse': {'chunks': [{'text': 'Response 2'}]}}},
                ],
            }
        ],
        'metadata': {
            'source_project': 'test-project',
            'source_app': 'test-app',
            'export_time': '2024-01-01T00:00:00Z',
        }
    }


@pytest.fixture
def sample_welcome_event_turn():
    """Sample welcome event turn structure."""
    return [
        {'userInput': {'event': {'event': 'welcome'}}},
        {'expectation': {'toolCall': {'id': 'test-id', 'tool': 'welcome_tool'}}},
        {'expectation': {'updatedVariables': {'custom_output': {'text': ['Welcome!']}}}},
        {'expectation': {'toolResponse': {'id': 'test-id', 'response': {'result': ['Welcome!']}}}},
        {'expectation': {'updatedVariables': {'custom_output': {'payload': {}}}}},
        {'expectation': {'agentResponse': {'chunks': [{'text': 'Welcome!'}]}}},
    ]


@pytest.fixture
def temp_json_file(tmp_path):
    """Create a temporary JSON file for testing."""
    def _create_file(data: Dict[str, Any], filename: str = 'test.json') -> Path:
        file_path = tmp_path / filename
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        return file_path
    return _create_file


@pytest.fixture
def mock_gcs_bucket():
    """Mock GCS bucket."""
    bucket = MagicMock()
    bucket.name = 'test-bucket'
    return bucket


@pytest.fixture
def mock_gcs_blob():
    """Mock GCS blob."""
    blob = MagicMock()
    blob.name = 'test-blob'
    blob.size = 1024
    blob.time_created = '2024-01-01T00:00:00Z'
    blob.download_as_text = MagicMock(return_value='{"test": "data"}')
    return blob


@pytest.fixture
def mock_sheets_service():
    """Mock Google Sheets service."""
    service = MagicMock()
    service.spreadsheets().values().get().execute.return_value = {
        'values': [
            ['Test Case', 'Status', 'Last Run Date', 'Notes'],
            ['Test 1', 'PASSED', '2024-01-01', 'OK'],
        ]
    }
    service.spreadsheets().values().update().execute.return_value = {
        'updatedCells': 1
    }
    service.spreadsheets().values().append().execute.return_value = {
        'updates': {'updatedRows': 1}
    }
    return service


@pytest.fixture
def mock_requests_session():
    """Mock requests Session for API calls."""
    session = MagicMock()
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {'data': 'test'}
    response.raise_for_status = MagicMock()
    session.get.return_value = response
    session.post.return_value = response
    session.patch.return_value = response
    session.delete.return_value = response
    return session
