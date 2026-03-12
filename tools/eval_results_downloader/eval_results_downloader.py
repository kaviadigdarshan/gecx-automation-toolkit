#!/usr/bin/env python3
"""
GECX Evaluation Results Downloader

Downloads, inspects, and compares evaluation run results from GCP GECX.

Usage:
    # List recent evaluation runs
    python3 eval_results_downloader.py list-runs --project PROJECT --location LOC --app APP

    # Download results from a specific run
    python3 eval_results_downloader.py download --project PROJECT --location LOC --app APP --run RUN_NAME

    # Download latest completed run
    python3 eval_results_downloader.py download --project PROJECT --location LOC --app APP --latest

    # Compare two runs
    python3 eval_results_downloader.py compare --file-a results_a.json --file-b results_b.json
"""

import argparse
import csv
import io
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add project root to path so we can import from lib/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from lib.gecx_client import GECXClient
from lib.gcs_manager import GCSManager
from lib.sheets_manager import GoogleSheetsManager
from lib.utils import (
    build_parent,
    format_size,
    format_timestamp,
    print_banner,
    print_summary_table,
)


class EvalResultsDownloader:
    """Downloads and analyzes GECX evaluation run results."""

    def __init__(self, client: GECXClient) -> None:
        """Initialize the results downloader.

        Args:
            client: An authenticated GECXClient instance.
        """
        self.client = client

    def list_runs(self, project: str, location: str, app: str,
                  limit: int = 20, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """List recent evaluation runs for an app.

        Fetches all evaluation runs, optionally filters by status, sorts by
        creation time (newest first), and prints a formatted table.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.
            limit: Maximum number of runs to return.
            status_filter: Optional state value to filter by (e.g. 'SUCCEEDED').

        Returns:
            A list of evaluation run dicts, sorted newest first and truncated
            to the specified limit.
        """
        print(f"Fetching evaluation runs for {project}/{location}/{app}...")
        runs = self.client.list_evaluation_runs(project, location, app)

        if status_filter:
            runs = [r for r in runs if r.get('state') == status_filter]

        # Sort by createTime descending
        runs.sort(key=lambda r: r.get('createTime', ''), reverse=True)
        runs = runs[:limit]

        if not runs:
            print("No evaluation runs found.")
            return []

        print(f"\nFound {len(runs)} run(s):\n")

        headers = ['#', 'Run ID', 'Status', 'Created', 'Test Cases', 'Pass Rate']
        rows = []
        for i, run in enumerate(runs, 1):
            run_id = run['name'].split('/')[-1] if '/' in run.get('name', '') else run.get('name', 'N/A')
            state = run.get('state', 'UNKNOWN')
            created = format_timestamp(run.get('createTime', ''))
            metrics = run.get('metrics', {})
            total = metrics.get('totalTestCases', metrics.get('testCaseCount', 'N/A'))
            pass_rate = metrics.get('passRate', None)
            pass_rate_str = f"{pass_rate:.1%}" if pass_rate is not None else 'N/A'

            rows.append([i, run_id, state, created, total, pass_rate_str])

        print_summary_table(headers, rows)
        return runs

    def get_run_detail(self, run_name: str) -> Dict[str, Any]:
        """Get and display detailed information about a specific evaluation run.

        Args:
            run_name: Full resource name of the evaluation run.

        Returns:
            The evaluation run resource dict.
        """
        run = self.client.get_evaluation_run(run_name)

        print_banner("EVALUATION RUN DETAILS")
        print(f"  Name:     {run.get('name', 'N/A')}")
        print(f"  State:    {run.get('state', 'UNKNOWN')}")
        print(f"  Created:  {format_timestamp(run.get('createTime', ''))}")

        if 'endTime' in run:
            print(f"  Ended:    {format_timestamp(run['endTime'])}")

        metrics = run.get('metrics', {})
        if metrics:
            print(f"\n  Metrics:")
            for key, value in metrics.items():
                print(f"    {key}: {value}")

        print()
        return run

    def download_run_results(self, project: str, location: str, app: str,
                             run_name: str,
                             include_conversations: bool = False) -> Dict[str, Any]:
        """Download all evaluation results for a given run.

        This is the main method. It fetches the run metadata, iterates over
        all evaluations in the app, collects per-test-case results, and
        aggregates them into a structured output.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.
            run_name: Full resource name of the evaluation run.
            include_conversations: Whether to include conversation turns
                in the output.

        Returns:
            A structured dict with metadata, summary, and per-result details.
        """
        print_banner("DOWNLOADING EVALUATION RESULTS")

        # 1. Fetch the evaluation run
        print(f"Fetching evaluation run: {run_name}")
        run = self.client.get_evaluation_run(run_name)
        run_id = run['name'].split('/')[-1] if '/' in run.get('name', '') else run.get('name', '')
        run_state = run.get('state', 'UNKNOWN')
        print(f"  Status: {run_state}")
        print(f"  Created: {format_timestamp(run.get('createTime', ''))}")
        if 'endTime' in run:
            print(f"  Ended: {format_timestamp(run['endTime'])}")

        # 2. Fetch all evaluations in the app
        print(f"\nFetching evaluations for {project}/{location}/{app}...")
        evaluations = self.client.list_evaluations(project, location, app)
        print(f"Found {len(evaluations)} evaluations")

        # 3. Collect results for each evaluation
        all_results = []
        total_passed = 0
        total_failed = 0

        for i, evaluation in enumerate(evaluations, 1):
            eval_name = evaluation.get('name', '')
            eval_display = evaluation.get('displayName', eval_name)
            print(f"\nFetching results for evaluation {i}/{len(evaluations)}: {eval_display}")

            try:
                results = self.client.list_evaluation_results(eval_name)
            except Exception as e:
                print(f"  ⚠️  Failed to fetch results: {e}")
                continue

            if not results:
                print(f"  No results found")
                continue

            print(f"  Found {len(results)} result(s)")

            for result in results:
                status = result.get('status', result.get('state', 'UNKNOWN'))
                is_passed = status.upper() in ('PASSED', 'PASS', 'SUCCESS', 'SUCCEEDED')

                if is_passed:
                    total_passed += 1
                else:
                    total_failed += 1

                result_entry = {
                    'evaluation_name': eval_name,
                    'evaluation_display_name': eval_display,
                    'status': status,
                    'metrics': result.get('metrics', {}),
                    'expected': result.get('expected', result.get('expectedBehavior', {})),
                    'actual': result.get('actual', result.get('actualBehavior', {})),
                }

                if include_conversations:
                    result_entry['conversation'] = result.get('conversation',
                                                              result.get('conversationTurns', []))

                all_results.append(result_entry)

        # 4. Build summary
        total = total_passed + total_failed
        pass_rate = (total_passed / total * 100) if total > 0 else 0.0

        output = {
            'metadata': {
                'project': project,
                'location': location,
                'app': app,
                'run_id': run_id,
                'run_name': run_name,
                'run_status': run_state,
                'start_time': run.get('createTime', ''),
                'end_time': run.get('endTime', ''),
                'download_timestamp': datetime.now().isoformat(),
            },
            'summary': {
                'total_test_cases': total,
                'passed': total_passed,
                'failed': total_failed,
                'pass_rate': pass_rate,
            },
            'results': all_results,
        }

        # 5. Print summary
        print_banner("RESULTS SUMMARY")
        print(f"  Total test cases: {total}")
        print(f"  ✅ Passed: {total_passed}")
        print(f"  ❌ Failed: {total_failed}")
        print(f"  Pass rate: {pass_rate:.1f}%")
        print()

        return output

    def get_latest_completed_run(self, project: str, location: str,
                                  app: str) -> Optional[Dict[str, Any]]:
        """Get the most recent completed evaluation run.

        Looks for runs with state 'SUCCEEDED' or 'COMPLETED'.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            The most recent completed run dict, or None if none found.
        """
        runs = self.client.list_evaluation_runs(project, location, app)
        completed = [
            r for r in runs
            if r.get('state') in ('SUCCEEDED', 'COMPLETED')
        ]
        completed.sort(key=lambda r: r.get('createTime', ''), reverse=True)
        return completed[0] if completed else None

    def compare_runs(self, results_a: Dict[str, Any],
                     results_b: Dict[str, Any]) -> Dict[str, Any]:
        """Compare two evaluation result sets and identify changes.

        Detects regressions (pass->fail), improvements (fail->pass),
        unchanged results, and evaluations added or removed between runs.

        Args:
            results_a: First result set (output of download_run_results).
            results_b: Second result set (output of download_run_results).

        Returns:
            A comparison dict with regressions, improvements, unchanged,
            added_in_b, and removed_in_b lists.
        """
        # Build lookup: evaluation_display_name -> status
        def _build_status_map(results: Dict[str, Any]) -> Dict[str, str]:
            status_map = {}
            for r in results.get('results', []):
                name = r.get('evaluation_display_name', r.get('evaluation_name', ''))
                status_map[name] = r.get('status', 'UNKNOWN')
            return status_map

        map_a = _build_status_map(results_a)
        map_b = _build_status_map(results_b)

        all_names = set(map_a.keys()) | set(map_b.keys())
        only_a = set(map_a.keys()) - set(map_b.keys())
        only_b = set(map_b.keys()) - set(map_a.keys())
        common = set(map_a.keys()) & set(map_b.keys())

        regressions = []
        improvements = []
        unchanged = []

        for name in sorted(common):
            status_a = map_a[name].upper()
            status_b = map_b[name].upper()

            passed_states = {'PASSED', 'PASS', 'SUCCESS', 'SUCCEEDED'}
            a_passed = status_a in passed_states
            b_passed = status_b in passed_states

            if a_passed and not b_passed:
                regressions.append({'name': name, 'was': map_a[name], 'now': map_b[name]})
            elif not a_passed and b_passed:
                improvements.append({'name': name, 'was': map_a[name], 'now': map_b[name]})
            else:
                unchanged.append({'name': name, 'status': map_b[name]})

        meta_a = results_a.get('metadata', {})
        meta_b = results_b.get('metadata', {})
        summary_a = results_a.get('summary', {})
        summary_b = results_b.get('summary', {})

        comparison = {
            'run_a': {
                'id': meta_a.get('run_id', 'N/A'),
                'status': meta_a.get('run_status', 'N/A'),
                'pass_rate': summary_a.get('pass_rate', 0),
            },
            'run_b': {
                'id': meta_b.get('run_id', 'N/A'),
                'status': meta_b.get('run_status', 'N/A'),
                'pass_rate': summary_b.get('pass_rate', 0),
            },
            'regressions': regressions,
            'improvements': improvements,
            'unchanged': unchanged,
            'added_in_b': sorted(only_b),
            'removed_in_b': sorted(only_a),
        }

        # Print comparison
        print_banner("RUN COMPARISON")
        print(f"  Run A: {comparison['run_a']['id']}  (pass rate: {comparison['run_a']['pass_rate']:.1f}%)")
        print(f"  Run B: {comparison['run_b']['id']}  (pass rate: {comparison['run_b']['pass_rate']:.1f}%)")
        print()

        if regressions:
            print(f"  ❌ Regressions ({len(regressions)}):")
            headers = ['Evaluation', 'Was', 'Now']
            rows = [[r['name'], r['was'], r['now']] for r in regressions]
            print_summary_table(headers, rows)
            print()

        if improvements:
            print(f"  ✅ Improvements ({len(improvements)}):")
            headers = ['Evaluation', 'Was', 'Now']
            rows = [[r['name'], r['was'], r['now']] for r in improvements]
            print_summary_table(headers, rows)
            print()

        print(f"  ➖ Unchanged: {len(unchanged)}")

        if comparison['added_in_b']:
            print(f"\n  ➕ Added in Run B ({len(comparison['added_in_b'])}):")
            for name in comparison['added_in_b']:
                print(f"      - {name}")

        if comparison['removed_in_b']:
            print(f"\n  ➖ Removed in Run B ({len(comparison['removed_in_b'])}):")
            for name in comparison['removed_in_b']:
                print(f"      - {name}")

        print()
        return comparison


def save_as_json(data: Dict[str, Any], output_path: str) -> None:
    """Save results data to a JSON file.

    Creates parent directories if they don't exist. Writes with
    indent=2 and UTF-8 encoding.

    Args:
        data: The results data dict to save.
        output_path: Destination file path.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    size = format_size(path.stat().st_size)
    print(f"✅ Results saved to {path.absolute()}")
    print(f"   Size: {size}")


def save_as_csv(data: Dict[str, Any], output_path: str) -> None:
    """Save results data to a CSV file.

    Flattens each result into a row with columns: evaluation_name,
    evaluation_display_name, status, turn_count, expected_tool,
    actual_tool, metrics_summary. Complex nested fields are
    JSON-serialized.

    Args:
        data: The results data dict (output of download_run_results).
        output_path: Destination CSV file path.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        'evaluation_name',
        'evaluation_display_name',
        'status',
        'turn_count',
        'expected_tool',
        'actual_tool',
        'metrics_summary',
    ]

    rows = []
    for result in data.get('results', []):
        expected = result.get('expected', {})
        actual = result.get('actual', {})
        conversation = result.get('conversation', [])

        # Extract tool references, JSON-serialize if complex
        expected_tool = expected.get('tool', expected.get('toolName', ''))
        if isinstance(expected_tool, (dict, list)):
            expected_tool = json.dumps(expected_tool, ensure_ascii=False)

        actual_tool = actual.get('tool', actual.get('toolName', ''))
        if isinstance(actual_tool, (dict, list)):
            actual_tool = json.dumps(actual_tool, ensure_ascii=False)

        metrics = result.get('metrics', {})
        metrics_summary = json.dumps(metrics, ensure_ascii=False) if metrics else ''

        rows.append({
            'evaluation_name': result.get('evaluation_name', ''),
            'evaluation_display_name': result.get('evaluation_display_name', ''),
            'status': result.get('status', ''),
            'turn_count': len(conversation) if isinstance(conversation, list) else 0,
            'expected_tool': expected_tool,
            'actual_tool': actual_tool,
            'metrics_summary': metrics_summary,
        })

    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"✅ Results saved to {path.absolute()}")
    print(f"   Rows: {len(rows)}")


