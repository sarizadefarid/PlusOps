from django.contrib import admin

from .models import Event


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "event_type",
        "category",
        "level",
        "project",
        "environment",
        "received_at",
    )
    list_filter = ("category", "level", "environment__name")
    search_fields = ("event_type", "message", "external_id")
    readonly_fields = tuple(field.name for field in Event._meta.fields)
    ordering = ("-received_at",)
    list_per_page = 50
