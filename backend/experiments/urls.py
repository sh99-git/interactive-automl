from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("tasks/", views.tasks, name="tasks"),
    path("experiments/", views.experiments, name="experiments"),
]