def upload_to_gcs(data: Dict[str, Any], gcs_manager: GCSManager,
                  app_id: str, run_id: str) -> None:
    """Upload results data to Google Cloud Storage.

    Uploads to the path eval-results/{app_id}/{run_id}_{timestamp}.json.

    Args:
        data: The results data dict to upload.
        gcs_manager: An initialized GCSManager instance.
        app_id: The GECX application ID.
        run_id: The evaluation run ID.
    """
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{run_id}_{timestamp}.json"
    blob_name = GCSManager.get_gcs_path(f"eval-results/{app_id}", filename)

    blob = gcs_manager.bucket.blob(blob_name)
    blob.upload_from_string(
        json.dumps(data, indent=2, ensure_ascii=False),
        content_type='application/json',
    )

    gs_uri = f"gs://{gcs_manager.bucket.name}/{blob_name}"
    print(f"✅ Results uploaded to GCS")
    print(f"   URI: {gs_uri}")


def main():
    """CLI entry point for the evaluation results downloader."""
    parser = argparse.ArgumentParser(
        description='Download GECX Evaluation Execution Results',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # List recent runs
  python3 eval_results_downloader.py list-runs --project P --location L --app A

  # Download latest results
  python3 eval_results_downloader.py download-latest --project P --location L --app A

  # Download specific run as CSV
  python3 eval_results_downloader.py download-results --project P --location L --app A \\
    --run-id RUN_ID --format csv --output results.csv

  # Compare two runs
  python3 eval_results_downloader.py compare-runs --project P --location L --app A \\
    --run-id-1 RUN_A --run-id-2 RUN_B

  # Download and update Google Sheet
  python3 eval_results_downloader.py download-latest \\
    --project P --location L --app A \\
    --spreadsheet-id 1_ZWzJcB7_VUbxvll7dTcGs1yWyNwAgYKgypVDDmlXj4 \\
    --output results.json

  # Download specific run and push to sheet + JSON
  python3 eval_results_downloader.py download-results \\
    --project P --location L --app A --run-id RUN_ID \\
    --spreadsheet-id 1_ZWzJcB7_VUbxvll7dTcGs1yWyNwAgYKgypVDDmlXj4 \\
    --format json --output results.json
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Command to execute')

    # list-runs command
    list_parser = subparsers.add_parser('list-runs', help='List recent evaluation runs')
    list_parser.add_argument('--project', required=True, help='GCP Project ID')
    list_parser.add_argument('--location', required=True, help='GCP Location')
    list_parser.add_argument('--app', required=True, help='App ID')
    list_parser.add_argument('--limit', type=int, default=20, help='Max runs to display (default: 20)')
    list_parser.add_argument('--status', choices=['COMPLETED', 'RUNNING', 'FAILED'],
                             help='Filter by run status')
    list_parser.add_argument('--credentials', help='Path to service account JSON key file')

    # get-run command
    get_parser = subparsers.add_parser('get-run', help='Get details for a specific evaluation run')
    get_parser.add_argument('--project', required=True, help='GCP Project ID')
    get_parser.add_argument('--location', required=True, help='GCP Location')
    get_parser.add_argument('--app', required=True, help='App ID')
    get_parser.add_argument('--run-id', required=True, help='Evaluation run ID')
    get_parser.add_argument('--credentials', help='Path to service account JSON key file')

    # download-results command
    dl_parser = subparsers.add_parser('download-results', help='Download results for a specific run')
    dl_parser.add_argument('--project', required=True, help='GCP Project ID')
    dl_parser.add_argument('--location', required=True, help='GCP Location')
    dl_parser.add_argument('--app', required=True, help='App ID')
    dl_parser.add_argument('--run-id', required=True, help='Evaluation run ID')
    dl_parser.add_argument('--format', choices=['json', 'csv'], default='json',
                           help='Output format (default: json)')
    dl_parser.add_argument('--output', help='Output file path (default: results_{run_id}.{format})')
    dl_parser.add_argument('--bucket', help='GCS bucket for uploading results')
    dl_parser.add_argument('--include-conversations', action='store_true',
                           help='Include conversation turns in output')
    dl_parser.add_argument('--spreadsheet-id', help='Google Sheet ID (part between /d/ and /edit in URL)')
    dl_parser.add_argument('--sheet-name', default='Golden_Test_Cases',
                           help='Master sheet tab name (default: Golden_Test_Cases)')
    dl_parser.add_argument('--run-results-tab', default='Run_Results',
                           help='Run results tab name (default: Run_Results)')
    dl_parser.add_argument('--credentials', help='Path to service account JSON key file')

    # download-latest command
    latest_parser = subparsers.add_parser('download-latest', help='Download results from the latest completed run')
    latest_parser.add_argument('--project', required=True, help='GCP Project ID')
    latest_parser.add_argument('--location', required=True, help='GCP Location')
    latest_parser.add_argument('--app', required=True, help='App ID')
    latest_parser.add_argument('--format', choices=['json', 'csv'], default='json',
                               help='Output format (default: json)')
    latest_parser.add_argument('--output', help='Output file path (default: results_{run_id}.{format})')
    latest_parser.add_argument('--bucket', help='GCS bucket for uploading results')
    latest_parser.add_argument('--include-conversations', action='store_true',
                               help='Include conversation turns in output')
    latest_parser.add_argument('--spreadsheet-id', help='Google Sheet ID (part between /d/ and /edit in URL)')
    latest_parser.add_argument('--sheet-name', default='Golden_Test_Cases',
                               help='Master sheet tab name (default: Golden_Test_Cases)')
    latest_parser.add_argument('--run-results-tab', default='Run_Results',
                               help='Run results tab name (default: Run_Results)')
    latest_parser.add_argument('--credentials', help='Path to service account JSON key file')

    # compare-runs command
    cmp_parser = subparsers.add_parser('compare-runs', help='Compare results between two evaluation runs')
    cmp_parser.add_argument('--project', required=True, help='GCP Project ID')
    cmp_parser.add_argument('--location', required=True, help='GCP Location')
    cmp_parser.add_argument('--app', required=True, help='App ID')
    cmp_parser.add_argument('--run-id-1', required=True, help='First evaluation run ID')
    cmp_parser.add_argument('--run-id-2', required=True, help='Second evaluation run ID')
    cmp_parser.add_argument('--output', help='Save comparison to JSON file')
    cmp_parser.add_argument('--credentials', help='Path to service account JSON key file')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    try:
        if args.command == 'list-runs':
            client = GECXClient(credentials_path=args.credentials)
            downloader = EvalResultsDownloader(client)
            downloader.list_runs(
                project=args.project,
                location=args.location,
                app=args.app,
                limit=args.limit,
                status_filter=args.status,
            )

        elif args.command == 'get-run':
            client = GECXClient(credentials_path=args.credentials)
            downloader = EvalResultsDownloader(client)
            run_name = build_parent(args.project, args.location, args.app) + f"/evaluationRuns/{args.run_id}"
            downloader.get_run_detail(run_name)

        elif args.command == 'download-results':
            client = GECXClient(credentials_path=args.credentials)
            downloader = EvalResultsDownloader(client)

            run_name = build_parent(args.project, args.location, args.app) + f"/evaluationRuns/{args.run_id}"

            results = downloader.download_run_results(
                project=args.project,
                location=args.location,
                app=args.app,
                run_name=run_name,
                include_conversations=args.include_conversations,
            )

            # Determine output path
            output_path = args.output or f"results_{args.run_id}.{args.format}"

            # Save in requested format
            if args.format == 'csv':
                save_as_csv(results, output_path)
            else:
                save_as_json(results, output_path)

            # Upload to GCS if requested
            if args.bucket:
                gcs = GCSManager(args.bucket, args.credentials)
                upload_to_gcs(results, gcs, args.app, args.run_id)

            # Update Google Sheet if requested
            if args.spreadsheet_id:
                print('\nUpdating Google Sheet...')
                sheets = GoogleSheetsManager(
                    spreadsheet_id=args.spreadsheet_id,
                    credentials_path=args.credentials,
                )

                # Ensure Run_Results tab has headers
                try:
                    sheets.ensure_run_results_headers(args.run_results_tab)
                except Exception as e:
                    print(f'Note: Could not check Run_Results headers: {e}')
                    print('Make sure the Run_Results tab exists in your sheet.')

                # Update master sheet (Last Run Date, Status, Notes)
                print(f'Updating master sheet ({args.sheet_name})...')
                sheets.update_master_sheet_from_results(
                    results, sheet_name=args.sheet_name)

                # Append detailed results to Run_Results tab
                print(f'Appending results to {args.run_results_tab}...')
                sheets.append_run_results(
                    results, sheet_name=args.run_results_tab)

                print('\u2705 Google Sheet updated successfully!')

        elif args.command == 'download-latest':
            client = GECXClient(credentials_path=args.credentials)
            downloader = EvalResultsDownloader(client)

            print("Looking for latest completed run...")
            run = downloader.get_latest_completed_run(args.project, args.location, args.app)
            if not run:
                print("❌ No completed evaluation runs found.")
                sys.exit(1)

            run_name = run['name']
            run_id = run_name.split('/')[-1]
            print(f"Found: {run_name}")

            results = downloader.download_run_results(
                project=args.project,
                location=args.location,
                app=args.app,
                run_name=run_name,
                include_conversations=args.include_conversations,
            )

            # Determine output path
            output_path = args.output or f"results_{run_id}.{args.format}"

            # Save in requested format
            if args.format == 'csv':
                save_as_csv(results, output_path)
            else:
                save_as_json(results, output_path)

            # Upload to GCS if requested
            if args.bucket:
                gcs = GCSManager(args.bucket, args.credentials)
                upload_to_gcs(results, gcs, args.app, run_id)

            # Update Google Sheet if requested
            if args.spreadsheet_id:
                print('\nUpdating Google Sheet...')
                sheets = GoogleSheetsManager(
                    spreadsheet_id=args.spreadsheet_id,
                    credentials_path=args.credentials,
                )

                # Ensure Run_Results tab has headers
                try:
                    sheets.ensure_run_results_headers(args.run_results_tab)
                except Exception as e:
                    print(f'Note: Could not check Run_Results headers: {e}')
                    print('Make sure the Run_Results tab exists in your sheet.')

                # Update master sheet (Last Run Date, Status, Notes)
                print(f'Updating master sheet ({args.sheet_name})...')
                sheets.update_master_sheet_from_results(
                    results, sheet_name=args.sheet_name)

                # Append detailed results to Run_Results tab
                print(f'Appending results to {args.run_results_tab}...')
                sheets.append_run_results(
                    results, sheet_name=args.run_results_tab)

                print('\u2705 Google Sheet updated successfully!')

        elif args.command == 'compare-runs':
            client = GECXClient(credentials_path=args.credentials)
            downloader = EvalResultsDownloader(client)

            parent = build_parent(args.project, args.location, args.app)
            run_name_1 = f"{parent}/evaluationRuns/{args.run_id_1}"
            run_name_2 = f"{parent}/evaluationRuns/{args.run_id_2}"

            print(f"Downloading results for run 1: {args.run_id_1}")
            results_a = downloader.download_run_results(
                project=args.project,
                location=args.location,
                app=args.app,
                run_name=run_name_1,
            )

            print(f"\nDownloading results for run 2: {args.run_id_2}")
            results_b = downloader.download_run_results(
                project=args.project,
                location=args.location,
                app=args.app,
                run_name=run_name_2,
            )

            comparison = downloader.compare_runs(results_a, results_b)

            if args.output:
                save_as_json(comparison, args.output)

    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
