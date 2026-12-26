from django.urls import path

from .views import (
    ArchiveProjectView,
    DeletedProjectListView,
    EnvironmentAPIKeyView,
    EnvironmentDetailView,
    EnvironmentListView,
    ProjectCollectionView,
    ProjectDetailView,
    RestoreDeletedProjectView,
    RestoreProjectView,
    RevokeEnvironmentAPIKeyView,
    RotateEnvironmentAPIKeyView,
)

app_name = "projects"

urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/projects/",
        ProjectCollectionView.as_view(),
        name="project-list-create",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/deleted/",
        DeletedProjectListView.as_view(),
        name="project-deleted-list",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/",
        ProjectDetailView.as_view(),
        name="project-detail",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/archive/",
        ArchiveProjectView.as_view(),
        name="project-archive",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/restore/",
        RestoreProjectView.as_view(),
        name="project-restore",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/restore-deleted/",
        RestoreDeletedProjectView.as_view(),
        name="project-restore-deleted",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/environments/",
        EnvironmentListView.as_view(),
        name="environment-list",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/environments/<uuid:environment_id>/",
        EnvironmentDetailView.as_view(),
        name="environment-detail",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/environments/<uuid:environment_id>/api-keys/",
        EnvironmentAPIKeyView.as_view(),
        name="api-key-create",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/environments/<uuid:environment_id>/api-keys/rotate/",
        RotateEnvironmentAPIKeyView.as_view(),
        name="api-key-rotate",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/environments/<uuid:environment_id>/api-keys/revoke/",
        RevokeEnvironmentAPIKeyView.as_view(),
        name="api-key-revoke",
    ),
]
