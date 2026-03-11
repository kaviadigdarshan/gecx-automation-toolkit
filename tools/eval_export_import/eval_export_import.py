#!/usr/bin/env python3
"""
GCP GECX Evaluation Golden Test Cases - Export/Import Tool with GCS Support

This script exports and imports golden evaluation test cases from GCP GECX
using the REST API with Google Cloud Storage integration and automatic tool mapping.

Requirements:
    pip install google-auth google-auth-httplib2 google-auth-oauthlib requests google-cloud-storage

Usage:
    # Export to GCS
    python3 eval_export_import.py export --project PROJECT_ID --location LOCATION --app APP_ID --bucket BUCKET_NAME

    # Import from GCS (latest version)
    python3 eval_export_import.py import --project PROJECT_ID --location LOCATION --app APP_ID --bucket BUCKET_NAME

    # Import from specific GCS path (cross-app import)
    python3 eval_export_import.py import --project PROJECT_ID --location LOCATION --app APP_ID --gcs-path gs://BUCKET/evaluations/app1/app1_20260309_143022.json

    # List available versions
    python3 eval_export_import.py list-versions --app APP_ID --bucket BUCKET_NAME

    # Diagnose tool compatibility
    python3 eval_export_import.py diagnose-tools --project PROJECT_ID --location LOCATION --source-app APP1 --target-app APP2 --bucket BUCKET_NAME
"""

import argparse
import json
import os
import sys
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime

# Add project root to path so we can import from lib/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from lib.auth import get_access_token
from lib.gecx_client import GECXClient
from lib.gcs_manager import GCSManager
from lib.utils import format_size


class EvaluationExporter:
    """Handles exporting evaluations and datasets."""

    def __init__(self, client: GECXClient):
        self.client = client

    def export_all(self, project: str, location: str, app: str,
                   output_file: Optional[str] = None,
                   gcs_manager: Optional[GCSManager] = None,
                   include_datasets: bool = True) -> Dict[str, Any]:
        """
        Export all evaluations and optionally datasets.

        Args:
            project: GCP project ID
            location: GCP location
            app: App ID
            output_file: Path to output JSON file (for local export)
            gcs_manager: GCS manager for cloud export
            include_datasets: Whether to include evaluation datasets

        Returns:
            Export data dictionary
        """
        print(f"Exporting evaluations from {project}/{location}/{app}...")

        # Export evaluations
        print("Fetching evaluations...")
        evaluations = self.client.list_evaluations(project, location, app)
        print(f"Found {len(evaluations)} evaluations")

        # Get full details for each evaluation
        detailed_evaluations = []
        for i, eval_summary in enumerate(evaluations, 1):
            print(f"Fetching details for evaluation {i}/{len(evaluations)}: {eval_summary['name']}")
            try:
                eval_detail = self.client.get_evaluation(eval_summary['name'])
                detailed_evaluations.append(eval_detail)
            except Exception as e:
                print(f"Warning: Failed to fetch evaluation {eval_summary['name']}: {e}")

        export_data = {
            'metadata': {
                'project': project,
                'location': location,
                'app': app,
                'export_version': '1.0',
                'export_timestamp': datetime.now().isoformat()
            },
            'evaluations': detailed_evaluations
        }

        # Export datasets if requested
        if include_datasets:
            print("\nFetching evaluation datasets...")
            datasets = self.client.list_evaluation_datasets(project, location, app)
            print(f"Found {len(datasets)} evaluation datasets")

            detailed_datasets = []
            for i, dataset_summary in enumerate(datasets, 1):
                print(f"Fetching details for dataset {i}/{len(datasets)}: {dataset_summary['name']}")
                try:
                    dataset_detail = self.client.get_evaluation_dataset(dataset_summary['name'])
                    detailed_datasets.append(dataset_detail)
                except Exception as e:
                    print(f"Warning: Failed to fetch dataset {dataset_summary['name']}: {e}")

            export_data['evaluationDatasets'] = detailed_datasets

        # Save to GCS or local file
        if gcs_manager:
            blob_name, gs_uri = gcs_manager.upload_export(f"evaluations/{app}", export_data)
            print(f"\n✅ Export completed successfully!")
            print(f"   Evaluations: {len(detailed_evaluations)}")
            if include_datasets:
                print(f"   Datasets: {len(detailed_datasets)}")
            print(f"   GCS URI: {gs_uri}")
            print(f"   Blob: {blob_name}")
        elif output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, indent=2, ensure_ascii=False)

            print(f"\n✅ Export completed successfully!")
            print(f"   Evaluations: {len(detailed_evaluations)}")
            if include_datasets:
                print(f"   Datasets: {len(detailed_datasets)}")
            print(f"   Output file: {output_path.absolute()}")

        return export_data


