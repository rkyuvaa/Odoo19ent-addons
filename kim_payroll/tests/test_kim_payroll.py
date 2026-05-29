# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase
import datetime
import pytz

class TestKimPayroll(TransactionCase):

    def setUp(self):
        super(TestKimPayroll, self).setUp()

        # 1. Create a Custom Shift
        self.shift = self.env['kim.shift'].create({
            'name': 'Standard Daytime Shift',
            'start_time': '09:00',
            'end_time': '18:00',
            'grace_minutes': 15,
            'working_days': 'Mon,Tue,Wed,Thu,Fri,Sat',
            'half_day_hours': 4.0
        })

        # 2. Create Standalone Salary Components
        self.comp_basic = self.env['kim.salary.component'].create({
            'name': 'Basic Earnings',
            'code': 'BASIC',
            'component_type': 'earning',
            'calc_type': 'percentage_of_ctc',
            'calc_value': 50.0,
            'sort_order': 1
        })

        self.comp_hra = self.env['kim.salary.component'].create({
            'name': 'House Rent Allowance',
            'code': 'HRA',
            'component_type': 'earning',
            'calc_type': 'percentage_of_basic',
            'calc_value': 40.0,
            'sort_order': 2
        })

        self.comp_pf = self.env['kim.salary.component'].create({
            'name': 'Provident Fund (PF)',
            'code': 'PF_EMP',
            'component_type': 'deduction',
            'calc_type': 'percentage_of_basic',
            'calc_value': 12.0,
            'cap_amount': 15000.0, # Capped base at 15000
            'sort_order': 3
        })

        # 3. Create Salary Template and assign components
        self.template = self.env['kim.salary.template'].create({
            'name': 'KIM Executive Structure',
            'description': 'Template for executive employees'
        })

        self.line_basic = self.env['kim.salary.template.line'].create({
            'template_id': self.template.id,
            'component_id': self.comp_basic.id,
            'override_value': 50.0
        })

        self.line_hra = self.env['kim.salary.template.line'].create({
            'template_id': self.template.id,
            'component_id': self.comp_hra.id,
            'override_value': 40.0
        })

        self.line_pf = self.env['kim.salary.template.line'].create({
            'template_id': self.template.id,
            'component_id': self.comp_pf.id,
            'override_value': 12.0
        })

        # 4. Create Employee Card (pointing to standard hr.employee)
        self.employee = self.env['hr.employee'].create({
            'name': 'John Doe Manager',
            'employee_code': 'KIM-001',
            'basic_salary': 40000.0,
            'salary_category': 'regular',
            'shift_id': self.shift.id,
            'salary_template_id': self.template.id,
            'uan': '100987654321',
            'esi_number': '31098765430010101'
        })

    def test_01_payroll_calculation(self):
        """Tests general salary component formulas calculations on the standard employee model."""
        # Create some standard hr.attendance records to make sure LOP works
        # May 2026 contains 26 working days (Mon-Sat, 5 Sundays)
        # Create 26 daily attendance records of 9 hours each
        user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        
        # Populate standard hr.attendance records for working days in May 2026
        # Let's say the employee worked all working days, so 0 LOP
        working_days_dates = []
        day_map = {0: 'Mon', 1: 'Tue', 2: 'Wed', 3: 'Thu', 4: 'Fri', 5: 'Sat', 6: 'Sun'}
        
        for d in range(1, 32):
            dt = datetime.date(2026, 5, d)
            if day_map[dt.weekday()] in ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']:
                working_days_dates.append(dt)
                
                # Punch check_in at 09:00 local time and check_out at 18:00 local time
                local_in = user_tz.localize(datetime.datetime(2026, 5, d, 9, 0, 0))
                local_out = user_tz.localize(datetime.datetime(2026, 5, d, 18, 0, 0))
                
                utc_in = local_in.astimezone(pytz.utc).replace(tzinfo=None)
                utc_out = local_out.astimezone(pytz.utc).replace(tzinfo=None)
                
                self.env['hr.attendance'].create({
                    'employee_id': self.employee.id,
                    'check_in': utc_in,
                    'check_out': utc_out
                })

        payslip = self.env['kim.payroll.record'].create({
            'employee_id': self.employee.id,
            'month': '5',
            'year': 2026,
            'salary_calculation_method': 'pro_rata'
        })

        # Calculate payroll
        payslip.compute_payroll_sheet()

        # May 2026 contains 26 working days (Mon-Sat, 5 Sundays)
        self.assertEqual(payslip.working_days, 26.0)
        self.assertEqual(payslip.lop_days, 0.0)

        # Base CTC = 40,000
        # BASIC = 50% of CTC = 20,000
        # HRA = 40% of BASIC = 8,000
        # PF = 12% of BASIC (capped base 15k) = 12% of 15k = 1,800
        # Total Earnings = 28,000
        # Total Deductions = 1,800
        # Net Salary = 26,200
        self.assertAlmostEqual(payslip.basic_salary, 40000.0)
        self.assertAlmostEqual(payslip.total_earnings, 28000.0)
        self.assertAlmostEqual(payslip.total_deductions, 1800.0)
        self.assertAlmostEqual(payslip.net_salary, 26200.0)

    def test_02_arrears_handling(self):
        """Tests that holding salary arrears and paying payout arrears adjust totals appropriately."""
        # Hold arrear for May 2026
        self.env['kim.arrear'].create({
            'employee_id': self.employee.id,
            'held_month': '5',
            'held_year': 2026,
            'amount_held': 1500.0,
            'status': 'held'
        })

        # Payout arrear for April
        self.env['kim.arrear'].create({
            'employee_id': self.employee.id,
            'held_month': '4',
            'held_year': 2026,
            'amount_held': 2500.0,
            'status': 'paid',
            'paid_in_month': '5',
            'paid_in_year': 2026
        })

        payslip = self.env['kim.payroll.record'].create({
            'employee_id': self.employee.id,
            'month': '5',
            'year': 2026,
            'salary_calculation_method': 'pro_rata'
        })

        # Compute
        payslip.compute_payroll_sheet()

        # Standard Earnings = 28,000 + Payout Arrear 2,500 = 30,500
        # Standard Deductions = 1,800 + Held Arrear 1,500 = 3,300
        # Net Salary = 30,500 - 3,300 = 27,200
        self.assertAlmostEqual(payslip.arrears_held, 1500.0)
        self.assertAlmostEqual(payslip.arrears_paid, 2500.0)
        self.assertAlmostEqual(payslip.total_earnings, 30500.0)
        self.assertAlmostEqual(payslip.total_deductions, 3300.0)
        self.assertAlmostEqual(payslip.net_salary, 27200.0)

        # Finalize
        payslip.button_finalize()
        self.assertEqual(payslip.status, 'finalized')
