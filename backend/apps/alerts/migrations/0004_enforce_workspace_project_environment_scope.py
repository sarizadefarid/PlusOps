from django.db import migrations


FORWARD_SQL = """
CREATE FUNCTION plusops_validate_resource_scope() RETURNS trigger AS $$
BEGIN
    IF TG_TABLE_NAME IN ('events_event', 'issues_issue') THEN
        IF NOT EXISTS (
            SELECT 1 FROM projects_environment e
            WHERE e.id = NEW.environment_id AND e.project_id = NEW.project_id
        ) THEN
            RAISE EXCEPTION 'environment must belong to the same project'
                USING ERRCODE = '23514';
        END IF;
    ELSIF TG_TABLE_NAME = 'alerts_alertrule' THEN
        IF NEW.project_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM projects_project p
            WHERE p.id = NEW.project_id AND p.workspace_id = NEW.workspace_id
        ) THEN
            RAISE EXCEPTION 'project must belong to the alert rule workspace'
                USING ERRCODE = '23514';
        END IF;
        IF NEW.environment_id IS NOT NULL AND (
            NEW.project_id IS NULL OR NOT EXISTS (
                SELECT 1 FROM projects_environment e
                WHERE e.id = NEW.environment_id AND e.project_id = NEW.project_id
            )
        ) THEN
            RAISE EXCEPTION 'environment must belong to the alert rule project'
                USING ERRCODE = '23514';
        END IF;
    ELSIF TG_TABLE_NAME = 'projects_environment' THEN
        IF EXISTS (
            SELECT 1 FROM events_event e
            WHERE e.environment_id = NEW.id AND e.project_id <> NEW.project_id
        ) OR EXISTS (
            SELECT 1 FROM issues_issue i
            WHERE i.environment_id = NEW.id AND i.project_id <> NEW.project_id
        ) OR EXISTS (
            SELECT 1 FROM alerts_alertrule r
            WHERE r.environment_id = NEW.id AND r.project_id <> NEW.project_id
        ) THEN
            RAISE EXCEPTION 'environment cannot move away from its existing resource project'
                USING ERRCODE = '23514';
        END IF;
    ELSIF TG_TABLE_NAME = 'projects_project' THEN
        IF EXISTS (
            SELECT 1 FROM alerts_alertrule r
            WHERE r.project_id = NEW.id AND r.workspace_id <> NEW.workspace_id
        ) THEN
            RAISE EXCEPTION 'project cannot move away from an alert rule workspace'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER events_event_scope_guard
BEFORE INSERT OR UPDATE OF project_id, environment_id ON events_event
FOR EACH ROW EXECUTE FUNCTION plusops_validate_resource_scope();
CREATE TRIGGER issues_issue_scope_guard
BEFORE INSERT OR UPDATE OF project_id, environment_id ON issues_issue
FOR EACH ROW EXECUTE FUNCTION plusops_validate_resource_scope();
CREATE TRIGGER alerts_alertrule_scope_guard
BEFORE INSERT OR UPDATE OF workspace_id, project_id, environment_id ON alerts_alertrule
FOR EACH ROW EXECUTE FUNCTION plusops_validate_resource_scope();
CREATE TRIGGER projects_environment_scope_guard
BEFORE UPDATE OF project_id ON projects_environment
FOR EACH ROW EXECUTE FUNCTION plusops_validate_resource_scope();
CREATE TRIGGER projects_project_workspace_guard
BEFORE UPDATE OF workspace_id ON projects_project
FOR EACH ROW EXECUTE FUNCTION plusops_validate_resource_scope();
"""

REVERSE_SQL = """
DROP TRIGGER IF EXISTS alerts_alertrule_scope_guard ON alerts_alertrule;
DROP TRIGGER IF EXISTS projects_project_workspace_guard ON projects_project;
DROP TRIGGER IF EXISTS projects_environment_scope_guard ON projects_environment;
DROP TRIGGER IF EXISTS issues_issue_scope_guard ON issues_issue;
DROP TRIGGER IF EXISTS events_event_scope_guard ON events_event;
DROP FUNCTION IF EXISTS plusops_validate_resource_scope();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("alerts", "0003_remove_notificationchannel_alert_channel_type_configuration_valid_and_more"),
        ("events", "0002_event_issue"),
        ("issues", "0001_initial"),
        ("projects", "0003_remove_project_project_workspace_name_uniq_and_more"),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
