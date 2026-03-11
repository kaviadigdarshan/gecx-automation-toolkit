"""Client for the GECX (CES) API."""

from typing import Any, Dict, List, Optional, Tuple

import requests
from google.auth.transport.requests import Request

from lib.auth import get_access_token, get_credentials

BASE_URL = "https://ces.googleapis.com/v1beta"


def build_parent(project: str, location: str, app: str) -> str:
    """Build a GECX parent resource path.

    Args:
        project: GCP project ID.
        location: GCP location (e.g. 'global').
        app: GECX application ID.

    Returns:
        The parent resource string in the form
        'projects/{project}/locations/{location}/apps/{app}'.
    """
    return f"projects/{project}/locations/{location}/apps/{app}"


class GECXClient:
    """A client for interacting with the GECX (CES) API.

    Handles authentication (service account or gcloud CLI), automatic token
    refresh on 401 responses, and pagination for list endpoints.
    """

    def __init__(self, credentials_path: Optional[str] = None) -> None:
        """Initialize the GECX client.

        Args:
            credentials_path: Optional path to a service account JSON key file.
                If None, authentication falls back to the gcloud CLI.
        """
        self._credentials, token = get_credentials(credentials_path)
        self._using_service_account = self._credentials is not None
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {token}"})

    def _refresh_token(self) -> None:
        """Refresh the access token and update the session header.

        If using a service account, refreshes the credentials object.
        Otherwise, obtains a new token via the gcloud CLI.
        """
        if self._using_service_account:
            self._credentials.refresh(Request())
            token = self._credentials.token
        else:
            token = get_access_token()
        self.session.headers.update({"Authorization": f"Bearer {token}"})

    def _make_request(self, method: str, url: str, **kwargs: Any) -> Dict[str, Any]:
        """Make an HTTP request with automatic 401 retry.

        Args:
            method: HTTP method (e.g. 'GET', 'POST').
            url: The full request URL.
            **kwargs: Additional keyword arguments passed to requests.Session.request.

        Returns:
            The parsed JSON response as a dict, or an empty dict if the
            response body is empty.

        Raises:
            Exception: If the response status code is >= 400 (after one retry
                on 401).
        """
        response = self.session.request(method, url, **kwargs)

        if response.status_code == 401:
            self._refresh_token()
            response = self.session.request(method, url, **kwargs)

        if response.status_code >= 400:
            raise Exception(
                f"Request failed with status {response.status_code}: {response.text}"
            )

        return response.json() if response.text else {}

    def _list_all(
        self, url: str, result_key: str, page_size: int = 100
    ) -> List[Dict[str, Any]]:
        """Generic paginated list helper.

        Fetches all pages of a paginated list endpoint and returns the
        combined results.

        Args:
            url: The list endpoint URL.
            result_key: The JSON key that contains the list of items in
                each response.
            page_size: Number of items per page (default 100).

        Returns:
            A list of all items across all pages.
        """
        items: List[Dict[str, Any]] = []
        params: Dict[str, Any] = {"pageSize": page_size}

        while True:
            data = self._make_request("GET", url, params=params)
            items.extend(data.get(result_key, []))
            next_page = data.get("nextPageToken")
            if not next_page:
                break
            params["pageToken"] = next_page

        return items

    # ── Evaluations ──────────────────────────────────────────────────────

    def list_evaluations(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all evaluations for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of evaluation resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(f"{BASE_URL}/{parent}/evaluations", "evaluations")

    def get_evaluation(self, name: str) -> Dict[str, Any]:
        """Get a single evaluation by its full resource name.

        Args:
            name: Full resource name of the evaluation.

        Returns:
            The evaluation resource dict.
        """
        return self._make_request("GET", f"{BASE_URL}/{name}")

    def create_evaluation(
        self, parent: str, body: Dict[str, Any], evaluation_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new evaluation.

        Args:
            parent: Parent resource name
                (projects/{p}/locations/{l}/apps/{a}).
            body: The evaluation resource body.
            evaluation_id: Optional client-assigned evaluation ID.

        Returns:
            The created evaluation resource dict.
        """
        params = {}
        if evaluation_id is not None:
            params["evaluationId"] = evaluation_id
        return self._make_request(
            "POST", f"{BASE_URL}/{parent}/evaluations", json=body, params=params
        )

    # ── Evaluation Datasets ──────────────────────────────────────────────

    def list_evaluation_datasets(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all evaluation datasets for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of evaluation dataset resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(
            f"{BASE_URL}/{parent}/evaluationDatasets", "evaluationDatasets"
        )

    def get_evaluation_dataset(self, name: str) -> Dict[str, Any]:
        """Get a single evaluation dataset by its full resource name.

        Args:
            name: Full resource name of the evaluation dataset.

        Returns:
            The evaluation dataset resource dict.
        """
        return self._make_request("GET", f"{BASE_URL}/{name}")

    def create_evaluation_dataset(
        self, parent: str, body: Dict[str, Any], dataset_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new evaluation dataset.

        Args:
            parent: Parent resource name
                (projects/{p}/locations/{l}/apps/{a}).
            body: The evaluation dataset resource body.
            dataset_id: Optional client-assigned dataset ID.

        Returns:
            The created evaluation dataset resource dict.
        """
        params = {}
        if dataset_id is not None:
            params["evaluationDatasetId"] = dataset_id
        return self._make_request(
            "POST",
            f"{BASE_URL}/{parent}/evaluationDatasets",
            json=body,
            params=params,
        )

    # ── Tools ────────────────────────────────────────────────────────────

    def list_tools(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all tools for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of tool resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(f"{BASE_URL}/{parent}/tools", "tools")

    def get_tool(self, name: str) -> Dict[str, Any]:
        """Get a single tool by its full resource name.

        Args:
            name: Full resource name of the tool.

        Returns:
            The tool resource dict.
        """
        return self._make_request("GET", f"{BASE_URL}/{name}")

    # ── Evaluation Runs ──────────────────────────────────────────────────

    def list_evaluation_runs(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all evaluation runs for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of evaluation run resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(f"{BASE_URL}/{parent}/evaluationRuns", "evaluationRuns")

    def get_evaluation_run(self, name: str) -> Dict[str, Any]:
        """Get a single evaluation run by its full resource name.

        Args:
            name: Full resource name of the evaluation run.

        Returns:
            The evaluation run resource dict.
        """
        return self._make_request("GET", f"{BASE_URL}/{name}")

    # ── Evaluation Results ───────────────────────────────────────────────

    def list_evaluation_results(
        self, evaluation_name: str
    ) -> List[Dict[str, Any]]:
        """List all results for a given evaluation.

        Args:
            evaluation_name: Full resource name of the evaluation
                (e.g. projects/P/locations/L/apps/A/evaluations/E).

        Returns:
            A list of evaluation result resource dicts.
        """
        return self._list_all(f"{BASE_URL}/{evaluation_name}/results", "results")

    # ── Evaluation Expectations ──────────────────────────────────────────

    def list_evaluation_expectations(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all evaluation expectations for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of evaluation expectation resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(
            f"{BASE_URL}/{parent}/evaluationExpectations", "evaluationExpectations"
        )

    # ── Agents ───────────────────────────────────────────────────────────

    def list_agents(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all agents for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of agent resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(f"{BASE_URL}/{parent}/agents", "agents")

    def get_agent(self, name: str) -> Dict[str, Any]:
        """Get a single agent by its full resource name.

        Args:
            name: Full resource name of the agent.

        Returns:
            The agent resource dict.
        """
        return self._make_request("GET", f"{BASE_URL}/{name}")

    # ── Conversations ────────────────────────────────────────────────────

    def list_conversations(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all conversations for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of conversation resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(f"{BASE_URL}/{parent}/conversations", "conversations")

    def get_conversation(self, name: str) -> Dict[str, Any]:
        """Get a single conversation by its full resource name.

        Args:
            name: Full resource name of the conversation.

        Returns:
            The conversation resource dict.
        """
        return self._make_request("GET", f"{BASE_URL}/{name}")

    # ── Guardrails ───────────────────────────────────────────────────────

    def list_guardrails(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all guardrails for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of guardrail resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(f"{BASE_URL}/{parent}/guardrails", "guardrails")

    # ── Examples ─────────────────────────────────────────────────────────

    def list_examples(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all examples for an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of example resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(f"{BASE_URL}/{parent}/examples", "examples")

    # ── App Versions ─────────────────────────────────────────────────────

    def list_app_versions(
        self, project: str, location: str, app: str
    ) -> List[Dict[str, Any]]:
        """List all versions of an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            A list of app version resource dicts.
        """
        parent = build_parent(project, location, app)
        return self._list_all(f"{BASE_URL}/{parent}/versions", "versions")

    def create_app_version(
        self, project: str, location: str, app: str, body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create a new version of an app.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.
            body: The app version resource body.

        Returns:
            The created app version resource dict.
        """
        parent = build_parent(project, location, app)
        return self._make_request("POST", f"{BASE_URL}/{parent}/versions", json=body)

    # ── App Export / Import ──────────────────────────────────────────────

    def export_app(
        self, project: str, location: str, app: str
    ) -> Dict[str, Any]:
        """Export an app as a native blob.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.

        Returns:
            The export operation / blob response dict.
        """
        parent = build_parent(project, location, app)
        return self._make_request("POST", f"{BASE_URL}/{parent}:export")

    def import_app(
        self, project: str, location: str, app: str, body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Import an app from a native blob.

        Args:
            project: GCP project ID.
            location: GCP location.
            app: GECX application ID.
            body: The import request body containing the blob data.

        Returns:
            The import operation response dict.
        """
        parent = build_parent(project, location, app)
        return self._make_request("POST", f"{BASE_URL}/{parent}:import", json=body)
