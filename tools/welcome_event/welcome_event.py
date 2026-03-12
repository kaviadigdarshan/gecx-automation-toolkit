#!/usr/bin/env python3
"""
Welcome Event Integrator for GECX Golden Test Cases

Prepends a standard 6-step welcome event turn to golden test cases that
don't already have one. Supports single files, export bundles, and
batch directory processing.

Usage:
    # Process a single file
    python3 welcome_event.py process --input test_case.json --output test_case_with_welcome.json

    # Process all JSON files in a directory
    python3 welcome_event.py batch --input-dir exports/ --output-dir modified/

    # Dry run (preview changes without writing)
    python3 welcome_event.py process --input test_case.json --dry-run

    # Use custom tool resource name
    python3 welcome_event.py process --input test_case.json --output out.json \\
        --tool-name projects/P/locations/L/apps/A/tools/T
"""

import argparse
import copy
import glob
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure UTF-8 output on Windows
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr.encoding != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# Add project root to path so we can import from lib/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from lib.utils import build_parent, print_banner

logger = logging.getLogger(__name__)

# Default tool resource name from the spec
DEFAULT_TOOL_RESOURCE_NAME = (
    "projects/gcp-wow-food-wlx-cx-test/locations/us/apps/"
    "36a23a53-bc35-4c52-aa0f-90975fd12bf4/tools/"
    "c5fd16ff-061b-4817-9665-9d05a3f5f110"
)

# Placeholder used in the template; replaced at runtime with the actual tool name
PLACEHOLDER_TOOL_RESOURCE_NAME = "PLACEHOLDER_TOOL_RESOURCE_NAME"

# The default welcome greeting text (HTML version for custom_output)
_WELCOME_TEXT_HTML = (
    "Hi! \U0001F44B I'm Olive, your Woolworths digital assistant."
    "<br/><br/>I can help with orders, products or store info."
    " If you need more support, I can connect you with a team member."
    "<br/><br/>What can I help you with?"
)

# The default welcome greeting text (plain version for agentResponse)
_WELCOME_TEXT_PLAIN = (
    "Hi! \U0001F44B I'm Olive, your Woolworths digital assistant."
    "\n\nI can help with orders, products or store info."
    " If you need more support, I can connect you with a team member."
    "\n\nWhat can I help you with?"
)

# Rich response suggestions
_SUGGESTIONS_PAYLOAD = {
    'richResponses': [{
        'suggestions': {'suggestions': [
            {'title': 'Problem with recent order'},
            {'title': 'Track my order'},
            {'title': 'Explore specials'},
            {'title': 'Find a product'},
        ]},
        'message': 'suggestions',
        'channel': 'web',
    }]
}

# Complete 6-step welcome event turn template
WELCOME_EVENT_TURN = [
    # Step 1 - userInput: welcome event
    {
        'userInput': {
            'event': {'event': 'welcome'}
        }
    },
    # Step 2 - expectation: toolCall
    {
        'expectation': {
            'toolCall': {
                'id': 'adk-c8ce7d35-8ef0-4563-96a3-27d801f9f25a',
                'tool': PLACEHOLDER_TOOL_RESOURCE_NAME,
                'args': {},
                'displayName': 'welcome_message',
            }
        }
    },
    # Step 3 - expectation: updatedVariables (text + payload)
    {
        'expectation': {
            'updatedVariables': {
                'custom_output': {
                    'text': [_WELCOME_TEXT_HTML],
                    'payload': copy.deepcopy(_SUGGESTIONS_PAYLOAD),
                }
            }
        }
    },
    # Step 4 - expectation: toolResponse
    {
        'expectation': {
            'toolResponse': {
                'id': 'adk-c8ce7d35-8ef0-4563-96a3-27d801f9f25a',
                'tool': PLACEHOLDER_TOOL_RESOURCE_NAME,
                'response': {'result': [_WELCOME_TEXT_HTML]},
                'displayName': 'welcome_message',
            }
        }
    },
    # Step 5 - expectation: updatedVariables (payload only, no text)
    {
        'expectation': {
            'updatedVariables': {
                'custom_output': {
                    'payload': copy.deepcopy(_SUGGESTIONS_PAYLOAD),
                }
            }
        }
    },
    # Step 6 - expectation: agentResponse
    {
        'expectation': {
            'agentResponse': {
                'role': 'Root agent',
                'chunks': [{'text': _WELCOME_TEXT_PLAIN}],
            }
        }
    },
]


