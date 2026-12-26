from typing import ClassVar

from apps.events.api.serializers import EventSerializer
from apps.events.models import Event
from apps.issues import selectors, services
from apps.issues.api.serializers import (
    ActivitySerializer,
    AssignmentSerializer,
    IssueFilterSerializer,
    IssueSerializer,
    PrioritySerializer,
    WorkspaceIssueFilterSerializer,
)
from apps.projects.selectors import get_project
from apps.workspaces.api.views.base import WorkspaceAPIView
from django.contrib.auth import get_user_model
from rest_framework.exceptions import NotFound
from rest_framework.response import Response


class IssueBaseView(WorkspaceAPIView):
    def get_issue_or_404(self, workspace_id, project_id, issue_id):
        workspace = self.get_workspace(workspace_id)
        project = get_project(workspace=workspace, project_id=project_id)
        if project is None:
            raise NotFound("Project not found.")
        issue = selectors.get_issue(project=project, issue_id=issue_id)
        if issue is None:
            raise NotFound("Issue not found.")
        return issue


class IssueListView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {"get": "issue.read"}

    def get(self, request, workspace_id, project_id):
        workspace = self.get_workspace(workspace_id)
        project = get_project(workspace=workspace, project_id=project_id)
        if project is None:
            raise NotFound("Project not found.")
        serializer = IssueFilterSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        filters = serializer.validated_data
        return self.paginate(
            selectors.project_issues(project=project, filters=filters), IssueSerializer
        )


class WorkspaceIssueListView(WorkspaceAPIView):
    """Issues across every active project of the workspace."""

    permission_map: ClassVar[dict[str, str]] = {"get": "issue.read"}

    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "issue.read")
        serializer = WorkspaceIssueFilterSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        filters = dict(serializer.validated_data)
        project_id = filters.pop("project_id", None)
        if project_id is not None:
            project = get_project(workspace=workspace, project_id=project_id)
            if project is None:
                raise NotFound("Project not found.")
            filters["project"] = project
        return self.paginate(
            selectors.workspace_issues(workspace=workspace, filters=filters),
            IssueSerializer,
        )


class IssueDetailView(IssueBaseView):
    permission_map: ClassVar[dict[str, str]] = {"get": "issue.read"}

    def get(self, request, workspace_id, project_id, issue_id):
        return Response(
            IssueSerializer(
                self.get_issue_or_404(workspace_id, project_id, issue_id)
            ).data
        )


class IssueEventsView(IssueBaseView):
    permission_map: ClassVar[dict[str, str]] = {"get": "issue.read"}

    def get(self, request, workspace_id, project_id, issue_id):
        issue = self.get_issue_or_404(workspace_id, project_id, issue_id)
        return self.paginate(
            Event.objects.filter(issue=issue).select_related("environment", "project"),
            EventSerializer,
        )


class IssueActivityView(IssueBaseView):
    permission_map: ClassVar[dict[str, str]] = {"get": "issue.read"}

    def get(self, request, workspace_id, project_id, issue_id):
        issue = self.get_issue_or_404(workspace_id, project_id, issue_id)
        return self.paginate(
            issue.activities.select_related("actor"), ActivitySerializer
        )


class IssueActionView(IssueBaseView):
    permission_map: ClassVar[dict[str, str]] = {
        "post": "issue.manage",
        "patch": "issue.manage",
    }
    operation = None

    def post(self, request, workspace_id, project_id, issue_id):
        issue = self.get_issue_or_404(workspace_id, project_id, issue_id)
        return Response(
            IssueSerializer(
                getattr(services, self.operation)(issue=issue, actor=request.user)
            ).data
        )

    def patch(self, request, workspace_id, project_id, issue_id):
        issue = self.get_issue_or_404(workspace_id, project_id, issue_id)
        if self.operation == "assign_issue":
            serializer = AssignmentSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            user_id = serializer.validated_data["assigned_to"]
            user = (
                get_user_model().objects.filter(pk=user_id).first() if user_id else None
            )
            if user_id and user is None:
                raise NotFound("User not found.")
            issue = services.assign_issue(issue=issue, actor=request.user, user=user)
        else:
            serializer = PrioritySerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            issue = services.set_priority(
                issue=issue, actor=request.user, **serializer.validated_data
            )
        return Response(IssueSerializer(issue).data)


class ResolveIssueView(IssueActionView):
    operation = "resolve_issue"


class ReopenIssueView(IssueActionView):
    operation = "reopen_issue"


class IgnoreIssueView(IssueActionView):
    operation = "ignore_issue"


class UnignoreIssueView(IssueActionView):
    operation = "unignore_issue"


class IssueAssignmentView(IssueActionView):
    operation = "assign_issue"


class IssuePriorityView(IssueActionView):
    operation = "set_priority"
