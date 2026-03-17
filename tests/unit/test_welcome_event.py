"""
Unit tests for tools/welcome_event/welcome_event.py
"""

import copy
import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch, mock_open

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from tools.welcome_event.welcome_event import (
    WelcomeEventIntegrator,
    WELCOME_EVENT_TURN,
    DEFAULT_TOOL_RESOURCE_NAME,
    PLACEHOLDER_TOOL_RESOURCE_NAME,
)


class TestWelcomeEventIntegrator:
    """Tests for WelcomeEventIntegrator class."""

    @pytest.fixture
    def integrator(self):
        """Create a WelcomeEventIntegrator instance."""
        return WelcomeEventIntegrator(
            tool_resource_name='projects/p/locations/l/apps/a/tools/t123'
        )

    @pytest.fixture
    def sample_test_case_with_turns(self):
        """Sample test case with turns key."""
        return {
            'displayName': 'Test Case',
            'turns': [
                [
                    {'userInput': {'text': 'Hello'}},
                    {'expectation': {'agentResponse': {'chunks': [{'text': 'Hi'}]}}},
                ]
            ]
        }

    @pytest.fixture
    def sample_test_case_with_welcome(self):
        """Sample test case that already has a welcome event."""
        return {
            'displayName': 'Test with Welcome',
            'turns': [
                [
                    {'userInput': {'event': {'event': 'welcome'}}},
                    {'expectation': {'toolCall': {'tool': 'welcome_tool'}}},
                ],
                [
                    {'userInput': {'text': 'Hello'}},
                    {'expectation': {'agentResponse': {'chunks': [{'text': 'Hi'}]}}},
                ]
            ]
        }

    def test_initialization(self, integrator):
        """Test integrator initialization."""
        assert integrator.tool_resource_name == 'projects/p/locations/l/apps/a/tools/t123'
        assert integrator.agent_role == 'Root agent'
        assert integrator.processed == 0
        assert integrator.modified == 0
        assert integrator.skipped == 0
        assert integrator.errors == 0

    def test_initialization_with_custom_params(self):
        """Test initialization with custom parameters."""
        integrator = WelcomeEventIntegrator(
            tool_resource_name='custom-tool',
            welcome_text='Custom welcome!',
            agent_role='Custom Agent',
        )
        assert integrator.tool_resource_name == 'custom-tool'
        assert integrator.agent_role == 'Custom Agent'

    def test_replace_placeholder_in_dict(self, integrator):
        """Test replacing placeholder in dictionary."""
        test_dict = {
            'tool': PLACEHOLDER_TOOL_RESOURCE_NAME,
            'other': 'value',
        }
        integrator._replace_placeholder(test_dict, 'new-tool-name')
        assert test_dict['tool'] == 'new-tool-name'
        assert test_dict['other'] == 'value'

    def test_replace_placeholder_in_nested_dict(self, integrator):
        """Test replacing placeholder in nested dictionary."""
        test_dict = {
            'level1': {
                'level2': {
                    'tool': PLACEHOLDER_TOOL_RESOURCE_NAME,
                }
            }
        }
        integrator._replace_placeholder(test_dict, 'new-tool')
        assert test_dict['level1']['level2']['tool'] == 'new-tool'

    def test_replace_placeholder_in_list(self, integrator):
        """Test replacing placeholder in list."""
        test_list = [
            {'tool': PLACEHOLDER_TOOL_RESOURCE_NAME},
            {'tool': 'other-tool'},
        ]
        integrator._replace_placeholder(test_list, 'new-tool')
        assert test_list[0]['tool'] == 'new-tool'
        assert test_list[1]['tool'] == 'other-tool'

    def test_has_welcome_event_true(self, integrator, sample_test_case_with_welcome):
        """Test detecting existing welcome event."""
        assert integrator.has_welcome_event(sample_test_case_with_welcome) is True

    def test_has_welcome_event_false(self, integrator, sample_test_case_with_turns):
        """Test detecting absence of welcome event."""
        assert integrator.has_welcome_event(sample_test_case_with_turns) is False

    def test_has_welcome_event_empty_turns(self, integrator):
        """Test checking welcome event with empty turns."""
        test_case = {'turns': []}
        assert integrator.has_welcome_event(test_case) is False

    def test_has_welcome_event_no_turns_key(self, integrator):
        """Test checking welcome event when turns key is missing."""
        test_case = {'displayName': 'Test'}
        assert integrator.has_welcome_event(test_case) is False

    def test_get_turns_key_turns(self, integrator):
        """Test getting turns key when 'turns' is present."""
        test_case = {'turns': []}
        assert integrator.get_turns_key(test_case) == 'turns'

    def test_get_turns_key_conversation_turns(self, integrator):
        """Test getting turns key when 'conversationTurns' is present."""
        test_case = {'conversationTurns': []}
        assert integrator.get_turns_key(test_case) == 'conversationTurns'

    def test_get_turns_key_expectations(self, integrator):
        """Test getting turns key when 'expectations' is present."""
        test_case = {'expectations': []}
        assert integrator.get_turns_key(test_case) == 'expectations'

    def test_get_turns_key_not_found(self, integrator):
        """Test getting turns key when no valid key exists."""
        test_case = {'other': 'data'}
        with pytest.raises(ValueError, match='No known turns key found'):
            integrator.get_turns_key(test_case)

    def test_extract_steps_from_list(self, integrator):
        """Test extracting steps from a list turn."""
        turn = [
            {'userInput': {'text': 'Hello'}},
            {'expectation': {'agentResponse': {}}},
        ]
        steps = integrator._extract_steps(turn)
        assert len(steps) == 2
        assert steps[0]['userInput']['text'] == 'Hello'

    def test_extract_steps_from_dict_with_steps_key(self, integrator):
        """Test extracting steps from dict with 'steps' key."""
        turn = {
            'steps': [
                {'userInput': {'text': 'Hello'}},
                {'expectation': {'agentResponse': {}}},
            ]
        }
        steps = integrator._extract_steps(turn)
        assert len(steps) == 2

    def test_extract_steps_from_dict_without_steps_key(self, integrator):
        """Test extracting steps from dict without 'steps' key."""
        turn = {'userInput': {'text': 'Hello'}}
        steps = integrator._extract_steps(turn)
        assert len(steps) == 1
        assert steps[0]['userInput']['text'] == 'Hello'

    def test_build_welcome_turn_list_format(self, integrator):
        """Test building welcome turn matching list format."""
        existing_turn = [{'step': 'data'}]
        welcome_turn = integrator._build_welcome_turn(existing_turn)
        assert isinstance(welcome_turn, list)
        assert len(welcome_turn) == 6  # 6 steps in welcome event

    def test_build_welcome_turn_dict_format(self, integrator):
        """Test building welcome turn matching dict format."""
        existing_turn = {'steps': [{'step': 'data'}]}
        welcome_turn = integrator._build_welcome_turn(existing_turn)
        assert isinstance(welcome_turn, dict)
        assert 'steps' in welcome_turn
        assert len(welcome_turn['steps']) == 6

    def test_prepend_welcome_event_success(self, integrator, sample_test_case_with_turns):
        """Test prepending welcome event to a test case."""
        result = integrator.prepend_welcome_event(sample_test_case_with_turns)
        
        # Should have modified count increased
        assert integrator.modified == 1
        
        # Result should have turns
        assert 'turns' in result
        assert len(result['turns']) == 2  # Welcome + original turn
        
        # First turn should be welcome event
        first_turn = result['turns'][0]
        steps = integrator._extract_steps(first_turn)
        assert any('event' in step.get('userInput', {}) for step in steps)

    def test_prepend_welcome_event_already_has_welcome(self, integrator, sample_test_case_with_welcome):
        """Test prepending when welcome event already exists."""
        initial_turns_count = len(sample_test_case_with_welcome['turns'])
        result = integrator.prepend_welcome_event(sample_test_case_with_welcome)
        
        # Should be skipped
        assert integrator.skipped == 1
        assert integrator.modified == 0
        
        # Turns count should not change
        assert len(result['turns']) == initial_turns_count

    def test_prepend_welcome_event_no_turns_key(self, integrator):
        """Test prepending when test case has no valid turns key."""
        test_case = {'displayName': 'Test', 'other': 'data'}
        result = integrator.prepend_welcome_event(test_case)
        
        # Should increment errors
        assert integrator.errors == 1

    def test_prepend_welcome_event_preserves_original(self, integrator, sample_test_case_with_turns):
        """Test that original test case is not modified."""
        original = copy.deepcopy(sample_test_case_with_turns)
        result = integrator.prepend_welcome_event(sample_test_case_with_turns)
        
        # Original should be unchanged
        assert sample_test_case_with_turns == original
        # Result should be different
        assert result != original

    def test_process_file_single_test_case(self, integrator, tmp_path, sample_test_case_with_turns):
        """Test processing a single test case file."""
        # Create input file
        input_file = tmp_path / 'input.json'
        with open(input_file, 'w', encoding='utf-8') as f:
            json.dump(sample_test_case_with_turns, f)
        
        output_file = tmp_path / 'output.json'
        
        stats = integrator.process_file(str(input_file), str(output_file))
        
        assert stats['processed'] == 1
        assert stats['modified'] == 1
        assert output_file.exists()
        
        # Check output content
        with open(output_file, 'r', encoding='utf-8') as f:
            result = json.load(f)
        assert len(result['turns']) == 2

    def test_process_file_export_bundle(self, integrator, tmp_path, sample_export_bundle):
        """Test processing an export bundle."""
        input_file = tmp_path / 'bundle.json'
        with open(input_file, 'w', encoding='utf-8') as f:
            json.dump(sample_export_bundle, f)
        
        output_file = tmp_path / 'bundle_out.json'
        
        stats = integrator.process_file(str(input_file), str(output_file))
        
        assert stats['processed'] == 1
        assert stats['modified'] == 2  # 2 evaluations in bundle
        
        # Check output
        with open(output_file, 'r', encoding='utf-8') as f:
            result = json.load(f)
        assert 'evaluations' in result
        assert len(result['evaluations']) == 2

    def test_process_file_dry_run(self, integrator, tmp_path, sample_test_case_with_turns):
        """Test dry run mode (no file written)."""
        input_file = tmp_path / 'input.json'
        with open(input_file, 'w', encoding='utf-8') as f:
            json.dump(sample_test_case_with_turns, f)
        
        output_file = tmp_path / 'output.json'
        
        stats = integrator.process_file(str(input_file), str(output_file), dry_run=True)
        
        assert stats['modified'] == 1
        # Output file should not exist
        assert not output_file.exists()

    def test_process_file_invalid_json(self, integrator, tmp_path):
        """Test processing invalid JSON file."""
        input_file = tmp_path / 'invalid.json'
        with open(input_file, 'w') as f:
            f.write('not valid json{{{')
        
        stats = integrator.process_file(str(input_file))
        
        assert stats['errors'] == 1

    def test_process_directory(self, integrator, tmp_path, sample_test_case_with_turns):
        """Test processing multiple files in a directory."""
        # Create input directory with multiple files
        input_dir = tmp_path / 'input'
        input_dir.mkdir()
        
        for i in range(3):
            file_path = input_dir / f'test_{i}.json'
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(sample_test_case_with_turns, f)
        
        output_dir = tmp_path / 'output'
        
        stats = integrator.process_directory(str(input_dir), str(output_dir))
        
        assert stats['processed'] == 3
        assert stats['modified'] == 3
        
        # Check output files exist
        assert (output_dir / 'test_0.json').exists()
        assert (output_dir / 'test_1.json').exists()
        assert (output_dir / 'test_2.json').exists()

    def test_process_directory_empty(self, integrator, tmp_path):
        """Test processing empty directory."""
        input_dir = tmp_path / 'empty'
        input_dir.mkdir()
        
        stats = integrator.process_directory(str(input_dir))
        
        assert stats['processed'] == 0

    def test_process_directory_with_pattern(self, integrator, tmp_path, sample_test_case_with_turns):
        """Test processing directory with custom pattern."""
        input_dir = tmp_path / 'mixed'
        input_dir.mkdir()
        
        # Create JSON and TXT files
        for i in range(2):
            json_file = input_dir / f'test_{i}.json'
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(sample_test_case_with_turns, f)
        
        for i in range(2):
            txt_file = input_dir / f'test_{i}.txt'
            txt_file.write_text('text file')
        
        output_dir = tmp_path / 'output'
        
        stats = integrator.process_directory(str(input_dir), str(output_dir), pattern='*.json')
        
        # Should only process JSON files
        assert stats['processed'] == 2

    def test_print_summary(self, integrator, capsys):
        """Test printing summary."""
        stats = {
            'processed': 5,
            'modified': 3,
            'skipped': 1,
            'errors': 1,
        }
        
        integrator.print_summary(stats)
        
        captured = capsys.readouterr()
        assert '5' in captured.out  # processed count
        assert '3' in captured.out  # modified count
        assert '1' in captured.out  # skipped count
        assert '1' in captured.out  # errors count
