# -*- coding: utf-8 -*-
from odoo import models, fields, api

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    employee_code = fields.Char(string='Employee Code', copy=False)
    designation = fields.Char(string='Designation')
    shift_id = fields.Many2one('kim.shift', string='Assigned Shift')
    salary_template_id = fields.Many2one('kim.salary.template', string='Salary Template')
    
    uan = fields.Char(string='UAN (Universal Account Number)', size=50)
    esi_number = fields.Char(string='ESI Number', size=50)
    biometric_id = fields.Char(related='barcode', string='Biometric ID', readonly=False)
    enable_mobile_punch = fields.Boolean(string='Enable Mobile Punch', default=False)
    
    basic_salary = fields.Monetary(
        string='Basic Salary / CTC', 
        currency_field='currency_id', 
        default=0.0,
        help="Base CTC salary from which payroll components are calculated."
    )
    salary_category = fields.Selection([
        ('regular', 'Regular (LOP Applicable)'),
        ('fixed', 'Fixed (No LOP Deduction)')
    ], string='Salary Category', default='regular', required=True)

    currency_id = fields.Many2one(
        'res.currency', 
        string='Currency', 
        related='company_id.currency_id', 
        readonly=True
    )


class KimShift(models.Model):
    _name = 'kim.shift'
    _description = 'KIM Shift Schedule'

    name = fields.Char(string='Shift Name', required=True)
    start_time = fields.Char(string='Start Time', default='09:00', size=5, help="HH:MM format")
    end_time = fields.Char(string='End Time', default='18:00', size=5, help="HH:MM format")
    grace_minutes = fields.Integer(string='Grace Period (Minutes)', default=15)
    half_day_hours = fields.Float(string='Half Day Min Hours', default=4.0)
    half_day_late_minutes = fields.Integer(string='Half Day Late Limit (Minutes)', default=120)
    half_day_early_minutes = fields.Integer(string='Half Day Early Exit (Minutes)', default=120)
    working_days = fields.Char(
        string='Working Days List', 
        default='Mon,Tue,Wed,Thu,Fri,Sat',
        help="Comma separated list of days (e.g. Mon,Tue,Wed,Thu,Fri,Sat)"
    )
    is_active = fields.Boolean(string='Active', default=True)


class KimEmployee(models.Model):
    _name = 'kim.employee'
    _description = 'Obsolete KIM Employee'

class KimDepartment(models.Model):
    _name = 'kim.department'
    _description = 'Obsolete KIM Department'
