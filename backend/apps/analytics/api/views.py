from typing import ClassVar

from apps.analytics import selectors, services
from apps.analytics.api.serializers import AnalyticsQuerySerializer
from apps.projects.models import Environment, Project
from apps.workspaces.api.views.base import WorkspaceAPIView
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView


class AnalyticsView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {"get": "analytics.read"}

    def get_scope(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        serializer = AnalyticsQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        project_id = data.get("project_id")
        environment_id = data.get("environment_id")
        if project_id and not Project.objects.filter(pk=project_id, workspace=workspace, deleted_at__isnull=True).exists():
            raise NotFound("Project not found.")
        if environment_id and not Environment.objects.filter(pk=environment_id, project__workspace=workspace, project__deleted_at__isnull=True, **({"project_id": project_id} if project_id else {})).exists():
            raise NotFound("Environment not found.")
        return workspace, data


class OverviewView(AnalyticsView):
    def get(self, request, workspace_id):
        workspace, data = self.get_scope(request, workspace_id)
        data.pop("interval", None)
        return Response(services.get_overview(workspace=workspace, **data))


class TimeSeriesView(AnalyticsView):
    def get(self, request, workspace_id):
        workspace, data = self.get_scope(request, workspace_id)
        interval = data.pop("interval", "day")
        start, end = data.pop("start", None), data.pop("end", None)
        return Response(services.get_timeseries(workspace=workspace, interval=interval, start=start, end=end, **data))


class EventBreakdownView(AnalyticsView):
    def get(self, request, workspace_id):
        workspace, data = self.get_scope(request, workspace_id)
        data.pop("interval", None)
        return Response(selectors.event_breakdowns(workspace=workspace, **data))


class IssueBreakdownView(AnalyticsView):
    def get(self, request, workspace_id):
        workspace, data = self.get_scope(request, workspace_id)
        return Response(selectors.issue_breakdowns(workspace=workspace, project_id=data.get("project_id"), environment_id=data.get("environment_id")))


class ProjectComparisonView(AnalyticsView):
    def get(self, request, workspace_id):
        workspace, data = self.get_scope(request, workspace_id)
        if data.get("start") or data.get("end"):
            services.validate_range(start=data.get("start"), end=data.get("end"))
        return Response(selectors.project_comparison(workspace=workspace, project_id=data.get("project_id"), start=data.get("start"), end=data.get("end")))


class EnvironmentComparisonView(AnalyticsView):
    def get(self, request, workspace_id):
        workspace, data = self.get_scope(request, workspace_id)
        if data.get("start") or data.get("end"):
            services.validate_range(start=data.get("start"), end=data.get("end"))
        return Response(selectors.environment_comparison(workspace=workspace, project_id=data.get("project_id"), start=data.get("start"), end=data.get("end")))
