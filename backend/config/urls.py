from django.contrib import admin
from django.urls import include, path, re_path

from apps.common.views import spa_index

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.common.urls")),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.clusters.urls")),
    path("api/", include("apps.triage.urls")),
    path("api/", include("apps.replay.urls")),
    path("api/", include("apps.audit.urls")),
    path("api/", include("apps.licensing.urls")),
    re_path(r"^(?!api/|admin/|static/).*$", spa_index, name="spa"),
]
