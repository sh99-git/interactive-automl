from dataclasses import dataclass
from collections.abc import Callable
from importlib import import_module
from inspect import Parameter, signature
from typing import Any, Literal


@dataclass(frozen=True)
class SetupField:
    name: str
    label: str
    type: Literal["number", "boolean", "select"]
    default: Any
    minimum: int | float | None = None
    maximum: int | float | None = None
    step: int | float | None = None
    choices: tuple[tuple[Any, str], ...] = ()

    def as_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "name": self.name,
            "label": self.label,
            "type": self.type,
            "default": self.default,
        }
        if self.minimum is not None:
            result["minimum"] = self.minimum
        if self.maximum is not None:
            result["maximum"] = self.maximum
        if self.step is not None:
            result["step"] = self.step
        if self.choices:
            result["choices"] = [{"value": value, "label": label} for value, label in self.choices]
        return result


@dataclass(frozen=True)
class Task:
    id: str
    label: str
    module: str
    target_required: bool
    description: str
    primary_fields: tuple[SetupField, ...]


def _number(
    name: str,
    label: str,
    default: int | float,
    *,
    minimum: int | float | None = None,
    maximum: int | float | None = None,
    step: int | float | None = None,
) -> SetupField:
    return SetupField(name, label, "number", default, minimum, maximum, step)


def _boolean(name: str, label: str, default: bool = False) -> SetupField:
    return SetupField(name, label, "boolean", default)


def _select(
    name: str,
    label: str,
    default: Any,
    choices: tuple[tuple[Any, str], ...],
) -> SetupField:
    return SetupField(name, label, "select", default, choices=choices)


_NORMALIZE_METHODS = (
    ("zscore", "Z-score"),
    ("minmax", "Min-max"),
    ("maxabs", "Max absolute"),
    ("robust", "Robust"),
)
_FOLD_STRATEGIES = (
    ("kfold", "K-fold"),
    ("stratifiedkfold", "Stratified K-fold"),
)
_UNSUPERVISED_FIELDS = (
    _number("max_encoding_ohe", "One-hot encoding category limit", -1, minimum=-1),
    _boolean("normalize", "Normalize features"),
    _select("normalize_method", "Normalization method", "zscore", _NORMALIZE_METHODS),
    _boolean("transformation", "Transform features"),
    _boolean("remove_outliers", "Remove outliers"),
    _boolean("remove_multicollinearity", "Remove multicollinearity"),
    _boolean("pca", "Apply PCA"),
    _number("session_id", "Random seed", 42, minimum=0),
    _number("n_jobs", "Parallel jobs", 1, minimum=1),
)

TASKS = (
    Task(
        "classification",
        "Classification",
        "classification",
        True,
        "Predict a categorical target.",
        (
            _number(
                "train_size", "Training data proportion", 0.7, minimum=0.1, maximum=0.9, step=0.05
            ),
            _number("fold", "Cross-validation folds", 10, minimum=2, maximum=20, step=1),
            _select(
                "fold_strategy", "Cross-validation strategy", "stratifiedkfold", _FOLD_STRATEGIES
            ),
            _number("max_encoding_ohe", "One-hot encoding category limit", 25, minimum=-1),
            _boolean("normalize", "Normalize features"),
            _select("normalize_method", "Normalization method", "zscore", _NORMALIZE_METHODS),
            _boolean("transformation", "Transform features"),
            _boolean("remove_outliers", "Remove outliers"),
            _boolean("fix_imbalance", "Balance class frequencies"),
            _number("session_id", "Random seed", 42, minimum=0),
        ),
    ),
    Task(
        "regression",
        "Regression",
        "regression",
        True,
        "Predict a numeric target.",
        (
            _number(
                "train_size", "Training data proportion", 0.7, minimum=0.1, maximum=0.9, step=0.05
            ),
            _number("fold", "Cross-validation folds", 10, minimum=2, maximum=20, step=1),
            _select("fold_strategy", "Cross-validation strategy", "kfold", _FOLD_STRATEGIES),
            _number("max_encoding_ohe", "One-hot encoding category limit", 25, minimum=-1),
            _boolean("normalize", "Normalize features"),
            _select("normalize_method", "Normalization method", "zscore", _NORMALIZE_METHODS),
            _boolean("transformation", "Transform features"),
            _boolean("remove_outliers", "Remove outliers"),
            _boolean("transform_target", "Transform target"),
            _number("session_id", "Random seed", 42, minimum=0),
        ),
    ),
    Task(
        "clustering",
        "Clustering",
        "clustering",
        False,
        "Discover groups without a target column.",
        _UNSUPERVISED_FIELDS,
    ),
    Task(
        "anomaly",
        "Anomaly detection",
        "anomaly",
        False,
        "Find unusual observations without a target column.",
        _UNSUPERVISED_FIELDS,
    ),
    Task(
        "time_series",
        "Time series",
        "time_series",
        True,
        "Prepare a forecasting experiment.",
        (
            _number("fh", "Forecast horizon", 1, minimum=1, maximum=365, step=1),
            _number("fold", "Cross-validation folds", 3, minimum=2, maximum=10, step=1),
            _select(
                "fold_strategy",
                "Cross-validation strategy",
                "expanding",
                (("expanding", "Expanding window"), ("sliding", "Sliding window")),
            ),
            _select(
                "seasonal_period",
                "Seasonal period",
                None,
                ((None, "Automatic"), (4, "4"), (7, "7"), (12, "12"), (52, "52")),
            ),
            _select(
                "numeric_imputation_target",
                "Target missing-value handling",
                None,
                ((None, "None"), ("linear", "Linear"), ("mean", "Mean"), ("median", "Median")),
            ),
            _select(
                "numeric_imputation_exogenous",
                "Feature missing-value handling",
                None,
                ((None, "None"), ("linear", "Linear"), ("mean", "Mean"), ("median", "Median")),
            ),
            _number("session_id", "Random seed", 42, minimum=0),
            _number("n_jobs", "Parallel jobs", 1, minimum=1),
        ),
    ),
)
TASK_BY_ID = {task.id: task for task in TASKS}


class TaskUnavailableError(Exception):
    pass


def get_task(task_id: str) -> Task:
    try:
        return TASK_BY_ID[task_id]
    except KeyError as error:
        raise ValueError(f"Unknown PyCaret task: {task_id}") from error


def load_setup_function(task_id: str) -> Callable[..., Any]:
    task = get_task(task_id)
    try:
        module = import_module(f"pycaret.{task.module}")
    except ImportError as error:
        raise TaskUnavailableError(f"PyCaret task modules are unavailable: {error}") from error

    setup = getattr(module, "setup", None)
    if not callable(setup):
        raise TaskUnavailableError(
            f"{task.label} is not available in the installed PyCaret distribution."
        )
    return setup


def setup_parameter_names(setup_function: Callable[..., Any]) -> set[str]:
    return {
        name
        for name, parameter in signature(setup_function).parameters.items()
        if name not in {"data", "data_func", "target"}
        and parameter.kind not in {Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD}
    }


def available_tasks() -> list[dict[str, Any]]:
    result = []
    for task in TASKS:
        details: dict[str, Any] = {
            "id": task.id,
            "label": task.label,
            "description": task.description,
            "target_required": task.target_required,
            "primary_fields": [field.as_dict() for field in task.primary_fields],
            "available": True,
        }
        try:
            details["setup_parameter_names"] = sorted(
                setup_parameter_names(load_setup_function(task.id))
            )
        except TaskUnavailableError as error:
            details["available"] = False
            details["error"] = str(error)
            details["setup_parameter_names"] = []
        result.append(details)
    return result
