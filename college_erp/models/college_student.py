from odoo import models

class CollegeStudent(models.Model):
    _name = "college.student"
    _description = "College Student"

    # name = fields.Char(
    #     string = "Student Name",
    #     required= True
    # )