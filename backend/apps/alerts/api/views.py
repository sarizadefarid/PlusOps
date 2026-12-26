import uuid

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.alerts import selectors, services
from apps.alerts.api.throttles import AlertChannelThrottle
from apps.alerts.api.serializers import (
    AlertDeliverySerializer,
    AlertInstanceSerializer,
    AlertRuleInputSerializer,
    AlertRuleSerializer,
    AlertRuleUpdateSerializer,
    NotificationChannelInputSerializer,
    NotificationChannelSerializer,
    NotificationChannelUpdateSerializer,
)
from apps.alerts.models import AlertInstance, AlertRule
from apps.workspaces.api.views.base import WorkspacePagination
from apps.workspaces.selectors.workspace_selectors import get_workspace_by_id
from apps.workspaces.services.common import require_membership


class AlertsAPIView(APIView):
    def get_workspace(self, request, workspace_id=None):
        workspace_id = workspace_id or request.query_params.get("workspace_id")
        if not workspace_id:
            raise ValidationError({"workspace_id": "This query parameter is required."})
        workspace = get_workspace_by_id(workspace_id=workspace_id)
        if workspace is None:
            raise NotFound("Workspace not found.")
        return workspace

    def authorize(self, request, workspace, permission):
        return require_membership(workspace=workspace, actor=request.user, permission=permission)

    def paginate(self, request, queryset, serializer_class):
        paginator = WorkspacePagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = serializer_class(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)

    @staticmethod
    def _rule_scope_data(request, workspace, *, existing=None):
        data = dict(request.data)
        project_id = data.pop("project_id", None)
        environment_id = data.pop("environment_id", None)
        channel_ids = data.pop("channel_ids", None)
        if existing is not None:
            project = existing.project if "project_id" not in request.data else None
            environment = existing.environment if "environment_id" not in request.data else None
        else:
            project = None
            environment = None
        # Lookups are scoped to the URL's workspace and an unknown ID gets the same
        # validation error as another tenant's ID, so the response never reveals
        # whether a foreign UUID exists (SEC-06).
        if project_id is not None:
            from apps.projects.models import Project
            project = Project.objects.filter(pk=project_id, workspace=workspace).first()
            if project is None:
                raise ValidationError(
                    {"project": "Select an active project in this workspace."}
                )
        elif "project_id" in request.data:
            project = None
        if environment_id is not None:
            from apps.projects.models import Environment
            environment = Environment.objects.filter(
                pk=environment_id, project__workspace=workspace
            ).first()
            if environment is None:
                raise ValidationError(
                    {"environment": "Select an environment from the selected project."}
                )
        elif "environment_id" in request.data:
            environment = None
        return data, project, environment, channel_ids


