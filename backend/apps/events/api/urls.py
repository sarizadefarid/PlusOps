from django.urls import path

from .views import (
    BatchIngestView,
    IngestView,
    ProjectEventDetailView,
    ProjectEventListView,
    ProjectEventStatsView,
    WorkspaceEventListView,
)

app_name = "events"

urlpatterns = [
    path("ingest/events/", IngestView.as_view(), name="ingest"),
    path("ingest/events/batch/", BatchIngestView.as_view(), name="ingest-batch"),
    path(
        "workspaces/<uuid:workspace_id>/events/",
        WorkspaceEventListView.as_view(),
        name="workspace-list",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/events/",
        ProjectEventListView.as_view(),
        name="list",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/events/stats/",
        ProjectEventStatsView.as_view(),
        name="stats",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/events/<uuid:event_id>/",
        ProjectEventDetailView.as_view(),
        name="detail",
    ),
]
