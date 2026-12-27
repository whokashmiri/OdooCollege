from odoo import api
from psycopg2.errors import LockNotAvailable


registry = env.registry
uid = env.uid

lock_verified = False

with registry.cursor() as first_cursor:

    first_env = api.Environment(
        first_cursor,
        uid,
        {},
    )

    first_guard = first_env[
        "project.security.guard"
    ]

    first_guard._acquire()

    print(
        "PASS: Transaction A acquired security guard."
    )

    with registry.cursor() as second_cursor:

        second_env = api.Environment(
            second_cursor,
            uid,
            {},
        )

        second_cursor.execute(
            "SET LOCAL lock_timeout = '500ms'"
        )

        try:

            second_env[
                "project.security.guard"
            ]._acquire()

        except LockNotAvailable:

            lock_verified = True

            print(
                "PASS: Transaction B could not "
                "acquire the locked guard."
            )

        finally:

            second_cursor.rollback()

    first_cursor.rollback()

print(
    "PASS: Transaction A released its lock."
)

with registry.cursor() as third_cursor:

    third_env = api.Environment(
        third_cursor,
        uid,
        {},
    )

    third_cursor.execute(
        "SET LOCAL lock_timeout = '500ms'"
    )

    third_env[
        "project.security.guard"
    ]._acquire()

    print(
        "PASS: A subsequent transaction "
        "acquired the released guard."
    )

    third_cursor.rollback()

print("=" * 60)

print(
    "SECURITY_GUARD_LOCK_OK:",
    lock_verified,
)

print("=" * 60)

if not lock_verified:
    raise SystemExit(1)