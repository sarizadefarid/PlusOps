from django.dispatch import Signal


event_ingested = Signal()
issue_reopened = Signal()
issue_priority_changed = Signal()
issue_status_changed = Signal()
