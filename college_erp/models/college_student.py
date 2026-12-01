
from odoo import models, fields


class CollegeStudent(models.Model):
    _name = "college.student"
    _description = "College Student"

    admission_no = fields.Char(
        string="Admission Number",
        required=True
    )

    date = fields.Date(
        string="Admission Date",
        required=True
    )

    first_name = fields.Char(
        string="First Name",
        required=True
    )

    last_name = fields.Char(
        string="Last Name",
        required=True
    )

    father_name = fields.Char(
        string="Father's Name",
        required=True
    )

    mother_name = fields.Char(
        string="Mother's Name",
        required=True
    )

    communication_address = fields.Text(
        string="Communication Address",
        required=True
    )

    street = fields.Char()
    street2 = fields.Char()
    city = fields.Char()
    zip = fields.Char()

    country_id = fields.Many2one(
        'res.country',
        string="Country"
    )

    state_id = fields.Many2one(
        'res.country.state',
        string="State",
        domain="[('country_id', '=', country_id)]"
    )

    country_code = fields.Char(
        related='country_id.code',
        string='Country Code'
    )

    email = fields.Char(string='Email')
    phone = fields.Char(string='Phone')


    same_as_communication =  fields.Boolean(
        string = 'String As Communication',
        default =  True

    )

    image_1920 = fields.Image(
        string = 'Student image'
    )
