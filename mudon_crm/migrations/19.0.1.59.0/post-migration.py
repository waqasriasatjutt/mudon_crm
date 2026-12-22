# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Give every existing Meta form its pipeline and city by the new rule.

    Forms on the Turkey page (مُدن العقارية - تركيا) were mapped to Dubai on
    12-21 because their names say "Turkish", which the old word list missed.
    New forms are classified page-first from now on; this applies the same
    rule to the forms already mapped, and stamps a city on every Turkey form
    so its leads reach that city's branch (Istanbul -> Ubeyde). Dubai forms
    keep their team and get no city. Idempotent.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    Form = env["mudon.meta.lead.form"].with_context(active_test=False)
    turkey = env.ref("mudon_crm.mudon_team_turkey", raise_if_not_found=False)
    if not turkey:
        return
    # The Turkey page is shared from Mudon Emlak; its name holds تركيا.
    for form in Form.search([("page_id", "=", "113313853708457")]):
        if form.team_id != turkey:
            form.team_id = turkey
    for form in Form.search([("team_id", "=", turkey.id), ("city_id", "=", False)]):
        _team, city = env["mudon.meta.leadgen.event"]._mudon_classify_form(
            "تركيا", form.name)
        if city:
            form.city_id = city