class AlertRuleListCreateView(AlertsAPIView):
    def get(self, request, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "alert_rule.read")
        rule_status = request.query_params.get("status")
        if rule_status and rule_status not in AlertRule.Status.values:
            raise ValidationError({"status": "Use active, paused, or disabled."})
        queryset = selectors.get_rules(workspace=workspace, status=rule_status)
        return self.paginate(request, queryset, AlertRuleSerializer)

    def post(self, request, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        # Membership first: outsiders get the same 404 before any ID lookup.
        self.authorize(request, workspace, "alert_rule.create")
        serializer = AlertRuleInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data, project, environment, channel_ids = self._rule_scope_data(request, workspace)
        if "project_id" in request.data and request.data["project_id"] is None:
            project = None
        if "environment_id" in request.data and request.data["environment_id"] is None:
            environment = None
        values = {key: value for key, value in serializer.validated_data.items()
                  if key not in ("project_id", "environment_id", "channel_ids")}
        rule = services.create_rule(
            workspace=workspace, actor=request.user, project=project, environment=environment,
            channel_ids=channel_ids or (), **values,
        )
        return Response(AlertRuleSerializer(rule).data, status=status.HTTP_201_CREATED)


class AlertRuleDetailView(AlertsAPIView):
    def get_rule(self, workspace, rule_id):
        rule = selectors.get_rule(workspace=workspace, rule_id=rule_id)
        if rule is None:
            raise NotFound("Alert rule not found.")
        return rule

    def get(self, request, rule_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "alert_rule.read")
        return Response(AlertRuleSerializer(self.get_rule(workspace, rule_id)).data)

    def patch(self, request, rule_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "alert_rule.update")
        rule = self.get_rule(workspace, rule_id)
        serializer = AlertRuleUpdateSerializer(rule, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data, project, environment, channel_ids = self._rule_scope_data(request, workspace, existing=rule)
        changes = {key: value for key, value in serializer.validated_data.items()
                   if key not in ("project_id", "environment_id", "channel_ids")}
        if "project_id" not in request.data:
            project = ...
        if "environment_id" not in request.data:
            environment = ...
        rule = services.update_rule(
            rule=rule, actor=request.user, project=project, environment=environment,
            channel_ids=channel_ids, **changes,
        )
        return Response(AlertRuleSerializer(rule).data)

    def delete(self, request, rule_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "alert_rule.read")
        rule = self.get_rule(workspace, rule_id)
        services.delete_rule(rule=rule, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AlertRuleActionView(AlertsAPIView):
    action = None

    def post(self, request, rule_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "alert_rule.read")
        rule = selectors.get_rule(workspace=workspace, rule_id=rule_id)
        if rule is None:
            raise NotFound("Alert rule not found.")
        rule = services.change_rule_status(rule=rule, actor=request.user, action=self.action)
        return Response(AlertRuleSerializer(rule).data)


class PauseAlertRuleView(AlertRuleActionView):
    action = "paused"


class ActivateAlertRuleView(AlertRuleActionView):
    action = "active"


class DisableAlertRuleView(AlertRuleActionView):
    action = "disabled"


class AlertInstanceListView(AlertsAPIView):
    def get(self, request, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "alert_instance.read")
        instance_status = request.query_params.get("status")
        if instance_status and instance_status not in AlertInstance.Status.values:
            raise ValidationError({"status": "Use firing or resolved."})
        queryset = selectors.get_instances(workspace=workspace, status=instance_status)
        rule_id = request.query_params.get("rule_id")
        if rule_id:
            try:
                rule_id = uuid.UUID(rule_id)
            except ValueError:
                raise ValidationError({"rule_id": "Must be a valid UUID."})
            queryset = queryset.filter(rule_id=rule_id)
        return self.paginate(request, queryset, AlertInstanceSerializer)


class AlertInstanceDetailView(AlertsAPIView):
    def get(self, request, instance_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "alert_instance.read")
        instance = selectors.get_instance(workspace=workspace, instance_id=instance_id)
        if instance is None:
            raise NotFound("Alert instance not found.")
        return Response(AlertInstanceSerializer(instance).data)


class AlertInstanceDeliveriesView(AlertsAPIView):
    def get(self, request, instance_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "alert_instance.read")
        instance = selectors.get_instance(workspace=workspace, instance_id=instance_id)
        if instance is None:
            raise NotFound("Alert instance not found.")
        return self.paginate(request, selectors.get_deliveries(workspace=workspace, instance=instance), AlertDeliverySerializer)


class NotificationChannelListCreateView(AlertsAPIView):
    throttle_classes = (AlertChannelThrottle,)

    def get(self, request, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "notification_channel.manage")
        return self.paginate(request, selectors.get_channels(workspace=workspace), NotificationChannelSerializer)

    def post(self, request, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "notification_channel.manage")
        serializer = NotificationChannelInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        channel = services.create_channel(workspace=workspace, actor=request.user, **serializer.validated_data)
        data = NotificationChannelSerializer(channel).data
        if channel.signing_secret:
            # Shown once; only rotation issues a new readable value.
            data["signing_secret"] = channel.signing_secret
        return Response(data, status=status.HTTP_201_CREATED)


class NotificationChannelDetailView(AlertsAPIView):
    throttle_classes = (AlertChannelThrottle,)

    def get_channel(self, workspace, channel_id):
        channel = selectors.get_channel(workspace=workspace, channel_id=channel_id)
        if channel is None:
            raise NotFound("Notification channel not found.")
        return channel

    def patch(self, request, channel_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "notification_channel.manage")
        channel = self.get_channel(workspace, channel_id)
        serializer = NotificationChannelUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        channel = services.update_channel(channel=channel, actor=request.user, **serializer.validated_data)
        return Response(NotificationChannelSerializer(channel).data)

    def delete(self, request, channel_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "notification_channel.manage")
        channel = self.get_channel(workspace, channel_id)
        services.disable_channel(channel=channel, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class NotificationChannelRotateSecretView(NotificationChannelDetailView):
    """POST: issue a new webhook signing secret, returned once as signing_secret."""

    http_method_names = ("post", "options")

    def post(self, request, channel_id, workspace_id=None):
        workspace = self.get_workspace(request, workspace_id)
        self.authorize(request, workspace, "notification_channel.manage")
        channel = self.get_channel(workspace, channel_id)
        channel, secret = services.rotate_webhook_secret(channel=channel, actor=request.user)
        data = NotificationChannelSerializer(channel).data
        data["signing_secret"] = secret
        return Response(data)
