from django.urls import path

from .views import (
    EnvironmentComparisonView,
    EventBreakdownView,
    IssueBreakdownView,
    OverviewView,
    ProjectComparisonView,
    TimeSeriesView,
)

app_name = "analytics"
urlpatterns = [
    path("workspaces/<uuid:workspace_id>/analytics/overview/", OverviewView.as_view(), name="overview"),
    path("workspaces/<uuid:workspace_id>/analytics/timeseries/", TimeSeriesView.as_view(), name="timeseries"),
    path("workspaces/<uuid:workspace_id>/analytics/events/", EventBreakdownView.as_view(), name="events"),
    path("workspaces/<uuid:workspace_id>/analytics/issues/", IssueBreakdownView.as_view(), name="issues"),
    path("workspaces/<uuid:workspace_id>/analytics/projects/", ProjectComparisonView.as_view(), name="projects"),
    path("workspaces/<uuid:workspace_id>/analytics/environments/", EnvironmentComparisonView.as_view(), name="environments"),
]
