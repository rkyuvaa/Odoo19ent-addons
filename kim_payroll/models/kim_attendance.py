# -*- coding: utf-8 -*-
from odoo import models, fields, api

class KimHoliday(models.Model):
    _name = 'kim.holiday'
    _description = 'KIM Company Holidays'
    _order = 'date desc'

    name = fields.Char(string='Holiday Name', required=True)
    date = fields.Date(string='Date', required=True)
    holiday_type = fields.Selection([
        ('national', 'National Holiday'),
        ('company', 'Company Holiday')
    ], string='Holiday Type', default='national', required=True)


class KimAttendance(models.Model):
    _name = 'kim.attendance'
    _description = 'Obsolete KIM Attendance'
