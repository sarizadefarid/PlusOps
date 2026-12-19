from django.contrib import admin

from .models import Environment, Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "name", 
        "workspace",
        "status",
        "created_by",
        "created_at",
        "deleted_at",
    )
    list_filter = ("status",)
    search_fields = ("name", "workspace__name", "created_by__email")
    readonly_fields = (
        "id", "workspace", "name", "description", "website_url", "platform",
        "status", "created_by", "created_at", "updated_at", "deleted_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Environment)
class EnvironmentAdmin(admin.ModelAdmin):
    list_display = ("project", "name", "created_at")
    list_filter = ("name",)
    readonly_fields = ("id", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
