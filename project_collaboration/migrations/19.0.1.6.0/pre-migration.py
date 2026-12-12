
def migrate(cr, version):
    if not version:
        return

    cr.execute("""
        SELECT column_name
          FROM information_schema.columns
         WHERE table_schema = current_schema()
           AND table_name = 'project_task_item'
           AND column_name IN (
               'progress',
               'manual_progress'
           )
    """)

    columns = {
        row[0]
        for row in cr.fetchall()
    }

    if (
        "progress" in columns
        and "manual_progress" not in columns
    ):
        cr.execute("""
            ALTER TABLE project_task_item
            RENAME COLUMN progress TO manual_progress
        """)
