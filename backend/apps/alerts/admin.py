from django.contrib import admin

from apps.alerts.models import (
    AlertDelivery,
    AlertInstance,
    AlertRule,
    NotificationChannel,
)


@admin.register(AlertRule)
class AlertRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "workspace", "rule_type", "severity", "status", "updated_at")
    list_filter = ("status", "rule_type", "severity")
    search_fields = ("name", "workspace__name")
    readonly_fields = tuple(field.name for field in AlertRule._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AlertInstance)
class AlertInstanceAdmin(admin.ModelAdmin):
    list_display = ("rule", "status", "triggered_at", "resolved_at")
    list_filter = ("status", "rule__severity", "rule__rule_type")
    readonly_fields = tuple(field.name for field in AlertInstance._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(NotificationChannel)
class NotificationChannelAdmin(admin.ModelAdmin):
    list_display = ("name", "workspace", "channel_type", "active", "created_at")
    list_filter = ("channel_type", "active")
    search_fields = ("name", "workspace__name", "email")
    exclude = ("webhook_url_encrypted",)
    readonly_fields = tuple(field.name for field in NotificationChannel._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AlertDelivery)
class AlertDeliveryAdmin(admin.ModelAdmin):
    list_display = ("instance", "channel", "status", "attempts", "last_attempt_at", "delivered_at")
    list_filter = ("status", "channel__channel_type")
    readonly_fields = tuple(field.name for field in AlertDelivery._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
