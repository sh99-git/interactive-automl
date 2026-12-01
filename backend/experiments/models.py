from django.db import models


class Experiment(models.Model):
    class Status(models.TextChoices):
        SETTING_UP = "setting_up", "Setting up"
        READY = "ready", "Ready"
        ERROR = "error", "Error"

    name = models.CharField(max_length=120)
    task = models.CharField(max_length=40)
    target = models.CharField(max_length=120, blank=True)
    setup_parameters = models.JSONField(default=dict)
    dataset = models.FileField(upload_to="datasets/")
    experiment_path = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SETTING_UP)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class ModelRun(models.Model):
    experiment = models.ForeignKey(Experiment, related_name="models", on_delete=models.CASCADE)
    name = models.CharField(max_length=200)
    model_id = models.CharField(max_length=100)
    artifact_path = models.CharField(max_length=500)
    metrics = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.experiment.name})"