class EvaluationImporter:
    """Handles importing evaluations and datasets with proper tool mapping."""

    def __init__(self, client: GECXClient):
        self.client = client

    def _extract_tool_identifier(self, tool_name: str) -> str:
        """
        Extract a unique identifier from a tool name for matching.

        Args:
            tool_name: Full tool resource name

        Returns:
            Tool identifier (last part of the name)
        """
        # Extract the tool ID from the full resource name
        # Format: projects/{project}/locations/{location}/apps/{app}/tools/{tool}
        if '/' in tool_name:
            return tool_name.split('/')[-1]
        return tool_name

    def _get_tool_type_identifier(self, tool: Dict[str, Any]) -> str:
        """
        Get a unique identifier for a tool based on its type and configuration.

        Args:
            tool: Tool object

        Returns:
            Unique identifier string
        """
        display_name = tool.get('displayName', '')

        # For different tool types, extract unique identifiers
        if 'clientFunction' in tool:
            func_name = tool['clientFunction'].get('name', '')
            return f"clientFunction:{func_name}:{display_name}"
        elif 'openApiTool' in tool:
            api_name = tool['openApiTool'].get('name', '')
            return f"openApiTool:{api_name}:{display_name}"
        elif 'pythonFunction' in tool:
            py_name = tool['pythonFunction'].get('name', '')
            return f"pythonFunction:{py_name}:{display_name}"
        elif 'dataStoreTool' in tool:
            ds_name = tool['dataStoreTool'].get('name', '')
            return f"dataStoreTool:{ds_name}:{display_name}"
        elif 'googleSearchTool' in tool:
            gs_name = tool['googleSearchTool'].get('name', '')
            return f"googleSearchTool:{gs_name}:{display_name}"
        elif 'connectorTool' in tool:
            conn_name = tool['connectorTool'].get('name', '')
            return f"connectorTool:{conn_name}:{display_name}"
        elif 'systemTool' in tool:
            sys_name = tool['systemTool'].get('name', '')
            return f"systemTool:{sys_name}:{display_name}"
        elif 'agentTool' in tool:
            agent_name = tool['agentTool'].get('name', '')
            return f"agentTool:{agent_name}:{display_name}"
        else:
            # Fallback to display name
            return f"unknown:{display_name}"

    def _build_tool_mapping(self, source_project: str, source_location: str, source_app: str,
                           target_project: str, target_location: str, target_app: str) -> Dict[str, str]:
        """
        Build a comprehensive mapping of tool names from source app to target app.

        Args:
            source_project: Source project ID
            source_location: Source location
            source_app: Source app ID
            target_project: Target project ID
            target_location: Target location
            target_app: Target app ID

        Returns:
            Dictionary mapping source tool names to target tool names
        """
        print("\n" + "="*80)
        print("BUILDING TOOL MAPPING")
        print("="*80)

        # Get tools from source app
        try:
            source_tools = self.client.list_tools(source_project, source_location, source_app)
            print(f"\n📦 Source app '{source_app}': Found {len(source_tools)} tools")
        except Exception as e:
            print(f"⚠️  Warning: Could not fetch source tools: {e}")
            source_tools = []

        # Get tools from target app
        try:
            target_tools = self.client.list_tools(target_project, target_location, target_app)
            print(f"📦 Target app '{target_app}': Found {len(target_tools)} tools")
        except Exception as e:
            print(f"⚠️  Warning: Could not fetch target tools: {e}")
            target_tools = []

        if not source_tools or not target_tools:
            print("\n⚠️  Cannot build tool mapping: missing tools in source or target app")
            return {}

        # Build multiple mapping strategies
        tool_mapping = {}

        # Strategy 1: Map by display name (primary)
        target_by_display_name = {tool['displayName']: tool for tool in target_tools}

        # Strategy 2: Map by type identifier (for more precise matching)
        target_by_type_id = {self._get_tool_type_identifier(tool): tool for tool in target_tools}

        # Strategy 3: Map by tool ID (last segment of name)
        target_by_id = {self._extract_tool_identifier(tool['name']): tool for tool in target_tools}

        print("\n🔗 Mapping tools:")
        print("-" * 80)

        for source_tool in source_tools:
            source_name = source_tool['name']
            display_name = source_tool['displayName']
            type_id = self._get_tool_type_identifier(source_tool)
            tool_id = self._extract_tool_identifier(source_name)

            matched_tool = None
            match_strategy = None

            # Try strategy 1: Display name match
            if display_name in target_by_display_name:
                matched_tool = target_by_display_name[display_name]
                match_strategy = "display_name"

            # Try strategy 2: Type identifier match
            elif type_id in target_by_type_id:
                matched_tool = target_by_type_id[type_id]
                match_strategy = "type_identifier"

            # Try strategy 3: Tool ID match
            elif tool_id in target_by_id:
                matched_tool = target_by_id[tool_id]
                match_strategy = "tool_id"

            if matched_tool:
                target_name = matched_tool['name']
                tool_mapping[source_name] = target_name
                print(f"✅ '{display_name}'")
                print(f"   Source: {source_name}")
                print(f"   Target: {target_name}")
                print(f"   Strategy: {match_strategy}")
            else:
                print(f"❌ '{display_name}' - NOT FOUND in target app")
                print(f"   Source: {source_name}")

        print("-" * 80)
        print(f"\n✅ Successfully mapped {len(tool_mapping)} out of {len(source_tools)} tools")

        if len(tool_mapping) < len(source_tools):
            unmapped_count = len(source_tools) - len(tool_mapping)
            print(f"⚠️  {unmapped_count} tool(s) could not be mapped")

        print("="*80 + "\n")

        return tool_mapping

    def _map_tool_in_expectation(self, expectation: Dict[str, Any], tool_mapping: Dict[str, str]) -> Dict[str, Any]:
        """
        Map tool references specifically in expectation objects.

        Args:
            expectation: Expectation object
            tool_mapping: Tool name mapping

        Returns:
            Updated expectation object
        """
        if not expectation or not tool_mapping:
            return expectation

        # Check for tool reference in expectation
        # Common fields where tool references appear
        tool_fields = ['tool', 'toolName', 'expectedTool', 'toolReference']

        for field in tool_fields:
            if field in expectation and isinstance(expectation[field], str):
                old_tool = expectation[field]
                if old_tool in tool_mapping:
                    expectation[field] = tool_mapping[old_tool]
                    print(f"      🔧 Mapped tool in expectation.{field}: {self._extract_tool_identifier(old_tool)} → {self._extract_tool_identifier(tool_mapping[old_tool])}")

        return expectation

    def _map_tool_references(self, obj: Any, tool_mapping: Dict[str, Any], path: str = "root") -> Any:
        """
        Recursively map tool references in an object with detailed logging.

        Args:
            obj: Object to process (dict, list, or primitive)
            tool_mapping: Mapping of source tool names to target tool names
            path: Current path in the object tree (for logging)

        Returns:
            Object with mapped tool references
        """
        if isinstance(obj, dict):
            result = {}
            for key, value in obj.items():
                current_path = f"{path}.{key}"

                # Check if this is a tool reference field
                if key in ['tool', 'toolName', 'expectedTool', 'toolReference', 'tools'] and isinstance(value, str):
                    # Map the tool reference if it exists in the mapping
                    if value in tool_mapping:
                        result[key] = tool_mapping[value]
                        old_id = self._extract_tool_identifier(value)
                        new_id = self._extract_tool_identifier(tool_mapping[value])
                        print(f"      🔧 Mapped {current_path}: {old_id} → {new_id}")
                    else:
                        result[key] = value
                        if value:  # Only warn if there's actually a value
                            print(f"      ⚠️  Tool reference not mapped at {current_path}: {value}")

                # Special handling for expectation objects
                elif key == 'expectation' and isinstance(value, dict):
                    result[key] = self._map_tool_in_expectation(value, tool_mapping)

                else:
                    result[key] = self._map_tool_references(value, tool_mapping, current_path)

            return result

        elif isinstance(obj, list):
            return [self._map_tool_references(item, tool_mapping, f"{path}[{i}]") for i, item in enumerate(obj)]

        else:
            return obj

    def _clean_evaluation_for_import(self, evaluation: Dict[str, Any]) -> Dict[str, Any]:
        """
        Remove output-only fields from evaluation object.

        Args:
            evaluation: Original evaluation object

        Returns:
            Cleaned evaluation object ready for import
        """
        # Fields to remove (output-only)
        output_only_fields = [
            'name', 'createTime', 'updateTime', 'createdBy', 'lastUpdatedBy',
            'evaluationRuns', 'etag', 'aggregatedMetrics', 'lastCompletedResult',
            'invalid', 'lastTenResults', 'evaluationDatasets'
        ]

        cleaned = {k: v for k, v in evaluation.items() if k not in output_only_fields}
        return cleaned

    def _clean_dataset_for_import(self, dataset: Dict[str, Any]) -> Dict[str, Any]:
        """
        Remove output-only fields from dataset object.

        Args:
            dataset: Original dataset object

        Returns:
            Cleaned dataset object ready for import
        """
        output_only_fields = [
            'name', 'createTime', 'updateTime', 'etag', 'createdBy',
            'lastUpdatedBy', 'aggregatedMetrics'
        ]

        cleaned = {k: v for k, v in dataset.items() if k not in output_only_fields}
        return cleaned

    def import_all(self, project: str, location: str, app: str,
                   export_data: Dict[str, Any],
                   skip_existing: bool = True,
                   import_datasets: bool = True,
                   map_tools: bool = True):
        """
        Import evaluations and datasets from export data with tool mapping.

        Args:
            project: Target GCP project ID
            location: Target GCP location
            app: Target App ID
            export_data: Export data dictionary
            skip_existing: Skip evaluations with duplicate displayNames
            import_datasets: Whether to import evaluation datasets
            map_tools: Whether to map tool references from source to target app
        """
        source_metadata = export_data.get('metadata', {})
        source_project = source_metadata.get('project', project)
        source_location = source_metadata.get('location', location)
        source_app = source_metadata.get('app', 'unknown')

        print("\n" + "="*80)
        print(f"IMPORTING EVALUATIONS")
        print(f"Source: {source_project}/{source_location}/{source_app}")
        print(f"Target: {project}/{location}/{app}")
        print("="*80)

        parent = f"projects/{project}/locations/{location}/apps/{app}"

        # Build tool mapping if requested and apps are different
        tool_mapping = {}
        if map_tools:
            if source_app != app:
                tool_mapping = self._build_tool_mapping(
                    source_project, source_location, source_app,
                    project, location, app
                )

                if not tool_mapping:
                    print("\n⚠️  WARNING: No tool mappings found!")
                    print("Tool references in evaluations may be invalid in the target app.")
                    print("This will cause the 'Select tool' dropdown issue you're seeing.")
                    response = input("\nContinue anyway? (y/n): ")
                    if response.lower() != 'y':
                        print("Import cancelled.")
                        return
            else:
                print("\n✓ Source and target apps are the same - skipping tool mapping")

        # Get existing evaluations to check for duplicates
        existing_evaluations = {}
        if skip_existing:
            print("\n📋 Fetching existing evaluations to check for duplicates...")
            existing = self.client.list_evaluations(project, location, app)
            existing_evaluations = {e['displayName']: e for e in existing}
            print(f"Found {len(existing_evaluations)} existing evaluations")

        # Import datasets first (if requested)
        dataset_name_mapping = {}
        if import_datasets and 'evaluationDatasets' in export_data:
            print(f"\n📦 Importing {len(export_data['evaluationDatasets'])} evaluation datasets...")

            existing_datasets = {}
            if skip_existing:
                existing = self.client.list_evaluation_datasets(project, location, app)
                existing_datasets = {d['displayName']: d for d in existing}

            for i, dataset in enumerate(export_data['evaluationDatasets'], 1):
                display_name = dataset['displayName']

                if skip_existing and display_name in existing_datasets:
                    print(f"  [{i}] ⏭️  Skipping existing dataset: {display_name}")
                    dataset_name_mapping[dataset['name']] = existing_datasets[display_name]['name']
                    continue

                try:
                    cleaned_dataset = self._clean_dataset_for_import(dataset)

                    # Map tool references in dataset if needed
                    if tool_mapping:
                        cleaned_dataset = self._map_tool_references(cleaned_dataset, tool_mapping, f"dataset[{i}]")

                    created = self.client.create_evaluation_dataset(parent, cleaned_dataset)
                    dataset_name_mapping[dataset['name']] = created['name']
                    print(f"  [{i}] ✅ Created dataset: {display_name}")
                except Exception as e:
                    print(f"  [{i}] ❌ Failed to create dataset '{display_name}': {e}")

        # Import evaluations
        print(f"\n📝 Importing {len(export_data['evaluations'])} evaluations...")
        print("-" * 80)

        success_count = 0
        skip_count = 0
        error_count = 0
        tool_mapping_warnings = []

        for i, evaluation in enumerate(export_data['evaluations'], 1):
            display_name = evaluation['displayName']

            print(f"\n[{i}/{len(export_data['evaluations'])}] Processing: {display_name}")

            if skip_existing and display_name in existing_evaluations:
                print(f"    ⏭️  Skipping (already exists)")
                skip_count += 1
                continue

            try:
                cleaned_eval = self._clean_evaluation_for_import(evaluation)

                # Map tool references in evaluation if needed
                if tool_mapping:
                    print(f"    🔍 Mapping tool references...")
                    cleaned_eval = self._map_tool_references(cleaned_eval, tool_mapping, f"eval[{i}]")

                created = self.client.create_evaluation(parent, cleaned_eval)
                print(f"    ✅ Successfully created")
                success_count += 1
            except Exception as e:
                error_msg = str(e)
                print(f"    ❌ Failed: {error_msg}")

                # Check if error is related to tool references
                if any(keyword in error_msg.lower() for keyword in ['tool', 'not found', 'invalid', 'reference']):
                    tool_mapping_warnings.append(display_name)

                error_count += 1

        print("\n" + "="*80)
        print("IMPORT SUMMARY")
        print("="*80)
        print(f"✅ Successfully created: {success_count}")
        print(f"⏭️  Skipped (existing): {skip_count}")
        print(f"❌ Failed: {error_count}")

        if tool_mapping_warnings:
            print(f"\n⚠️  Evaluations with potential tool mapping issues ({len(tool_mapping_warnings)}):")
            for eval_name in tool_mapping_warnings:
                print(f"   - {eval_name}")
            print("\n💡 Tip: Check these evaluations in the console and manually select the correct tools.")

        print("="*80 + "\n")


