import json
from io import BytesIO
from unittest.mock import patch

import pandas as pd
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase

from .models import Experiment
from .tasks import TASKS


def fake_classification_setup(
    data=None,
    target=-1,
    fold=10,
    train_size=0.7,
    html=True,
    verbose=True,
    system_log=True,
):
    return data, target, fold, train_size, html, verbose, system_log


class TaskRegistryTests(TestCase):
    def test_primary_fields_are_limited_to_essential_parameters(self):
        self.assertEqual(
            {task.id for task in TASKS},
            {"classification", "regression", "clustering", "anomaly", "time_series"},
        )
        for task in TASKS:
            self.assertGreaterEqual(len(task.primary_fields), 5)
            self.assertLessEqual(len(task.primary_fields), 10)

    @patch(
        "experiments.views.available_tasks",
        return_value=[{"id": task.id, "primary_fields": []} for task in TASKS],
    )
    def test_tasks_endpoint_returns_task_form_definitions(self, _available_tasks):
        response = self.client.get("/api/tasks/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {task["id"] for task in response.json()["tasks"]},
            {"classification", "regression", "clustering", "anomaly", "time_series"},
        )


class ExperimentSetupApiTests(TestCase):
    def post_classification(self, *, setup_parameters=None, file_name="data.csv"):
        return self.client.post(
            "/api/experiments/",
            {
                "name": "Demo",
                "task": "classification",
                "target": "label",
                "setup_parameters": json.dumps(setup_parameters or {"fold": 5}),
                "dataset": SimpleUploadedFile(
                    file_name,
                    b"feature,label\n1,yes\n2,no\n",
                    content_type="application/octet-stream",
                ),
            },
        )

    @patch("experiments.views.setup_experiment")
    @patch("experiments.views.load_setup_function", return_value=fake_classification_setup)
    def test_csv_upload_runs_setup_and_returns_dataset_summary(self, _load_setup, setup):
        response = self.post_classification()

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["status"], Experiment.Status.READY)
        self.assertEqual(response.json()["row_count"], 2)
        self.assertEqual(response.json()["columns"], ["feature", "label"])
        self.assertEqual(response.json()["target"], "label")
        self.assertEqual(response.json()["name"], "Demo")
        setup.assert_called_once()
        experiment = Experiment.objects.get()
        self.assertEqual(experiment.setup_parameters, {"fold": 5})

    @patch("experiments.views.setup_experiment")
    @patch("experiments.views.load_setup_function", return_value=fake_classification_setup)
    def test_parquet_upload_is_accepted(self, _load_setup, _setup):
        data = BytesIO()
        pd.DataFrame({"x": [1], "label": [2]}).to_parquet(data, index=False)
        response = self.client.post(
            "/api/experiments/",
            {
                "task": "classification",
                "target": "label",
                "setup_parameters": '{"fold": 5}',
                "dataset": SimpleUploadedFile("data.parquet", data.getvalue()),
            },
        )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["dataset_name"], "data.parquet")

    @patch("experiments.views.load_setup_function", return_value=fake_classification_setup)
    def test_unknown_advanced_option_is_rejected(self, _load_setup):
        response = self.post_classification(setup_parameters={"not_a_setup_option": True})

        self.assertEqual(response.status_code, 400)
        self.assertIn("Unknown classification setup options", response.json()["error"])
        self.assertFalse(Experiment.objects.exists())

    def test_supervised_task_requires_target(self):
        response = self.client.post(
            "/api/experiments/",
            {
                "task": "classification",
                "setup_parameters": "{}",
                "dataset": SimpleUploadedFile("data.csv", b"x,label\n1,yes\n"),
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("target column", response.json()["error"])

    def test_target_must_be_in_uploaded_dataset(self):
        with patch(
            "experiments.views.load_setup_function",
            return_value=fake_classification_setup,
        ):
            response = self.client.post(
                "/api/experiments/",
                {
                    "task": "classification",
                    "target": "missing",
                    "setup_parameters": '{"fold": 5}',
                    "dataset": SimpleUploadedFile("data.csv", b"x,label\n1,yes\n"),
                },
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("was not found", response.json()["error"])

    def test_non_csv_or_parquet_upload_is_rejected(self):
        response = self.post_classification(file_name="data.xlsx")

        self.assertEqual(response.status_code, 400)
        self.assertIn("Only CSV and Parquet", response.json()["error"])

    @patch("experiments.views.setup_experiment", side_effect=ValueError("Invalid fold value"))
    @patch("experiments.views.load_setup_function", return_value=fake_classification_setup)
    def test_setup_failure_is_reported_and_recorded(self, _load_setup, _setup):
        response = self.post_classification()

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"], "Invalid fold value")
        experiment = Experiment.objects.get()
        self.assertEqual(experiment.status, Experiment.Status.ERROR)
        self.assertEqual(experiment.error_message, "Invalid fold value")

    def test_health_endpoint(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_frontend_sets_csrf_cookie_and_api_requires_token(self):
        client = Client(enforce_csrf_checks=True)
        client.get("/", HTTP_HOST="localhost")
        csrf_token = client.cookies["csrftoken"].value

        blocked = client.post("/api/experiments/", {}, HTTP_HOST="localhost")
        self.assertEqual(blocked.status_code, 403)

        accepted = client.post(
            "/api/experiments/",
            {},
            HTTP_HOST="localhost",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(accepted.status_code, 400)
        self.assertEqual(accepted.json()["error"], "Upload a CSV or Parquet file.")
