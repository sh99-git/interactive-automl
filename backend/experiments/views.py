import json
import logging
from typing import Any

import pandas as pd
from django.core.files.uploadedfile import UploadedFile
from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .models import Experiment
from .pycaret_service import MAX_UPLOAD_BYTES, read_dataset, setup_experiment
from .tasks import (
    TaskUnavailableError,
    available_tasks,
    get_task,
    load_setup_function,
    setup_parameter_names,
)

logger = logging.getLogger(__name__)


def _experiment_json(
    experiment: Experiment,
    *,
    row_count: int,
    columns: list[str],
) -> dict[str, Any]:
    return {
        "id": experiment.pk,
        "name": experiment.name,
        "task": experiment.task,
        "target": experiment.target,
        "setup_parameters": experiment.setup_parameters,
        "status": experiment.status,
        "error_message": experiment.error_message,
        "created_at": experiment.created_at.isoformat(),
        "dataset_name": experiment.dataset.name.rsplit("/", 1)[-1],
        "row_count": row_count,
        "columns": columns,
    }


def _parse_object(value: str, label: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(f"{label} must be valid JSON.") from error
    if not isinstance(parsed, dict):
        raise ValueError(f"{label} must be a JSON object.")
    return parsed


def _upload_error(upload: UploadedFile | None) -> str | None:
    if upload is None:
        return "Upload a CSV or Parquet file."
    if not upload.name.lower().endswith((".csv", ".parquet", ".pq")):
        return "Only CSV and Parquet files are supported."
    if upload.size > MAX_UPLOAD_BYTES:
        return "Datasets must be 100 MB or smaller."
    return None


@require_GET
def health(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


@require_GET
def tasks(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"tasks": available_tasks()})


@require_POST
def experiments(request: HttpRequest) -> JsonResponse:
    upload = request.FILES.get("dataset")
    error = _upload_error(upload)
    if error:
        return JsonResponse({"error": error}, status=400)

    try:
        setup_parameters = _parse_object(
            request.POST.get("setup_parameters", "{}"), "Setup options"
        )
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)

    task_id = request.POST.get("task", "")
    target = request.POST.get("target", "").strip()
    try:
        task = get_task(task_id)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)

    if task.target_required and not target:
        return JsonResponse({"error": "Select a target column for this task."}, status=400)
    if not task.target_required and target:
        return JsonResponse(
            {"error": "This task does not use a target column."},
            status=400,
        )
    if "target" in setup_parameters:
        return JsonResponse(
            {"error": "Set the target using the target field, not setup options."},
            status=400,
        )

    try:
        frame = read_dataset(upload)
    except (ImportError, OSError, ValueError, pd.errors.ParserError) as error:
        return JsonResponse({"error": f"Could not read dataset: {error}"}, status=400)

    if target and target not in frame.columns:
        return JsonResponse(
            {"error": f"Target column '{target}' was not found in the uploaded dataset."},
            status=400,
        )

    try:
        setup_function = load_setup_function(task.id)
    except TaskUnavailableError as error:
        return JsonResponse({"error": str(error)}, status=503)

    allowed_names = setup_parameter_names(setup_function)
    invalid_parameters = set(setup_parameters) - allowed_names
    if invalid_parameters:
        return JsonResponse(
            {"error": f"Unknown {task.id} setup options: {sorted(invalid_parameters)}"},
            status=400,
        )

    upload.seek(0)
    experiment = Experiment.objects.create(
        name=request.POST.get("name", "").strip() or upload.name.rsplit(".", 1)[0],
        task=task.id,
        target=target,
        setup_parameters=setup_parameters,
        dataset=upload,
        status=Experiment.Status.SETTING_UP,
    )
    try:
        setup_experiment(task.id, frame, target, setup_parameters)
    except Exception as error:
        logger.exception("PyCaret setup failed for experiment %s", experiment.pk)
        experiment.status = Experiment.Status.ERROR
        experiment.error_message = str(error)
        experiment.save(update_fields=["status", "error_message", "updated_at"])
        return JsonResponse(
            {
                "error": str(error),
                "experiment": _experiment_json(
                    experiment,
                    row_count=len(frame),
                    columns=list(frame.columns),
                ),
            },
            status=422,
        )

    experiment.status = Experiment.Status.READY
    experiment.save(update_fields=["status", "updated_at"])
    return JsonResponse(
        _experiment_json(experiment, row_count=len(frame), columns=list(frame.columns)),
        status=201,
    )