def list_versions_command(app: str, bucket: str, credentials: Optional[str] = None):
    """List all available versions for an app in GCS."""
    print(f"Listing versions for app '{app}' in bucket '{bucket}'...")

    gcs_manager = GCSManager(bucket, credentials)
    versions = gcs_manager.list_versions(f"evaluations/{app}")

    if not versions:
        print(f"\n❌ No versions found for app '{app}'")
        return

    print(f"\n✅ Found {len(versions)} version(s):\n")
    print(f"{'#':<4} {'Version':<18} {'Created':<25} {'Size':<12} {'GCS URI'}")
    print("-" * 120)

    for i, version in enumerate(versions, 1):
        created_str = version['created'].strftime('%Y-%m-%d %H:%M:%S %Z')
        size_str = format_size(version['size_bytes'])

        marker = "→" if i == 1 else " "
        print(f"{marker} {i:<2} {version['timestamp_str']:<18} {created_str:<25} {size_str:<12} {version['gs_uri']}")

    print(f"\n→ Latest version: {versions[0]['timestamp_str']}")
    print(f"\nTo import this version to another app, use:")
    print(f"  python3 eval_export_import.py import --project PROJECT --location LOCATION --app TARGET_APP --gcs-path {versions[0]['gs_uri']}")


def diagnose_tools_command(source_app: str, target_app: str, project: str, location: str,
                          credentials: Optional[str] = None):
    """Diagnose tool compatibility between source and target apps."""
    print("\n" + "="*80)
    print("TOOL COMPATIBILITY DIAGNOSTIC")
    print("="*80)

    client = GECXClient(credentials_path=credentials)

    # Get tools from both apps
    print(f"\n📦 Fetching tools from source app '{source_app}'...")
    try:
        source_tools = client.list_tools(project, location, source_app)
        print(f"   Found {len(source_tools)} tools")
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return

    print(f"\n📦 Fetching tools from target app '{target_app}'...")
    try:
        target_tools = client.list_tools(project, location, target_app)
        print(f"   Found {len(target_tools)} tools")
    except Exception as e:
        print(f"   ❌ Error: {e}")
        return

    # Analyze compatibility
    target_by_display_name = {tool['displayName']: tool for tool in target_tools}

    print("\n" + "-"*80)
    print("TOOL MATCHING ANALYSIS")
    print("-"*80)

    matched = []
    unmatched = []

    for source_tool in source_tools:
        display_name = source_tool['displayName']
        if display_name in target_by_display_name:
            matched.append(display_name)
            print(f"✅ {display_name}")
        else:
            unmatched.append(display_name)
            print(f"❌ {display_name} - NOT FOUND in target")

    print("\n" + "="*80)
    print(f"✅ Matched: {len(matched)}/{len(source_tools)}")
    print(f"❌ Unmatched: {len(unmatched)}/{len(source_tools)}")

    if unmatched:
        print("\n⚠️  The following tools from source app are missing in target app:")
        for tool_name in unmatched:
            print(f"   - {tool_name}")
        print("\n💡 You need to create these tools in the target app before importing evaluations.")
    else:
        print("\n✅ All tools from source app exist in target app!")
        print("You can proceed with the import.")

    print("="*80 + "\n")


