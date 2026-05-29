# -*- coding: utf-8 -*-
from odoo import models, fields, api
import datetime

class KimLeaveType(models.Model):
    _name = 'kim.leave.type'
    _description = 'KIM Leave Type Master'

    name = fields.Char(string='Leave Type Name', required=True)
    code = fields.Char(string='Code', required=True, help="e.g. CL, SL, LOP, EL")
    is_paid = fields.Boolean(string='Is Paid Leave', default=True)
    max_days_per_year = fields.Float(string='Max Days per Year', default=12.0)

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Leave type code must be unique!')
    ]


class KimLeave(models.Model):
    _name = 'kim.leave'
    _description = 'KIM Leave Request'
    _order = 'from_date desc'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True, ondelete='cascade')
    leave_type_id = fields.Many2one('kim.leave.type', string='Leave Type', required=True)
    
    from_date = fields.Date(string='From Date', required=True)
    to_date = fields.Date(string='To Date', required=True)
    number_of_days = fields.Float(string='Number of Days', compute='_compute_number_of_days', store=True, readonly=False)
    
    reason = fields.Text(string='Reason')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected')
    ], string='Status', default='draft', required=True)

    @api.depends('from_date', 'to_date')
    def _compute_number_of_days(self):
        for record in self:
            if record.from_date and record.to_date:
                delta = record.to_date - record.from_date
                # Count calendar days
                record.number_of_days = float(delta.days + 1)
            else:
                record.number_of_days = 0.0

    def button_approve(self):
        for record in self:
            record.write({'state': 'approved'})

    def button_reject(self):
        for record in self:
            record.write({'state': 'rejected'})

    def button_submit(self):
        for record in self:
            record.write({'state': 'pending'})
