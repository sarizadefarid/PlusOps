from django.urls import path

from .views import (
    IgnoreIssueView,
    IssueActivityView,
    IssueAssignmentView,
    IssueDetailView,
    IssueEventsView,
    IssueListView,
    IssuePriorityView,
    ReopenIssueView,
    ResolveIssueView,
    UnignoreIssueView,
)

app_name = "issues"
urlpatterns = [
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/",
        IssueListView.as_view(),
        name="list",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/",
        IssueDetailView.as_view(),
        name="detail",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/events/",
        IssueEventsView.as_view(),
        name="events",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/activity/",
        IssueActivityView.as_view(),
        name="activity",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/resolve/",
        ResolveIssueView.as_view(),
        name="resolve",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/reopen/",
        ReopenIssueView.as_view(),
        name="reopen",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/ignore/",
        IgnoreIssueView.as_view(),
        name="ignore",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/unignore/",
        UnignoreIssueView.as_view(),
        name="unignore",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/assignment/",
        IssueAssignmentView.as_view(),
        name="assignment",
    ),
    path(
        "workspaces/<uuid:workspace_id>/projects/<uuid:project_id>/issues/<uuid:issue_id>/priority/",
        IssuePriorityView.as_view(),
        name="priority",
    ),
]
