
from pathlib import Path
from lxml import etree


ROOT = Path(
    "custom-addons/project_collaboration"
)

EXPECTED_RECORDS = {
    "views/task_tag_views.xml": {
        "view_project_task_tag_list",
        "view_project_task_tag_form",
        "action_project_task_tags",
    },
    "views/project_kanban_views.xml": {
        "view_project_workspace_kanban",
    },
    "views/task_kanban_views.xml": {
        "view_project_task_item_kanban",
    },
}

errors = []

for relative_path, expected_ids in EXPECTED_RECORDS.items():
    path = ROOT / relative_path

    print(f"\nChecking: {relative_path}")

    if not path.exists():
        errors.append(f"Missing file: {path}")
        continue

    try:
        document = etree.parse(str(path))

    except etree.XMLSyntaxError as exc:
        errors.append(f"Invalid XML: {path}: {exc}")
        continue

    actual_ids = set(
        document.xpath("//record/@id")
    )

    missing_ids = expected_ids - actual_ids

    for record_id in sorted(expected_ids):
        if record_id in actual_ids:
            print(f"  OK: {record_id}")
        else:
            print(f"  MISSING: {record_id}")

    if missing_ids:
        errors.append(
            f"{relative_path}: "
            f"Missing records {sorted(missing_ids)}"
        )


task_kanban_path = (
    ROOT / "views/task_kanban_views.xml"
)

if task_kanban_path.exists():
    document = etree.parse(str(task_kanban_path))

    declared_fields = set(
        document.xpath("//kanban/field/@name")
    )

    required_fields = {
        "can_start_task",
        "can_close_task",
        "actual_start",
    }

    missing_fields = (
        required_fields - declared_fields
    )

    if missing_fields:
        errors.append(
            "Task Kanban missing fields: "
            f"{sorted(missing_fields)}"
        )


print("\n" + "=" * 60)

if errors:
    print("VALIDATION FAILED")

    for error in errors:
        print(f"ERROR: {error}")

    raise SystemExit(1)

print("ALL REQUIRED VIEW RECORDS PRESENT")
raise SystemExit(0)
