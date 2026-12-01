import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { CommonModule } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';

type FieldValue = string | number | boolean | null;

interface FieldChoice {
  value: FieldValue;
  label: string;
}

interface SetupField {
  name: string;
  label: string;
  type: 'number' | 'boolean' | 'select';
  default: FieldValue;
  minimum?: number;
  maximum?: number;
  step?: number;
  choices?: FieldChoice[];
}

interface TaskInfo {
  id: string;
  label: string;
  description: string;
  target_required: boolean;
  primary_fields: SetupField[];
  setup_parameter_names: string[];
  available: boolean;
  error?: string;
}

interface ExperimentInfo {
  id: number;
  name: string;
  task: string;
  target: string;
  status: string;
  error_message: string;
  dataset_name: string;
  row_count: number;
  columns: string[];
}

function isJsonObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './app.component.html',
})
export class AppComponent {
  private readonly http = inject(HttpClient);

  tasks: TaskInfo[] = [];
  taskId = '';
  experimentName = '';
  target = '';
  primaryValues: Record<string, FieldValue> = {};
  advancedJson = '{}';
  dataset?: File;
  result?: ExperimentInfo;
  busy = false;
  error = '';

  constructor() {
    this.http.get<{ tasks: TaskInfo[] }>('/api/tasks/').subscribe({
      next: (response) => {
        this.tasks = response.tasks;
      },
      error: (error: unknown) => this.showError(error),
    });
  }

  get currentTask(): TaskInfo | undefined {
    return this.tasks.find((task) => task.id === this.taskId);
  }

  onTaskChange(): void {
    this.target = '';
    this.primaryValues = Object.fromEntries(
      (this.currentTask?.primary_fields ?? []).map((field) => [field.name, field.default]),
    );
    this.advancedJson = '{}';
    this.result = undefined;
    this.error = '';
  }

  onDatasetChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.dataset = input.files?.[0];
    this.result = undefined;
    this.error = '';
    if (this.dataset && !/\.(csv|parquet|pq)$/i.test(this.dataset.name)) {
      this.dataset = undefined;
      input.value = '';
      this.error = 'Choose a CSV or Parquet file.';
    } else if (this.dataset && this.dataset.size > 100 * 1024 * 1024) {
      this.dataset = undefined;
      input.value = '';
      this.error = 'Datasets must be 100 MB or smaller.';
    }
  }

  createExperiment(): void {
    const task = this.currentTask;
    this.error = '';
    this.result = undefined;
    if (!task?.available) {
      this.error = task?.error ?? 'Select an available task.';
      return;
    }
    if (!this.dataset) {
      this.error = 'Choose a CSV or Parquet dataset first.';
      return;
    }
    if (task.target_required && !this.target.trim()) {
      this.error = 'Enter the target column for this task.';
      return;
    }

    let advancedOptions: unknown;
    try {
      advancedOptions = JSON.parse(this.advancedJson);
    } catch {
      this.error = 'Advanced setup options must be valid JSON.';
      return;
    }
    if (!isJsonObject(advancedOptions)) {
      this.error = 'Advanced setup options must be a JSON object.';
      return;
    }

    const primaryOptions = Object.fromEntries(
      task.primary_fields.map((field) => [field.name, this.primaryValues[field.name]]),
    );
    const duplicatedOptions = Object.keys(advancedOptions).filter((key) => key in primaryOptions);
    if (duplicatedOptions.length) {
      this.error = `Move ${duplicatedOptions.join(', ')} to the Primary section or remove it from Advanced.`;
      return;
    }

    const form = new FormData();
    form.append('name', this.experimentName);
    form.append('task', task.id);
    form.append('target', this.target.trim());
    form.append('setup_parameters', JSON.stringify({ ...primaryOptions, ...advancedOptions }));
    form.append('dataset', this.dataset);

    this.busy = true;
    this.http.post<ExperimentInfo>('/api/experiments/', form).subscribe({
      next: (experiment) => {
        this.result = experiment;
        this.busy = false;
      },
      error: (error: unknown) => {
        if (error instanceof HttpErrorResponse) {
          this.error = error.error?.error ?? error.message;
          this.result = error.error?.experiment;
        } else {
          this.showError(error);
        }
        this.busy = false;
      },
    });
  }

  private showError(error: unknown): void {
    if (error instanceof HttpErrorResponse) {
      this.error = error.error?.error ?? error.message;
      return;
    }
    this.error = error instanceof Error ? error.message : 'Something went wrong.';
  }
}
