from typing import ClassVar

from apps.events import selectors, services
from apps.projects import selectors as project_selectors
from apps.workspaces.api.views.base import WorkspaceAPIView
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .throttles import IngestionKeyThrottle
from .serializers import (
    BatchIngestSerializer,
    EventFilterSerializer,
    EventIngestSerializer,
    EventSerializer,
    WorkspaceEventFilterSerializer,
)


class IngestionAuthentication(BaseAuthentication):
    def authenticate(self, request):
        raw = request.headers.get("X-API-Key")
        if not raw:
            return None
        environment = services.authenticate_ingestion_key(raw)
        return (None, environment)


class IngestView(APIView):
    authentication_classes = (IngestionAuthentication,)
    permission_classes = (AllowAny,)
    throttle_classes = (IngestionKeyThrottle,)

    def post(self, request):
        environment = request.auth
        if environment is None:
            from rest_framework.exceptions import AuthenticationFailed

            raise AuthenticationFailed("API key is required.")
        if len(request.body) > services.MAX_BODY_BYTES:
            return Response({"detail": "Request body is too large."}, status=413)
        serializer = EventIngestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event, created = services.ingest_one(
            environment=environment, data=serializer.validated_data
        )
        return Response(
            {
                "status": "accepted" if created else "duplicate",
                "event_id": str(event.pk),
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class BatchIngestView(IngestView):
    def post(self, request):
        environment = request.auth
        if environment is None:
            from rest_framework.exceptions import AuthenticationFailed

            raise AuthenticationFailed("API key is required.")
        if len(request.body) > services.MAX_BODY_BYTES:
            return Response({"detail": "Request body is too large."}, status=413)
        serializer = BatchIngestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        results = services.ingest_batch(
            environment=environment, events=serializer.validated_data["events"]
        )
        return Response({"results": results}, status=200)


class ProjectEventListView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {"get": "project.read"}

    def get(self, request, workspace_id, project_id):
        workspace = self.get_workspace(workspace_id)
        project = project_selectors.get_project(
            workspace=workspace, project_id=project_id
        )
        if project is None:
            raise NotFound("Project not found.")
        serializer = EventFilterSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        filters = serializer.validated_data
        from apps.workspaces.api.views.base import WorkspacePagination

        paginator = WorkspacePagination()
        page = paginator.paginate_queryset(
            selectors.get_project_events(project=project, filters=filters),
            request,
            view=self,
        )
        return paginator.get_paginated_response(EventSerializer(page, many=True).data)


class WorkspaceEventListView(WorkspaceAPIView):
    """Events across every active project of the workspace."""

    permission_map: ClassVar[dict[str, str]] = {"get": "project.read"}

    def get(self, request, workspace_id):
        workspace = self.get_workspace(workspace_id)
        self.authorize(workspace, "project.read")
        serializer = WorkspaceEventFilterSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        filters = dict(serializer.validated_data)
        project_id = filters.pop("project_id", None)
        if project_id is not None:
            project = project_selectors.get_project(
                workspace=workspace, project_id=project_id
            )
            if project is None:
                raise NotFound("Project not found.")
            filters["project"] = project
        return self.paginate(
            selectors.get_workspace_events(workspace=workspace, filters=filters),
            EventSerializer,
        )


class ProjectEventDetailView(WorkspaceAPIView):
    permission_map: ClassVar[dict[str, str]] = {"get": "project.read"}

    def get(self, request, workspace_id, project_id, event_id):
        workspace = self.get_workspace(workspace_id)
        project = project_selectors.get_project(
            workspace=workspace, project_id=project_id
        )
        if project is None:
            raise NotFound("Project not found.")
        event = selectors.get_event(project=project, event_id=event_id)
        if event is None:
            raise NotFound("Event not found.")
        return Response(EventSerializer(event).data)


class ProjectEventStatsView(ProjectEventListView):
    def get(self, request, workspace_id, project_id):
        workspace = self.get_workspace(workspace_id)
        project = project_selectors.get_project(
            workspace=workspace, project_id=project_id
        )
        if project is None:
            raise NotFound("Project not found.")
        return Response(list(selectors.get_project_event_stats(project=project)))
