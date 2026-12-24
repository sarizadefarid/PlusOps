from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.projects import selectors, services
from apps.projects.api.serializers import (
    APIKeyCreatedSerializer,
    APIKeyMetadataSerializer,
    EnvironmentSerializer,
    ProjectCreateSerializer,
    ProjectListQuerySerializer,
    ProjectSerializer,
    ProjectUpdateSerializer,
)
from apps.workspaces.api.views.base import WorkspaceAPIView


class ProjectCollectionView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {
        "get": "project.read",
        "post": "project.create",
    }

    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "project.read")
        include_archived = (
            request.query_params.get("include_archived", "false").lower() == "true"
        )
        query = ProjectListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        queryset = selectors.get_workspace_projects(
            workspace=workspace,
            include_archived=include_archived,
            search=query.validated_data.get("search"),
        )
        return self.paginate(queryset, ProjectSerializer)

    def post(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        serializer = ProjectCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project, plaintext_keys = services.create_project(
            workspace=workspace, actor=request.user, **serializer.validated_data
        )
        project = selectors.get_project(workspace=workspace, project_id=project.pk)
        return Response(
            {
                "project": ProjectSerializer(project).data,
                "api_keys": [
                    {"environment": environment, "key": key}
                    for environment, key in plaintext_keys.items()
                ],
            },
            status=status.HTTP_201_CREATED,
        )


class DeletedProjectListView(WorkspaceAPIView):
    """Soft-deleted projects. Deleting and restoring both need workspace.update,
    so listing the deleted ones needs the same permission."""

    permission_map: ClassVar[dict[str, str]] = {"get": "workspace.update"}
    # Listing is a read, so it stays available on a suspended workspace;
    # restoring is still rejected there by the service.
    allow_suspended = True

    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "workspace.update", allow_suspended=True)
        query = ProjectListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        queryset = selectors.get_deleted_workspace_projects(
            workspace=workspace, search=query.validated_data.get("search")
        )
        return self.paginate(queryset, ProjectSerializer)


class ProjectDetailView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {
        "get": "project.read",
        "patch": "workspace.update",
        "delete": "workspace.update",
    }

    def _get_project(self, workspace_id, project_id, *, include_deleted=False):
        workspace = self.get_workspace(workspace_id)
        project = selectors.get_project(
            workspace=workspace,
            project_id=project_id,
            include_archived=True,
            include_deleted=include_deleted,
        )
        if project is None:
            raise NotFound("Project not found.")
        return project

    def get(self, request, workspace_id, project_id):
        project = self._get_project(workspace_id, project_id)
        self.authorize(project.workspace, "project.read")
        return Response(ProjectSerializer(project).data)

    def patch(self, request, workspace_id, project_id):
        project = self._get_project(workspace_id, project_id)
        serializer = ProjectUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        project = services.update_project(
            project=project, actor=request.user, **serializer.validated_data
        )
        project = selectors.get_project(
            workspace=project.workspace, project_id=project.pk
        )
        return Response(ProjectSerializer(project).data)

    def delete(self, request, workspace_id, project_id):
        project = self._get_project(workspace_id, project_id)
        services.soft_delete_project(project=project, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectLifecycleView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {"post": "workspace.update"}
    action = None
    include_deleted = False

    def post(self, request, workspace_id, project_id):
        workspace = self.get_workspace(workspace_id)
        project = selectors.get_project(
            workspace=workspace,
            project_id=project_id,
            include_archived=True,
            include_deleted=self.include_deleted,
        )
        if project is None:
            raise NotFound("Project not found.")
        project = getattr(services, self.action)(project=project, actor=request.user)
        if project.deleted_at is None:
            project = selectors.get_project(
                workspace=workspace, project_id=project.pk, include_archived=True
            )
        return Response(ProjectSerializer(project).data)


class ArchiveProjectView(ProjectLifecycleView):
    action = "archive_project"


class RestoreProjectView(ProjectLifecycleView):
    action = "restore_project"


class RestoreDeletedProjectView(ProjectLifecycleView):
    action = "restore_deleted_project"
    include_deleted = True


class EnvironmentListView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {"get": "project.read"}

    def get(self, request, workspace_id, project_id):
        workspace = self.get_workspace(workspace_id)
        project = selectors.get_project(
            workspace=workspace, project_id=project_id, include_archived=True
        )
        if project is None:
            raise NotFound("Project not found.")
        self.authorize(workspace, "project.read")
        return Response(
            EnvironmentSerializer(
                selectors.get_project_environments(project=project), many=True
            ).data
        )


class EnvironmentDetailView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {"get": "project.read"}

    def get(self, request, workspace_id, project_id, environment_id):
        workspace = self.get_workspace(workspace_id)
        project = selectors.get_project(
            workspace=workspace, project_id=project_id, include_archived=True
        )
        if project is None:
            raise NotFound("Project not found.")
        environment = selectors.get_environment(
            project=project, environment_id=environment_id
        )
        if environment is None:
            raise NotFound("Environment not found.")
        environment = selectors.get_project_environments(project=project).get(
            pk=environment.pk
        )
        self.authorize(workspace, "project.read")
        return Response(EnvironmentSerializer(environment).data)


class EnvironmentAPIKeyView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {"post": "workspace.update"}
    operation = "create_api_key"

    def post(self, request, workspace_id, project_id, environment_id):
        environment = self._get_environment(workspace_id, project_id, environment_id)
        result = getattr(services, self.operation)(
            environment=environment, actor=request.user
        )
        if result is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        api_key, plaintext = result
        return Response(
            APIKeyCreatedSerializer(
                {
                    "id": api_key.pk,
                    "environment_id": api_key.environment_id,
                    "key": plaintext,
                    "created_at": api_key.created_at,
                }
            ).data,
            status=status.HTTP_201_CREATED
            if self.operation == "create_api_key"
            else status.HTTP_200_OK,
        )

    def _get_environment(self, workspace_id, project_id, environment_id):
        workspace = self.get_workspace(workspace_id)
        project = selectors.get_project(workspace=workspace, project_id=project_id)
        if project is None:
            raise NotFound("Project not found.")
        environment = selectors.get_environment(
            project=project, environment_id=environment_id
        )
        if environment is None:
            raise NotFound("Environment not found.")
        return environment


class RotateEnvironmentAPIKeyView(EnvironmentAPIKeyView):
    operation = "rotate_api_key"


class RevokeEnvironmentAPIKeyView(EnvironmentAPIKeyView):
    operation = "revoke_api_key"

    def post(self, request, workspace_id, project_id, environment_id):
        environment = self._get_environment(workspace_id, project_id, environment_id)
        api_key = services.revoke_api_key(environment=environment, actor=request.user)
        if api_key is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(APIKeyMetadataSerializer(api_key).data)
