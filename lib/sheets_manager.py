"""Google Sheets integration for reading and writing evaluation results."""

import datetime
from typing import Any, Dict, List, Optional

import google.auth
import google.auth.transport.requests
from google.oauth2 import credentials as google_creds
from google.oauth2 import service_account
from googleapiclient.discovery import build

from lib.auth import get_access_token


class GoogleSheetsManager:
    """Manages reading and writing evaluation results to a Google Spreadsheet.

    Supports both service account and gcloud CLI authentication for
    accessing the Google Sheets API.
    """

    def __init__(self, spreadsheet_id: str, credentials_path: Optional[str] = None) -> None:
        """Initialize the Google Sheets manager.

        Args:
            spreadsheet_id: The spreadsheet ID extracted from the Google Sheet
                URL (the part between /d/ and /edit).
            credentials_path: Optional path to a service account JSON key file.
                If None, uses a gcloud access token for authentication.
        """
        if credentials_path:
            creds = service_account.Credentials.from_service_account_file(
                credentials_path,
                scopes=['https://www.googleapis.com/auth/spreadsheets'],
            )
        else:
            token = get_access_token()
            creds = google_creds.Credentials(token=token)

        self.service = build('sheets', 'v4', credentials=creds)
        self.spreadsheet_id = spreadsheet_id

    def read_sheet(self, range_name: str) -> List[List[str]]:
        """Read values from a sheet range.

        Args:
            range_name: The A1 notation range to read (e.g. 'Sheet1!A1:Z100').

        Returns:
            A list of rows, where each row is a list of cell value strings.
            Returns an empty list if the range contains no data.
        """
        result = self.service.spreadsheets().values().get(
            spreadsheetId=self.spreadsheet_id, range=range_name
        ).execute()
        return result.get('values', [])

    def write_rows(self, range_name: str, values: List[List[Any]]) -> None:
        """Write values to a sheet range, overwriting existing data.

        Args:
            range_name: The A1 notation range to write to.
            values: A list of rows, where each row is a list of cell values.
        """
        self.service.spreadsheets().values().update(
            spreadsheetId=self.spreadsheet_id,
            range=range_name,
            valueInputOption='USER_ENTERED',
            body={'values': values},
        ).execute()
        print(f"✅ Wrote {len(values)} row(s) to {range_name}")

    def append_rows(self, range_name: str, values: List[List[Any]]) -> None:
        """Append rows to the end of a sheet range.

        Args:
            range_name: The A1 notation range to append to (e.g. 'Sheet1!A:Z').
            values: A list of rows to append.
        """
        self.service.spreadsheets().values().append(
            spreadsheetId=self.spreadsheet_id,
            range=range_name,
            valueInputOption='USER_ENTERED',
            insertDataOption='INSERT_ROWS',
            body={'values': values},
        ).execute()
        print(f"✅ Appended {len(values)} row(s) to {range_name}")

    def get_test_case_row_map(self, sheet_name: str = 'Golden_Test_Cases') -> Dict[str, int]:
        """Build a mapping of test case names to their row numbers.

        Reads column B (Name) from the specified sheet and returns a dict
        mapping each test case name to its 1-indexed row number.

        Args:
            sheet_name: Name of the sheet tab to read from.

        Returns:
            A dict mapping test_case_name -> row_number (1-indexed).
        """
        rows = self.read_sheet(f'{sheet_name}!B:B')
        row_map = {}
        for i, row in enumerate(rows, 1):
            if row and row[0].strip():
                row_map[row[0].strip()] = i
        return row_map

    def update_master_sheet_from_results(
        self, results_data: Dict[str, Any], sheet_name: str = 'Golden_Test_Cases'
    ) -> None:
        """Update the master Golden_Test_Cases sheet with evaluation results.

        For each result, finds the matching row by evaluation_display_name
        and updates columns J-M with run date, status, and notes.

        Args:
            results_data: The results data dict (output of
                EvalResultsDownloader.download_run_results).
            sheet_name: Name of the master sheet tab.
        """
        row_map = self.get_test_case_row_map(sheet_name)
        metadata = results_data.get('metadata', {})

        # Format start_time as YYYY-MM-DD
        start_time = metadata.get('start_time', '')
        try:
            dt = datetime.datetime.fromisoformat(start_time)
            run_date = dt.strftime('%Y-%m-%d')
        except (ValueError, TypeError):
            run_date = start_time[:10] if len(start_time) >= 10 else start_time

        updated = 0
        not_found = 0

        for result in results_data.get('results', []):
            display_name = result.get('evaluation_display_name', '')
            row = row_map.get(display_name)

            if row is None:
                print(f"⚠️  Test case not found in sheet: {display_name}")
                not_found += 1
                continue

            # Determine status emoji
            status = result.get('status', '').upper()
            if status in ('PASSED', 'PASS', 'SUCCESS', 'SUCCEEDED'):
                status_emoji = '\u2705'
            elif status in ('FAILED', 'FAIL', 'FAILURE'):
                status_emoji = '\u274C'
            else:
                status_emoji = '\U0001F504'

            # Build row update: J=Last Run Date, K=Status, L=Pass Rate, M=Notes
            row_values = [
                run_date,
                status_emoji,
                '',  # Pass Rate - leave unchanged (requires history)
                'Auto-updated by eval_results_downloader',
            ]

            try:
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f'{sheet_name}!J{row}:M{row}',
                    valueInputOption='USER_ENTERED',
                    body={'values': [row_values]},
                ).execute()
                updated += 1
            except Exception as e:
                print(f"⚠️  Failed to update row {row} for '{display_name}': {e}")

        print(f"\n✅ Updated {updated} row(s) in {sheet_name}")
        if not_found:
            print(f"⚠️  {not_found} test case(s) not found in sheet")

    def append_run_results(
        self, results_data: Dict[str, Any], sheet_name: str = 'Run_Results'
    ) -> None:
        """Append detailed per-test-case results to the Run_Results tab.

        Reads the master sheet to look up test_case_id and component by name,
        then builds a row for each result and appends them all at once.

        Args:
            results_data: The results data dict (output of
                EvalResultsDownloader.download_run_results).
            sheet_name: Name of the run results sheet tab.
        """
        metadata = results_data.get('metadata', {})
        run_id = metadata.get('run_id', '')
        run_timestamp = metadata.get('start_time', '')

        # Read master sheet to look up test_case_id (col A) and component (col C) by name (col B)
        master_rows = self.read_sheet('Golden_Test_Cases!A:C')
        master_lookup = {}
        for row in master_rows[1:]:  # Skip header
            if len(row) >= 2:
                name = row[1].strip() if len(row) > 1 else ''
                test_case_id = row[0].strip() if len(row) > 0 else ''
                component = row[2].strip() if len(row) > 2 else ''
                if name:
                    master_lookup[name] = {
                        'test_case_id': test_case_id,
                        'component': component,
                    }

        rows_to_append = []
        download_timestamp = datetime.datetime.now().isoformat()

        for result in results_data.get('results', []):
            display_name = result.get('evaluation_display_name', '')
            master_info = master_lookup.get(display_name, {})

            status = result.get('status', '')
            expected = result.get('expected', {})
            actual = result.get('actual', {})

            # Extract tool names
            expected_tool = ''
            if isinstance(expected, dict):
                expected_tool = expected.get('tool', expected.get('toolName', ''))
                if isinstance(expected_tool, (dict, list)):
                    expected_tool = str(expected_tool)

            actual_tool = ''
            if isinstance(actual, dict):
                actual_tool = actual.get('tool', actual.get('toolName', ''))
                if isinstance(actual_tool, (dict, list)):
                    actual_tool = str(actual_tool)

            # Determine tool match
            if expected_tool and actual_tool:
                tool_match = '\u2705' if expected_tool == actual_tool else '\u274C'
            else:
                tool_match = ''

            # Conversation / turn count
            conversation = result.get('conversation', [])
            turn_count = str(len(conversation)) if isinstance(conversation, list) else '0'

            # Agent response summary (truncated)
            agent_summary = ''
            if isinstance(actual, dict):
                agent_summary = actual.get('response', actual.get('agentResponse', ''))
                if isinstance(agent_summary, (dict, list)):
                    agent_summary = str(agent_summary)
                agent_summary = agent_summary[:200] if agent_summary else ''

            # Failure reason
            failure_reason = ''
            if isinstance(actual, dict):
                failure_reason = actual.get('failureReason', actual.get('error', ''))
                if isinstance(failure_reason, (dict, list)):
                    failure_reason = str(failure_reason)

            # Execution time
            metrics = result.get('metrics', {})
            exec_time = ''
            if isinstance(metrics, dict):
                exec_time = str(metrics.get('executionTimeMs', metrics.get('latencyMs', '')))

            rows_to_append.append([
                run_id,
                run_timestamp,
                display_name,
                master_info.get('test_case_id', ''),
                master_info.get('component', ''),
                status,
                expected_tool,
                actual_tool,
                tool_match,
                turn_count,
                agent_summary,
                failure_reason,
                exec_time,
                download_timestamp,
            ])

        if rows_to_append:
            self.append_rows(f'{sheet_name}!A:N', rows_to_append)
            print(f"✅ Appended {len(rows_to_append)} result rows to {sheet_name}")
        else:
            print("⚠️  No results to append")

    def ensure_run_results_headers(self, sheet_name: str = 'Run_Results') -> None:
        """Ensure the Run_Results tab has a header row.

        Reads row 1 of the tab. If it is empty, writes the standard
        header row.

        Args:
            sheet_name: Name of the run results sheet tab.
        """
        headers = [
            'Run ID',
            'Run Timestamp',
            'Test Case Name',
            'Test Case ID',
            'Component',
            'Status',
            'Expected Tool',
            'Actual Tool',
            'Tool Match',
            'Turn Count',
            'Agent Response Summary',
            'Failure Reason',
            'Execution Time (ms)',
            'Downloaded At',
        ]

        existing = self.read_sheet(f'{sheet_name}!A1:N1')
        if not existing or not existing[0]:
            self.write_rows(f'{sheet_name}!A1:N1', [headers])
            print(f"✅ Created headers in {sheet_name}")
        else:
            print(f"✓ Headers already exist in {sheet_name}")
