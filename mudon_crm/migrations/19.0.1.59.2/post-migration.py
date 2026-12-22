from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Re-match every lead to its city branch now that city names count.

    Only the branch field is refreshed: nobody's leads are reassigned.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    leads = env["crm.lead"].with_context(active_test=False).search([])
    env.add_to_compute(leads._fields["mudon_branch_id"], leads)
    leads.flush_recordset(["mudon_branch_id"])
