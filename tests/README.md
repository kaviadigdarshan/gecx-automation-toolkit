# GECX Automation Toolkit - Testing Guide

This directory contains the test suite for the GECX Automation Toolkit.

## Test Structure

```
tests/
├── conftest.py              # Shared pytest fixtures and configuration
├── README.md               # This file
├── unit/                   # Unit tests for individual modules
│   ├── test_auth.py
│   ├── test_gecx_client.py
│   ├── test_gcs_manager.py
│   ├── test_sheets_manager.py
│   ├── test_utils.py       # ✅ Complete
│   └── test_welcome_event.py  # ✅ Complete
└── integration/            # Integration tests for end-to-end workflows
    ├── test_end_to_end_export_import.py
    ├── test_end_to_end_results_download.py
    └── test_end_to_end_welcome_event.py
```

## Setup

### Install Test Dependencies

```bash
# Install development dependencies
pip install -r requirements-dev.txt

# Or install both production and development dependencies
pip install -r requirements.txt -r requirements-dev.txt
```

### Test Dependencies

- `pytest` - Testing framework
- `pytest-cov` - Coverage reporting
- `pytest-mock` - Mocking utilities
- `pytest-asyncio` - Async test support
- `responses` - HTTP mocking
- `freezegun` - Time/date mocking

## Running Tests

### Run All Tests

```bash
pytest
```

### Run Specific Test File

```bash
# Run unit tests for utils
pytest tests/unit/test_utils.py

# Run unit tests for welcome event
pytest tests/unit/test_welcome_event.py
```

### Run Tests with Verbose Output

```bash
pytest -v
```

### Run Tests with Coverage Report

```bash
# Run with coverage
pytest --cov=lib --cov=tools

# Generate HTML coverage report
pytest --cov=lib --cov=tools --cov-report=html

# View coverage report
open htmlcov/index.html  # macOS
# or
start htmlcov/index.html  # Windows
```

### Run Specific Test Class or Method

```bash
# Run a specific test class
pytest tests/unit/test_utils.py::TestBuildParent

# Run a specific test method
pytest tests/unit/test_utils.py::TestBuildParent::test_build_parent_basic
```

### Run Tests Matching a Pattern

```bash
# Run all tests with "format" in the name
pytest -k format

# Run all tests NOT matching a pattern
pytest -k "not integration"
```

## Test Categories

### Unit Tests

Unit tests focus on testing individual functions and classes in isolation using mocks for external dependencies.

**Current Status:**
- ✅ `test_utils.py` - Tests for utility functions (build_parent, format_size, etc.)
- ✅ `test_welcome_event.py` - Tests for WelcomeEventIntegrator class
- ⏳ `test_auth.py` - Tests for authentication module (pending)
- ⏳ `test_gecx_client.py` - Tests for GECX API client (pending)
- ⏳ `test_gcs_manager.py` - Tests for GCS operations (pending)
- ⏳ `test_sheets_manager.py` - Tests for Google Sheets operations (pending)

### Integration Tests

Integration tests verify end-to-end workflows with actual or mocked external services.

**Current Status:**
- ⏳ `test_end_to_end_export_import.py` - Export/import workflow (pending)
- ⏳ `test_end_to_end_results_download.py` - Results download workflow (pending)
- ⏳ `test_end_to_end_welcome_event.py` - Welcome event integration (pending)

## Shared Fixtures

The `conftest.py` file provides reusable fixtures:

### Authentication Fixtures
- `mock_credentials` - Mock Google Cloud credentials

### Configuration Fixtures
- `sample_project_config` - Sample GCP project configuration

### Resource Fixtures
- `sample_evaluation` - Sample evaluation resource
- `sample_evaluation_run` - Sample evaluation run
- `sample_evaluation_result` - Sample evaluation result
- `sample_tool` - Sample tool resource
- `sample_export_bundle` - Sample export bundle with evaluations
- `sample_welcome_event_turn` - Sample welcome event turn structure

### Service Fixtures
- `mock_gcs_bucket` - Mock GCS bucket
- `mock_gcs_blob` - Mock GCS blob
- `mock_sheets_service` - Mock Google Sheets service
- `mock_requests_session` - Mock requests session

### Utility Fixtures
- `temp_json_file` - Create temporary JSON files for testing

## Writing Tests

### Example Unit Test

```python
def test_my_function(sample_project_config):
    """Test my_function with sample config."""
    from lib.utils import my_function
    
    result = my_function(sample_project_config)
    
    assert result is not None
    assert 'project' in result
```

### Example Test with Mocking

```python
from unittest.mock import patch, MagicMock

def test_api_call(mock_requests_session):
    """Test API call with mocked response."""
    from lib.gecx_client import GECXClient
    
    with patch('requests.Session', return_value=mock_requests_session):
        client = GECXClient('test-project', 'us-central1', 'app-123')
        result = client.get_evaluation('eval-456')
        
        assert result is not None
```

### Example Parametrized Test

```python
import pytest

@pytest.mark.parametrize('input,expected', [
    (1024, '1.0 KB'),
    (1048576, '1.0 MB'),
    (1073741824, '1.0 GB'),
])
def test_format_size(input, expected):
    """Test format_size with various inputs."""
    from lib.utils import format_size
    
    assert format_size(input) == expected
```

## Continuous Integration

Tests can be integrated into CI/CD pipelines:

```yaml
# Example GitHub Actions workflow
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - uses: actions/setup-python@v2
        with:
          python-version: '3.9'
      - run: pip install -r requirements.txt -r requirements-dev.txt
      - run: pytest --cov=lib --cov=tools --cov-report=xml
      - uses: codecov/codecov-action@v2
```

## Best Practices

1. **Test Naming**: Use descriptive names that explain what is being tested
2. **One Assertion Per Test**: Keep tests focused on a single behavior
3. **Use Fixtures**: Leverage shared fixtures for common test data
4. **Mock External Dependencies**: Isolate code under test from external services
5. **Test Edge Cases**: Include tests for boundary conditions and error cases
6. **Keep Tests Fast**: Use mocks to avoid slow operations
7. **Document Tests**: Add docstrings explaining what each test verifies

## Troubleshooting

### Import Errors

If you encounter import errors, ensure:
1. The project root is in your Python path
2. All `__init__.py` files exist in package directories
3. Dependencies are installed: `pip install -r requirements.txt -r requirements-dev.txt`

### Test Discovery Issues

If pytest doesn't discover your tests:
1. Ensure test files start with `test_`
2. Ensure test functions/methods start with `test_`
3. Check that test directories have `__init__.py` files

### Fixture Not Found

If a fixture is not found:
1. Ensure `conftest.py` is in the tests directory or a parent directory
2. Check fixture names match exactly
3. Verify the fixture is defined with the `@pytest.fixture` decorator

## Coverage Goals

Target coverage levels:
- **Unit Tests**: >80% line coverage for lib/ and tools/ modules
- **Integration Tests**: Key workflows tested end-to-end
- **Edge Cases**: Error handling and boundary conditions covered

## Contributing

When adding new features:
1. Write unit tests for new functions/classes
2. Update integration tests if workflows are affected
3. Ensure all tests pass before submitting changes
4. Aim for >80% code coverage on new code

## Resources

- [Pytest Documentation](https://docs.pytest.org/)
- [Pytest-cov Documentation](https://pytest-cov.readthedocs.io/)
- [Python Mock Documentation](https://docs.python.org/3/library/unittest.mock.html)
