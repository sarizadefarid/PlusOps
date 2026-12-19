from django.contrib import admin

from .models import Issue, IssueActivity


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "environment", "status", "priority", "occurrence_count", "last_seen")
    list_filter = ("status", "priority", "environment__name")
    search_fields = ("title", "exception_type", "fingerprint")
    readonly_fields = tuple(field.name for field in Issue._meta.fields)


@admin.register(IssueActivity)
class IssueActivityAdmin(admin.ModelAdmin):
    list_display = ("issue", "action", "actor", "created_at")
    readonly_fields = tuple(field.name for field in IssueActivity._meta.fields)
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False
