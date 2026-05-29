# -*- coding: utf-8 -*-
{
    'name': 'KIM-Payroll',
    'version': '1.0.0',
    'summary': 'Standalone HR & Payroll Suite, completely decoupled from default Odoo modules.',
    'category': 'Human Resources',
    'author': 'AntigravityPairProgramming',
    'depends': [
        'base',
        'hr',
        'hr_attendance',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/kim_employee_views.xml',
        'views/kim_attendance_views.xml',
        'views/kim_leave_views.xml',
        'views/kim_payroll_views.xml',
        'reports/payslip_report.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
