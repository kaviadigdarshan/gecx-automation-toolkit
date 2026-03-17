"""
Unit tests for lib/utils.py utility functions.
"""

import pytest
from datetime import datetime
from lib.utils import (
    build_parent,
    format_size,
    format_timestamp,
    sanitize_filename,
    print_banner,
    print_summary_table,
)


class TestBuildParent:
    """Tests for build_parent function."""

    def test_build_parent_basic(self):
        """Test building a basic parent resource name."""
        result = build_parent('my-project', 'us-central1', 'app-123')
        expected = 'projects/my-project/locations/us-central1/apps/app-123'
        assert result == expected

    def test_build_parent_with_special_chars(self):
        """Test building parent with special characters in IDs."""
        result = build_parent('project-123', 'us-west1', 'app-456-test')
        expected = 'projects/project-123/locations/us-west1/apps/app-456-test'
        assert result == expected

    def test_build_parent_empty_strings(self):
        """Test building parent with empty strings."""
        result = build_parent('', '', '')
        expected = 'projects//locations//apps/'
        assert result == expected


class TestFormatSize:
    """Tests for format_size function."""

    def test_format_bytes(self):
        """Test formatting bytes."""
        assert format_size(500) == '500.00 B'
        assert format_size(1023) == '1023.00 B'

    def test_format_kilobytes(self):
        """Test formatting kilobytes."""
        assert format_size(1024) == '1.00 KB'
        assert format_size(2048) == '2.00 KB'
        assert format_size(1536) == '1.50 KB'

    def test_format_megabytes(self):
        """Test formatting megabytes."""
        assert format_size(1024 * 1024) == '1.00 MB'
        assert format_size(1024 * 1024 * 5) == '5.00 MB'
        assert format_size(1024 * 1024 * 1.5) == '1.50 MB'

    def test_format_gigabytes(self):
        """Test formatting gigabytes."""
        assert format_size(1024 * 1024 * 1024) == '1.00 GB'
        assert format_size(1024 * 1024 * 1024 * 2.5) == '2.50 GB'

    def test_format_zero(self):
        """Test formatting zero bytes."""
        assert format_size(0) == '0.00 B'

    def test_format_negative(self):
        """Test formatting negative values (edge case)."""
        # Should handle gracefully
        result = format_size(-100)
        assert 'B' in result


class TestFormatTimestamp:
    """Tests for format_timestamp function."""

    def test_format_valid_timestamp(self):
        """Test formatting a valid ISO timestamp."""
        timestamp = '2024-01-15T10:30:45Z'
        result = format_timestamp(timestamp)
        assert '2024-01-15' in result
        assert '10:30:45' in result

    def test_format_timestamp_with_microseconds(self):
        """Test formatting timestamp with microseconds."""
        timestamp = '2024-01-15T10:30:45.123456Z'
        result = format_timestamp(timestamp)
        assert '2024-01-15' in result

    def test_format_invalid_timestamp(self):
        """Test formatting an invalid timestamp."""
        result = format_timestamp('invalid-timestamp')
        assert result == 'invalid-timestamp'

    def test_format_empty_timestamp(self):
        """Test formatting an empty timestamp."""
        result = format_timestamp('')
        assert result == ''

    def test_format_none_timestamp(self):
        """Test formatting None timestamp."""
        result = format_timestamp(None)
        assert result == None


class TestSanitizeFilename:
    """Tests for sanitize_filename function."""

    def test_sanitize_basic_filename(self):
        """Test sanitizing a basic filename."""
        result = sanitize_filename('my_file.txt')
        assert result == 'my_file.txt'

    def test_sanitize_with_spaces(self):
        """Test sanitizing filename with spaces."""
        result = sanitize_filename('my file name.txt')
        assert result == 'my_file_name.txt'
        assert ' ' not in result

    def test_sanitize_with_special_chars(self):
        """Test sanitizing filename with special characters."""
        result = sanitize_filename('file/with\\invalid:chars?.txt')
        assert '/' not in result
        assert '\\' not in result
        assert ':' not in result
        assert '?' not in result

    def test_sanitize_multiple_underscores(self):
        """Test handling of multiple underscores."""
        result = sanitize_filename('file___with___many___underscores.txt')
        # The function doesn't collapse underscores, just validates safe chars
        assert result == 'file___with___many___underscores.txt'

    def test_sanitize_leading_trailing_chars(self):
        """Test that valid characters are preserved."""
        result = sanitize_filename('_-file-_.txt')
        # The function doesn't strip leading/trailing chars, just removes invalid ones
        assert result == '_-file-_.txt'

    def test_sanitize_unicode_chars(self):
        """Test sanitizing unicode characters."""
        result = sanitize_filename('file_with_émoji_🎉.txt')
        # Should handle unicode gracefully
        assert result.endswith('.txt')

    def test_sanitize_empty_filename(self):
        """Test sanitizing empty filename."""
        result = sanitize_filename('')
        assert result == ''


class TestPrintBanner:
    """Tests for print_banner function."""

    def test_print_banner(self, capsys):
        """Test printing a banner."""
        print_banner('TEST BANNER')
        captured = capsys.readouterr()
        assert 'TEST BANNER' in captured.out
        assert '=' in captured.out

    def test_print_banner_custom_width(self, capsys):
        """Test printing banner with custom width."""
        print_banner('TEST', width=40)
        captured = capsys.readouterr()
        assert 'TEST' in captured.out
        # Check that line is approximately the right width
        lines = captured.out.split('\n')
        assert any(len(line) >= 35 for line in lines)

    def test_print_banner_empty_title(self, capsys):
        """Test printing banner with empty title."""
        print_banner('')
        captured = capsys.readouterr()
        assert '=' in captured.out


class TestPrintSummaryTable:
    """Tests for print_summary_table function."""

    def test_print_simple_table(self, capsys):
        """Test printing a simple table."""
        headers = ['Name', 'Age', 'City']
        rows = [
            ['Alice', '30', 'New York'],
            ['Bob', '25', 'Los Angeles'],
        ]
        print_summary_table(headers, rows)
        captured = capsys.readouterr()
        
        assert 'Name' in captured.out
        assert 'Age' in captured.out
        assert 'City' in captured.out
        assert 'Alice' in captured.out
        assert 'Bob' in captured.out

    def test_print_empty_table(self, capsys):
        """Test printing an empty table."""
        headers = ['Column1', 'Column2']
        rows = []
        print_summary_table(headers, rows)
        captured = capsys.readouterr()
        
        # Should still print headers
        assert 'Column1' in captured.out
        assert 'Column2' in captured.out

    def test_print_table_with_numbers(self, capsys):
        """Test printing table with numeric values."""
        headers = ['ID', 'Count', 'Percentage']
        rows = [
            [1, 100, '95.5%'],
            [2, 50, '47.2%'],
        ]
        print_summary_table(headers, rows)
        captured = capsys.readouterr()
        
        assert '100' in captured.out
        assert '95.5%' in captured.out

    def test_print_table_with_special_chars(self, capsys):
        """Test printing table with special characters."""
        headers = ['Status', 'Symbol']
        rows = [
            ['Success', '✅'],
            ['Failed', '❌'],
            ['Warning', '⚠️'],
        ]
        print_summary_table(headers, rows)
        captured = capsys.readouterr()
        
        assert 'Success' in captured.out
        assert 'Failed' in captured.out
