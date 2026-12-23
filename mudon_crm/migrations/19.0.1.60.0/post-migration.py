from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """List the questions of every form that already received leads, guess
    where each goes, and fill the empty name/phone of those leads."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    forms = env["mudon.meta.lead.form"].with_context(active_test=False).search([])
    forms.action_mudon_apply_mapping()