def main():
    parser = argparse.ArgumentParser(
        description='Export/Import GCP GECX Evaluation Golden Test Cases with GCS Support',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Export from app1 to GCS
  python3 eval_export_import.py export --project my-project --location us-central1 --app app1 --bucket my-bucket

  # Import from app1 to app2 using direct GCS path
  python3 eval_export_import.py import --project my-project --location us-central1 --app app2 --gcs-path gs://my-bucket/evaluations/app1/app1_20260309_143022.json

  # List versions for app1
  python3 eval_export_import.py list-versions --app app1 --bucket my-bucket

  # Diagnose tool compatibility
  python3 eval_export_import.py diagnose-tools --project my-project --location us-central1 --source-app app1 --target-app app2

  # Export to local file
  python3 eval_export_import.py export --project my-project --location us-central1 --app app1 --output evals.json

  # Import from local file
  python3 eval_export_import.py import --project my-project --location us-central1 --app app2 --input evals.json
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Command to execute')

    # Export command
    export_parser = subparsers.add_parser('export', help='Export evaluations')
    export_parser.add_argument('--project', required=True, help='GCP Project ID')
    export_parser.add_argument('--location', required=True, help='GCP Location (e.g., us-central1)')
    export_parser.add_argument('--app', required=True, help='App ID')

    export_dest = export_parser.add_mutually_exclusive_group(required=True)
    export_dest.add_argument('--bucket', help='GCS bucket name for export')
    export_dest.add_argument('--output', help='Local output JSON file path')

    export_parser.add_argument('--credentials', help='Path to service account JSON key file')
    export_parser.add_argument('--no-datasets', action='store_true',
                              help='Skip exporting evaluation datasets')

    # Import command
    import_parser = subparsers.add_parser('import', help='Import evaluations')
    import_parser.add_argument('--project', required=True, help='GCP Project ID')
    import_parser.add_argument('--location', required=True, help='GCP Location')
    import_parser.add_argument('--app', required=True, help='Target App ID')

    import_source = import_parser.add_mutually_exclusive_group(required=True)
    import_source.add_argument('--bucket', help='GCS bucket name (for same-app import or with --blob-path)')
    import_source.add_argument('--gcs-path', help='Full GCS path (e.g., gs://bucket/evaluations/app1/app1_20260309_143022.json)')
    import_source.add_argument('--input', help='Local input JSON file path')

    import_parser.add_argument('--blob-path', help='Specific blob path within bucket (e.g., evaluations/app1/app1_20260309_143022.json)')
    import_parser.add_argument('--version', help='Specific version to import (format: YYYYMMDD_HHMMSS). Only works with --bucket for same app.')
    import_parser.add_argument('--credentials', help='Path to service account JSON key file')
    import_parser.add_argument('--overwrite', action='store_true',
                              help='Overwrite existing evaluations with same displayName')
    import_parser.add_argument('--no-datasets', action='store_true',
                              help='Skip importing evaluation datasets')
    import_parser.add_argument('--no-tool-mapping', action='store_true',
                              help='Skip automatic tool mapping (use with caution)')

    # List versions command
    list_parser = subparsers.add_parser('list-versions', help='List available versions in GCS')
    list_parser.add_argument('--app', required=True, help='App ID')
    list_parser.add_argument('--bucket', required=True, help='GCS bucket name')
    list_parser.add_argument('--credentials', help='Path to service account JSON key file')

    # Diagnose tools command
    diagnose_parser = subparsers.add_parser('diagnose-tools', help='Diagnose tool compatibility between apps')
    diagnose_parser.add_argument('--project', required=True, help='GCP Project ID')
    diagnose_parser.add_argument('--location', required=True, help='GCP Location')
    diagnose_parser.add_argument('--source-app', required=True, help='Source App ID')
    diagnose_parser.add_argument('--target-app', required=True, help='Target App ID')
    diagnose_parser.add_argument('--credentials', help='Path to service account JSON key file')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    try:
        if args.command == 'list-versions':
            list_versions_command(args.app, args.bucket, args.credentials)

        elif args.command == 'diagnose-tools':
            diagnose_tools_command(
                source_app=args.source_app,
                target_app=args.target_app,
                project=args.project,
                location=args.location,
                credentials=args.credentials
            )

        elif args.command == 'export':
            # Initialize client
            client = GECXClient(credentials_path=args.credentials)
            exporter = EvaluationExporter(client)

            # Initialize GCS manager if bucket specified
            gcs_manager = GCSManager(args.bucket, args.credentials) if args.bucket else None

            exporter.export_all(
                project=args.project,
                location=args.location,
                app=args.app,
                output_file=args.output,
                gcs_manager=gcs_manager,
                include_datasets=not args.no_datasets
            )

        elif args.command == 'import':
            # Initialize client
            client = GECXClient(credentials_path=args.credentials)
            importer = EvaluationImporter(client)

            # Load export data based on source
            if args.gcs_path:
                # Import from full GCS path (cross-app import)
                print(f"Importing from GCS path: {args.gcs_path}")

                # Parse bucket from URI
                bucket_name, _ = GCSManager.parse_gcs_uri(args.gcs_path)
                gcs_manager = GCSManager(bucket_name, args.credentials)

                export_data = gcs_manager.download_from_uri(args.gcs_path)

            elif args.bucket:
                gcs_manager = GCSManager(args.bucket, args.credentials)

                if args.blob_path:
                    # Import from specific blob path
                    print(f"Importing from blob: {args.blob_path}")
                    export_data = gcs_manager.download_export(args.blob_path)

                elif args.version:
                    # Import specific version from same app
                    print(f"Looking for version {args.version} for app '{args.app}'...")
                    version_info = gcs_manager.get_specific_version(f"evaluations/{args.app}", args.version)
                    if not version_info:
                        print(f"❌ Version {args.version} not found for app '{args.app}'")
                        sys.exit(1)

                    print(f"Using version: {version_info['timestamp_str']}")
                    print(f"GCS URI: {version_info['gs_uri']}")
                    print(f"Downloading export data...")

                    export_data = gcs_manager.download_export(version_info['blob_name'])

                else:
                    # Import latest version from same app
                    print(f"Looking for latest version for app '{args.app}'...")
                    version_info = gcs_manager.get_latest_version(f"evaluations/{args.app}")
                    if not version_info:
                        print(f"❌ No versions found for app '{args.app}'")
                        sys.exit(1)

                    print(f"Using latest version: {version_info['timestamp_str']}")
                    print(f"GCS URI: {version_info['gs_uri']}")
                    print(f"Downloading export data...")

                    export_data = gcs_manager.download_export(version_info['blob_name'])

            else:
                # Load from local file
                print(f"Loading from local file: {args.input}")
                with open(args.input, 'r', encoding='utf-8') as f:
                    export_data = json.load(f)

            # Add option to disable tool mapping
            map_tools = not getattr(args, 'no_tool_mapping', False)

            importer.import_all(
                project=args.project,
                location=args.location,
                app=args.app,
                export_data=export_data,
                skip_existing=not args.overwrite,
                import_datasets=not args.no_datasets,
                map_tools=map_tools
            )

    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
