# PyCaret Experiment Setup

A single-page application for configuring PyCaret 3.2 experiments. Select a task, upload a CSV or Parquet dataset, adjust essential setup parameters, and submit optional PyCaret setup options as JSON.

Supported tasks: classification, regression, clustering, anomaly detection, and time series. This application sets up experiments only; it does not train models or produce predictions.

## Development

Requirements: Python 3.10 or 3.11, `uv`, Node.js 22+, and npm.

```bash
uv sync --extra pycaret --group dev
uv run python backend/manage.py migrate
uv run python backend/manage.py runserver
```

In another terminal:

```bash
cd frontend
npm install
npm start
```

The Angular dev server proxies `/api` requests to Django at `http://127.0.0.1:8000`.

## Run with Docker Compose

```bash
docker compose up --build
```

Open `http://127.0.0.1:8000`. Uploaded datasets and experiment setup records are persisted in the `workbench-data` volume. The app binds to localhost and has no authentication; put it behind an authenticated reverse proxy before allowing other people or machines to access it.

## Setup workflow

1. Select one of the supported PyCaret tasks.
2. Upload a CSV or Parquet dataset and choose a target for supervised tasks.
3. Configure the task's Primary parameters or expand Advanced to provide additional PyCaret setup options as JSON.
4. Submit to run and validate PyCaret setup on the server.

The backend API is under `/api/`. `GET /api/tasks/` provides the task-specific form fields, and `POST /api/experiments/` accepts an uploaded dataset and setup configuration.
