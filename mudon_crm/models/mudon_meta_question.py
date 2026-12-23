import json
import re

from odoo import _, api, fields, models

# Words that give a custom question away, in the three languages the forms
# are written in. Checked against the question key Meta sends (the question
# text with spaces turned into underscores).
GUESS_WORDS = [
    ("email", ("email", "e_mail", "بريد", "ایمیل", "e_posta", "eposta")),
    ("phone", ("phone", "mobile", "whatsapp", "واتس", "واتساب", "هاتف",
               "جوال", "موبايل", "رقم", "telefon", "numara", "cep")),
    ("name", ("name", "الاسم", "اسم", "isim", "ad_soyad", "adınız", "adiniz")),
    ("nationality", ("nationality", "الجنسية_الحالية", "جنسيتك", "uyruk")),
    ("city", ("city", "المدينة", "مدينة", "şehir", "sehir")),
    ("budget", ("budget_amount",)),
]

TARGETS = [
    ("notes", "Notes (keep as text)"),
    ("name", "Name"),
    ("phone", "Phone"),
    ("email", "Email"),
    ("city", "Property city"),
    ("nationality", "Nationality"),
    ("budget", "Budget (number)"),
]


def guess_target(key):
    low = (key or "").lower()
    for target, words in GUESS_WORDS:
        if any(w in low for w in words):
            return target
    return "notes"


class MudonMetaFormQuestion(models.Model):
    """One question of a Meta instant form and the CRM field it fills.

    Meta's built-in questions (full_name, phone_number, email) carry a fixed
    key and are mapped by the intake itself. A question the client types
    in arrives with only its text as the key, so it is listed here, guessed
    once, and can be pointed at any field by hand.
    """

    _name = "mudon.meta.form.question"
    _description = "Mudon - Meta form question mapping"
    _order = "form_id, sequence, id"

    form_id = fields.Many2one("mudon.meta.lead.form", required=True,
                              ondelete="cascade")
    sequence = fields.Integer(default=10)
    key = fields.Char(string="Question", required=True, readonly=True)
    sample = fields.Char(string="Example answer", readonly=True)
    target = fields.Selection(TARGETS, string="Goes to", required=True,
                              default="notes")

    _form_key_unique = models.Constraint(
        "unique(form_id, key)", "This question is already listed.")


class MudonMetaLeadForm(models.Model):
    _inherit = "mudon.meta.lead.form"

    question_ids = fields.One2many("mudon.meta.form.question", "form_id",
                                   string="Questions")

    def _mudon_sync_questions(self, answers, standard):
        """List any question of `answers` this form has not seen yet."""
        self.ensure_one()
        known = set(self.question_ids.mapped("key"))
        new = [{"form_id": self.id, "key": k, "sample": (str(v) or "")[:120],
                "target": guess_target(k)}
               for k, v in answers.items()
               if k not in standard and k not in known and k != "form"]
        if new:
            self.env["mudon.meta.form.question"].sudo().create(new)

    def _mudon_mapped_vals(self, answers):
        """crm.lead values from the mapped custom questions, plus the keys
        that were used (so they are not repeated in the notes)."""
        self.ensure_one()
        vals, used = {}, set()
        for q in self.question_ids:
            raw = answers.get(q.key)
            if q.target == "notes" or not raw:
                continue
            text = str(raw).replace("_", " ").strip()
            if q.target == "name":
                vals.setdefault("contact_name", text)
            elif q.target == "phone":
                vals.setdefault("phone", text)
            elif q.target == "email":
                vals.setdefault("email_from", str(raw).strip())
            elif q.target == "city":
                city = self.env["mudon.city"].sudo().search(
                    [("name", "=ilike", text)], limit=1)
                if not city:
                    continue
                vals.setdefault("mudon_city_id", city.id)
            elif q.target == "nationality":
                country = self.env["res.country"].sudo().search(
                    [("name", "=ilike", text)], limit=1)
                if not country:
                    continue
                vals.setdefault("mudon_nationality_id", country.id)
            elif q.target == "budget":
                digits = re.sub(r"[^\d.]", "", text.replace(",", ""))
                try:
                    vals.setdefault("mudon_budget", float(digits))
                except ValueError:
                    continue
            used.add(q.key)
        return vals, used

    def action_mudon_apply_mapping(self):
        """Fill the empty fields of leads already received from this form."""
        Lead = self.env["crm.lead"]
        done = 0
        for form in self:
            events = self.env["mudon.meta.leadgen.event"].sudo().search([
                ("form_id", "=", form.form_id), ("lead_id", "!=", False)])
            for ev in events:
                try:
                    answers = json.loads(ev.answers or "{}")
                except ValueError:
                    continue
                form._mudon_sync_questions(answers, Lead._mudon_meta_standard())
                vals, _used = form._mudon_mapped_vals(answers)
                lead = ev.lead_id
                write = {}
                placeholder = (lead.name or "").startswith("Meta lead ")
                for fname, value in vals.items():
                    if fname == "contact_name":
                        if placeholder or not lead.contact_name:
                            write["contact_name"] = value
                            if placeholder:
                                write["name"] = value
                    elif not lead[fname]:
                        write[fname] = value
                if write:
                    lead.with_context(mudon_import_mode=True).write(write)
                    done += 1
        return {
            "type": "ir.actions.client", "tag": "display_notification",
            "params": {"type": "success", "sticky": False,
                       "message": _("%s lead(s) updated.", done)},
        }
