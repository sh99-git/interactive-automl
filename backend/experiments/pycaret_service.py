from pathlib import Path
from typing import Any

from django.core.files.uploadedfile import UploadedFile
import pandas as pd

from .tasks import get_task, load_setup_function

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
SUPPORTED_SUFFIXES = {".csv", ".parquet", ".pq"}


def read_dataset(uploaded_file: UploadedFile) -> pd.DataFrame:
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError("Upload a CSV or Parquet file.")

    uploaded_file.seek(0)
    try:
        if suffix == ".csv":
            frame = pd.read_csv(uploaded_file)
        else:
            frame = pd.read_parquet(uploaded_file)
    except Exception as error:
        raise ValueError(f"Unable to parse the uploaded dataset: {error}") from error

    if frame.empty:
        raise ValueError("The uploaded dataset has no rows.")
    if frame.shape[1] == 0:
        raise ValueError("The uploaded dataset has no columns.")

    frame.columns = frame.columns.map(str)
    if not frame.columns.is_unique:
        raise ValueError("The uploaded dataset has duplicate column names.")
    return frame


def setup_experiment(
    task_id: str,
    frame: pd.DataFrame,
    target: str,
    setup_parameters: dict[str, Any],
) -> Any:
    task = get_task(task_id)
    setup_function = load_setup_function(task.id)
    parameters = dict(setup_parameters)
    if task.target_required:
        parameters["target"] = target
    parameters.setdefault("html", False)
    parameters.setdefault("verbose", False)
    parameters.setdefault("system_log", False)
    return setup_function(data=frame, **parameters)