class WelcomeEventIntegrator:
    """Prepends a standard welcome event turn to GECX golden test cases.

    The welcome event is a 6-step turn that simulates a user triggering
    the 'welcome' event and the agent responding with a greeting, tool
    call, and rich suggestions.
    """

    def __init__(
        self,
        tool_resource_name: str,
        welcome_text: Optional[str] = None,
        agent_role: str = 'Root agent',
    ) -> None:
        """Initialize the welcome event integrator.

        Args:
            tool_resource_name: Full resource name of the welcome_message
                tool (projects/{p}/locations/{l}/apps/{a}/tools/{t}).
            welcome_text: Optional custom greeting text to replace the
                default Olive greeting. If provided, replaces text in
                steps 3, 4, and 6.
            agent_role: The agent role for step 6 (default: 'Root agent').
        """
        self.tool_resource_name = tool_resource_name
        self.agent_role = agent_role

        # Deep-copy the template and inject the actual tool name
        self._welcome_turn = copy.deepcopy(WELCOME_EVENT_TURN)
        for step in self._welcome_turn:
            self._replace_placeholder(step, tool_resource_name)

        # Replace welcome text if custom text provided
        if welcome_text:
            self._replace_welcome_text(welcome_text)

        # Set agent role in step 6
        self._welcome_turn[5]['expectation']['agentResponse']['role'] = agent_role

        # Counters
        self.processed = 0
        self.modified = 0
        self.skipped = 0
        self.errors = 0

    def _replace_placeholder(self, obj: Any, replacement: str) -> None:
        """Recursively replace PLACEHOLDER_TOOL_RESOURCE_NAME in a structure.

        Args:
            obj: The object to process (dict, list, or primitive).
            replacement: The actual tool resource name.
        """
        if isinstance(obj, dict):
            for key, value in obj.items():
                if value == PLACEHOLDER_TOOL_RESOURCE_NAME:
                    obj[key] = replacement
                elif isinstance(value, (dict, list)):
                    self._replace_placeholder(value, replacement)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                if item == PLACEHOLDER_TOOL_RESOURCE_NAME:
                    obj[i] = replacement
                elif isinstance(item, (dict, list)):
                    self._replace_placeholder(item, replacement)

    def _replace_welcome_text(self, custom_text: str) -> None:
        """Replace the default greeting text with custom text.

        Updates steps 3 (updatedVariables text), 4 (toolResponse result),
        and 6 (agentResponse chunks).

        Args:
            custom_text: The custom greeting text to use.
        """
        # Step 3: updatedVariables text
        step3 = self._welcome_turn[2]['expectation']['updatedVariables']['custom_output']
        step3['text'] = [custom_text]

        # Step 4: toolResponse result
        step4 = self._welcome_turn[3]['expectation']['toolResponse']
        step4['response']['result'] = [custom_text]

        # Step 6: agentResponse chunks
        step6 = self._welcome_turn[5]['expectation']['agentResponse']
        step6['chunks'] = [{'text': custom_text}]

    def has_welcome_event(self, test_case: Dict[str, Any]) -> bool:
        """Check if the test case already has a welcome event as its first turn.

        A welcome event is present if the first turn contains a step with
        userInput -> event -> event == 'welcome'.

        Args:
            test_case: The test case dict to check.

        Returns:
            True if a welcome event is found in the first turn, False otherwise.
        """
        try:
            turns_key = self.get_turns_key(test_case)
        except ValueError:
            return False

        turns = test_case.get(turns_key, [])
        if not turns:
            return False

        first_turn = turns[0]

        # The first turn may be a list of steps or a dict with a 'steps' key
        steps = self._extract_steps(first_turn)

        for step in steps:
            if isinstance(step, dict):
                user_input = step.get('userInput', {})
                if isinstance(user_input, dict):
                    event = user_input.get('event', {})
                    if isinstance(event, dict) and event.get('event') == 'welcome':
                        return True

        return False

    def get_turns_key(self, test_case: Dict[str, Any]) -> str:
        """Determine which key holds the turns array in a test case.

        Golden test cases may use 'turns', 'conversationTurns', or
        'expectations' as the key.

        Args:
            test_case: The test case dict to inspect.

        Returns:
            The key name that holds the turns array.

        Raises:
            ValueError: If no known turns key is found.
        """
        for key in ('turns', 'conversationTurns', 'expectations'):
            if key in test_case:
                return key
        raise ValueError(
            f"No known turns key found in test case. "
            f"Expected one of: turns, conversationTurns, expectations. "
            f"Found keys: {list(test_case.keys())}"
        )

    def _extract_steps(self, turn: Any) -> List[Dict[str, Any]]:
        """Extract the list of steps from a turn.

        A turn may be a list of step dicts directly, or a dict with a
        'steps' key containing the list.

        Args:
            turn: The turn object (list or dict).

        Returns:
            A list of step dicts.
        """
        if isinstance(turn, list):
            return turn
        if isinstance(turn, dict):
            if 'steps' in turn:
                return turn['steps']
            # The turn itself might be a single step
            return [turn]
        return []

    def _build_welcome_turn(self, existing_turn: Any) -> Any:
        """Build a welcome turn that matches the structure of existing turns.

        Inspects the first existing turn to determine whether turns are
        structured as plain lists of steps or as dicts with a 'steps' key,
        then wraps the welcome steps accordingly.

        Args:
            existing_turn: An existing turn to use as a structural reference.

        Returns:
            A welcome turn in the same format as existing turns.
        """
        welcome_steps = copy.deepcopy(self._welcome_turn)

        if isinstance(existing_turn, list):
            # Turns are lists of steps
            return welcome_steps
        elif isinstance(existing_turn, dict) and 'steps' in existing_turn:
            # Turns are dicts with a 'steps' key
            return {'steps': welcome_steps}
        else:
            # Default: return as a list of steps
            return welcome_steps

    def prepend_welcome_event(self, test_case: Dict[str, Any]) -> Dict[str, Any]:
        """Prepend the welcome event turn to a test case.

        Deep copies the test case, checks if a welcome event already
        exists, and if not, inserts the 6-step welcome turn at index 0
        of the turns array.

        Args:
            test_case: The original test case dict.

        Returns:
            A new test case dict with the welcome turn prepended, or
            the original (copied) test case if it already has one.
        """
        result = copy.deepcopy(test_case)

        try:
            turns_key = self.get_turns_key(result)
        except ValueError as e:
            logger.warning(f"Skipping test case: {e}")
            self.errors += 1
            return result

        if self.has_welcome_event(result):
            logger.info(f"Test case already has welcome event, skipping")
            self.skipped += 1
            return result

        turns = result.get(turns_key, [])

        # Build welcome turn matching existing turn structure
        if turns:
            welcome_turn = self._build_welcome_turn(turns[0])
        else:
            welcome_turn = copy.deepcopy(self._welcome_turn)

        turns.insert(0, welcome_turn)
        result[turns_key] = turns
        self.modified += 1

        return result

    def process_file(
        self,
        input_path: str,
        output_path: Optional[str] = None,
        dry_run: bool = False,
    ) -> Dict[str, int]:
        """Process a single JSON file, prepending welcome events.

        Handles both single test cases and export bundles (which have an
        'evaluations' key containing an array of test cases).

        Args:
            input_path: Path to the input JSON file.
            output_path: Path to write the modified JSON. If None and not
                dry_run, the file is not written.
            dry_run: If True, preview changes without writing files.

        Returns:
            A stats dict with keys: processed, modified, skipped, errors.
        """
        start_modified = self.modified
        start_skipped = self.skipped
        start_errors = self.errors

        try:
            with open(input_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            logger.error(f"Failed to read {input_path}: {e}")
            self.errors += 1
            return self._file_stats(start_modified, start_skipped, start_errors)

        self.processed += 1

        # Determine if this is an export bundle or a single test case
        if 'evaluations' in data and isinstance(data['evaluations'], list):
            # Export bundle
            print(f"Processing export bundle: {input_path} ({len(data['evaluations'])} evaluations)")
            for i, evaluation in enumerate(data['evaluations']):
                display_name = evaluation.get('displayName', f'evaluation_{i}')
                try:
                    data['evaluations'][i] = self.prepend_welcome_event(evaluation)
                except Exception as e:
                    logger.error(f"Error processing evaluation '{display_name}': {e}")
                    self.errors += 1
        else:
            # Single test case
            print(f"Processing single test case: {input_path}")
            try:
                data = self.prepend_welcome_event(data)
            except Exception as e:
                logger.error(f"Error processing {input_path}: {e}")
                self.errors += 1

        # Write output
        if dry_run:
            file_modified = self.modified - start_modified
            file_skipped = self.skipped - start_skipped
            print(f"  [DRY RUN] Would modify {file_modified} test case(s), "
                  f"skip {file_skipped}")
        elif output_path:
            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            with open(out, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            size = out.stat().st_size
            print(f"  ✅ Written to {out.absolute()} ({size} bytes)")

        return self._file_stats(start_modified, start_skipped, start_errors)

    def _file_stats(self, start_modified: int, start_skipped: int,
                    start_errors: int) -> Dict[str, int]:
        """Build a stats dict for the current file relative to start counts.

        Args:
            start_modified: Modified count before this file.
            start_skipped: Skipped count before this file.
            start_errors: Error count before this file.

        Returns:
            A dict with file-level stats.
        """
        return {
            'processed': 1,
            'modified': self.modified - start_modified,
            'skipped': self.skipped - start_skipped,
            'errors': self.errors - start_errors,
        }

    def process_directory(
        self,
        input_dir: str,
        output_dir: Optional[str] = None,
        pattern: str = '*.json',
        dry_run: bool = False,
    ) -> Dict[str, int]:
        """Process all JSON files in a directory.

        Finds all files matching the pattern, processes each one, and
        optionally writes modified files to an output directory.

        Args:
            input_dir: Path to the input directory.
            output_dir: Path to the output directory. If None, files are
                not written (useful with dry_run).
            pattern: Glob pattern for matching files (default: '*.json').
            dry_run: If True, preview changes without writing files.

        Returns:
            Aggregated stats dict with totals across all files.
        """
        search_path = os.path.join(input_dir, pattern)
        files = sorted(glob.glob(search_path))

        if not files:
            print(f"No files matching '{pattern}' found in {input_dir}")
            return {'processed': 0, 'modified': 0, 'skipped': 0, 'errors': 0}

        print(f"Found {len(files)} file(s) matching '{pattern}' in {input_dir}\n")

        total_stats = {'processed': 0, 'modified': 0, 'skipped': 0, 'errors': 0}

        for filepath in files:
            filename = os.path.basename(filepath)
            out_path = None
            if output_dir:
                out_path = os.path.join(output_dir, filename)

            file_stats = self.process_file(filepath, out_path, dry_run)

            for key in total_stats:
                total_stats[key] += file_stats[key]

        return total_stats

    def print_summary(self, stats: Dict[str, int]) -> None:
        """Print a formatted summary of processing results.

        Args:
            stats: A stats dict with keys: processed, modified, skipped, errors.
        """
        print_banner("WELCOME EVENT INTEGRATION SUMMARY")
        print(f"  Files processed:       {stats.get('processed', self.processed)}")
        print(f"  Test cases modified:   {stats.get('modified', self.modified)}")
        print(f"  Already had welcome:   {stats.get('skipped', self.skipped)} (skipped)")
        print(f"  Errors:                {stats.get('errors', self.errors)}")
        print("=" * 80)


def main():
    """CLI entry point for the welcome event integrator."""
    parser = argparse.ArgumentParser(
        description='Prepend welcome event to GECX golden test cases',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process single file
  python3 welcome_event.py process --input evals.json --output evals_with_welcome.json

  # Process directory (batch)
  python3 welcome_event.py process --input-dir ./exports/ --output-dir ./processed/

  # Dry run (preview only)
  python3 welcome_event.py process --input evals.json --dry-run

  # Custom tool name for different app
  python3 welcome_event.py process --input evals.json \\
    --tool-name 'projects/P/locations/L/apps/A/tools/T'

  # Check which test cases have welcome events
  python3 welcome_event.py check --input evals.json

  # Export from GCS, add welcome events, save back
  python3 welcome_event.py export-and-process \\
    --app APP_ID --bucket BUCKET --tool-name 'projects/.../tools/...'
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Command to execute')

    # process command
    proc_parser = subparsers.add_parser('process',
        help='Prepend welcome event to test cases (single file or directory)')

    input_group = proc_parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument('--input', help='Input JSON file path')
    input_group.add_argument('--input-dir', help='Input directory for batch processing')

    proc_parser.add_argument('--output', help='Output JSON file path (default: overwrite input)')
    proc_parser.add_argument('--output-dir', help='Output directory for batch processing')
    proc_parser.add_argument('--tool-name', default=DEFAULT_TOOL_RESOURCE_NAME,
                             help='Full tool resource name for the welcome_message tool')
    proc_parser.add_argument('--agent-role', default='Root agent',
                             help='Agent role for the agentResponse step (default: Root agent)')
    proc_parser.add_argument('--dry-run', action='store_true',
                             help='Preview changes without writing files')
    proc_parser.add_argument('--pattern', default='*.json',
                             help='Glob pattern for batch mode (default: *.json)')
    proc_parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING'],
                             default='INFO', help='Logging level (default: INFO)')

    # check command
    check_parser = subparsers.add_parser('check',
        help='Check which test cases already have welcome events')
    check_parser.add_argument('--input', required=True, help='Input JSON file path')
    check_parser.add_argument('--tool-name', default=DEFAULT_TOOL_RESOURCE_NAME,
                              help='Tool resource name (used to initialize checker)')
    check_parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING'],
                              default='INFO', help='Logging level (default: INFO)')

    # export-and-process command
    eap_parser = subparsers.add_parser('export-and-process',
        help='Download latest export from GCS, add welcome events, save back')
    eap_parser.add_argument('--app', required=True, help='GECX App ID')
    eap_parser.add_argument('--bucket', required=True, help='GCS bucket name')
    eap_parser.add_argument('--project', help='GCP Project ID')
    eap_parser.add_argument('--location', help='GCP Location')
    eap_parser.add_argument('--credentials', help='Path to service account JSON key file')
    eap_parser.add_argument('--tool-name', default=DEFAULT_TOOL_RESOURCE_NAME,
                            help='Full tool resource name for the welcome_message tool')
    eap_parser.add_argument('--agent-role', default='Root agent',
                            help='Agent role for the agentResponse step (default: Root agent)')
    eap_parser.add_argument('--output', help='Local output file path (instead of GCS upload)')
    eap_parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING'],
                            default='INFO', help='Logging level (default: INFO)')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Set up logging
    log_level = getattr(logging, args.log_level)
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(levelname)s - %(message)s',
    )

    try:
        if args.command == 'process':
            integrator = WelcomeEventIntegrator(
                tool_resource_name=args.tool_name,
                agent_role=args.agent_role,
            )

            if args.input:
                # Single file mode
                output_path = args.output or args.input
                stats = integrator.process_file(
                    input_path=args.input,
                    output_path=output_path,
                    dry_run=args.dry_run,
                )
            else:
                # Directory batch mode
                stats = integrator.process_directory(
                    input_dir=args.input_dir,
                    output_dir=args.output_dir,
                    pattern=args.pattern,
                    dry_run=args.dry_run,
                )

            integrator.print_summary(stats)

        elif args.command == 'check':
            integrator = WelcomeEventIntegrator(
                tool_resource_name=args.tool_name,
            )

            with open(args.input, 'r', encoding='utf-8') as f:
                data = json.load(f)

            print_banner("WELCOME EVENT CHECK")

            # Determine if export bundle or single test case
            if 'evaluations' in data and isinstance(data['evaluations'], list):
                test_cases = data['evaluations']
                print(f"Export bundle with {len(test_cases)} evaluation(s)\n")
            else:
                test_cases = [data]
                print(f"Single test case\n")

            has_count = 0
            missing_count = 0

            for i, tc in enumerate(test_cases, 1):
                display_name = tc.get('displayName', f'test_case_{i}')
                try:
                    has_welcome = integrator.has_welcome_event(tc)
                except Exception:
                    has_welcome = False

                if has_welcome:
                    print(f"  ✅ [{i}] {display_name} — has welcome event")
                    has_count += 1
                else:
                    print(f"  ❌ [{i}] {display_name} — MISSING welcome event")
                    missing_count += 1

            print(f"\nSummary: {has_count} have welcome event, "
                  f"{missing_count} missing")

        elif args.command == 'export-and-process':
            from lib.gcs_manager import GCSManager

            print("Downloading latest export from GCS...")
            gcs = GCSManager(args.bucket, args.credentials)
            version = gcs.get_latest_version(f"evaluations/{args.app}")

            if not version:
                print(f"❌ No versions found for app '{args.app}' in bucket '{args.bucket}'")
                sys.exit(1)

            print(f"Found version: {version['timestamp_str']}")
            print(f"GCS URI: {version['gs_uri']}")

            export_data = gcs.download_export(version['blob_name'])
            print(f"Downloaded {len(export_data.get('evaluations', []))} evaluations\n")

            # Process the export data
            integrator = WelcomeEventIntegrator(
                tool_resource_name=args.tool_name,
                agent_role=args.agent_role,
            )

            if 'evaluations' in export_data and isinstance(export_data['evaluations'], list):
                for i, evaluation in enumerate(export_data['evaluations']):
                    display_name = evaluation.get('displayName', f'evaluation_{i}')
                    try:
                        export_data['evaluations'][i] = integrator.prepend_welcome_event(evaluation)
                    except Exception as e:
                        logger.error(f"Error processing '{display_name}': {e}")
                        integrator.errors += 1

            # Save results
            if args.output:
                # Save to local file
                out = Path(args.output)
                out.parent.mkdir(parents=True, exist_ok=True)
                with open(out, 'w', encoding='utf-8') as f:
                    json.dump(export_data, f, indent=2, ensure_ascii=False)
                print(f"\n✅ Saved to {out.absolute()}")
            else:
                # Upload back to GCS
                blob_name, gs_uri = gcs.upload_export(
                    f"evaluations/{args.app}", export_data
                )
                print(f"\n✅ Uploaded to GCS")
                print(f"   URI: {gs_uri}")

            stats = {
                'processed': 1,
                'modified': integrator.modified,
                'skipped': integrator.skipped,
                'errors': integrator.errors,
            }
            integrator.print_summary(stats)

    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
