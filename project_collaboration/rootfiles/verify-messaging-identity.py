import os

from uuid import uuid4

from odoo import api, Command, SUPERUSER_ID

from odoo.exceptions import UserError

from psycopg2 import IntegrityError

from psycopg2.errors import LockNotAvailable


# ==================================================
# Safety boundary
# ==================================================

if env.cr.dbname != "odoo_pc_concurrency_test":

    raise RuntimeError(
        "Messaging identity probes must run "
        "in the disposable concurrency database."
    )

run_id = os.environ.get("PC11_RUN_ID")

if not run_id:

    raise RuntimeError(
        "PC11_RUN_ID environment variable is required."
    )

registry = env.registry

Users = env["res.users"].sudo()

survivor = Users.search([
    ("login", "=", f"pc11_survivor_{run_id}"),
])

probe_user = Users.search([
    ("login", "=", f"pc11_identity_probe_{run_id}"),
])

survivor.ensure_one()

probe_user.ensure_one()

survivor_id = survivor.id

probe_id = probe_user.id

partner_id = survivor.partner_id.id

company_id = survivor.company_id.id

internal_group_id = env.ref(
    "base.group_user"
).id

member_group_id = env.ref(
    "project_collaboration."
    "group_collaboration_project_member"
).id


# ==================================================
# Probe operations
# ==================================================

def change_partner(tx):

    user = tx["res.users"].browse(probe_id)

    user.write({

        "partner_id": partner_id,

    })

    tx.flush_all()

    assert user.partner_id.id == partner_id


def create_shared_partner_user(tx):

    user = tx["res.users"].with_context(
        no_reset_password=True,
    ).create({

        "login": f"pc11_duplicate_{uuid4().hex}",

        "password": uuid4().hex,

        "partner_id": partner_id,

        "company_id": company_id,

        "company_ids": [
            Command.set([company_id]),
        ],

        "group_ids": [
            Command.set([
                internal_group_id,
                member_group_id,
            ]),
        ],

    })

    tx.flush_all()

    assert user.partner_id.id == partner_id


# ==================================================
# Native capability and locking verification
# ==================================================

def probe(label, operation):

    print()
    print("=" * 65)
    print(label)
    print("=" * 65)

    # Determine if the installed native model accepts
    # the identity operation in an ordinary transaction.
    with registry.cursor() as cr:

        tx = api.Environment(
            cr,
            SUPERUSER_ID,
            {},
        )

        try:

            operation(tx)

        except (UserError, IntegrityError) as error:

            print(
                "NATIVE_OPERATION_REJECTED:",
                type(error).__name__,
            )

            print("Reason:", str(error))

            return "REVIEW_REQUIRED"

        finally:

            cr.rollback()

    print(
        "Native identity operation is permitted."
    )

    # Determine if the operation respects the
    # project security transaction lock.
    with registry.cursor() as first_cursor:

        first_env = api.Environment(
            first_cursor,
            SUPERUSER_ID,
            {},
        )

        first_env[
            "project.security.guard"
        ]._acquire()

        with registry.cursor() as second_cursor:

            second_env = api.Environment(
                second_cursor,
                SUPERUSER_ID,
                {},
            )

            second_cursor.execute(
                "SET LOCAL lock_timeout = '750ms'"
            )

            try:

                operation(second_env)

            except LockNotAvailable:

                print(
                    "PASS: Messaging identity "
                    "operation respects lock."
                )

                outcome = "LOCKED"

            else:

                print(
                    "GAP: Identity operation "
                    "bypassed project security lock."
                )

                outcome = "UNGUARDED"

            finally:

                second_cursor.rollback()

        first_cursor.rollback()
        return outcome


# ==================================================
# Execute and report
# ==================================================

results = {

    "partner_reassignment": probe(
        "01 - Existing user partner reassignment",
        change_partner,
    ),

    "shared_partner_creation": probe(
        "02 - User creation with existing partner",
        create_shared_partner_user,
    ),

}

env.cr.rollback()

print()
print("=" * 65)

for name, result in results.items():

    print(f"{name}: {result}")

success = all(
    result == "LOCKED"
    for result in results.values()
)

print("IDENTITY_LOCK_OK:", success)

print("=" * 65)

if not success:
    raise SystemExit(1)