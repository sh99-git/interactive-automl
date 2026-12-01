from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404
from django.urls import include, path, re_path
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def angular_app(request):
    index = Path(settings.BASE_DIR) / "static" / "workbench" / "index.html"
    if not index.is_file():
        raise Http404("Angular app not built. Run the frontend build first.")
    return FileResponse(index.open("rb"), content_type="text/html")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("experiments.urls")),
    re_path(r"^(?!api/|admin/|static/|media/).*$", angular_app),
]
