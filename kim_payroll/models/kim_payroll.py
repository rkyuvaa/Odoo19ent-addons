# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import datetime
from calendar import monthrange
import json
import logging

_logger = logging.getLogger(__name__)

MONTH_SELECTION = [
    ('1', 'January'), ('2', 'February'), ('3', 'March'), ('4', 'April'),
    ('5', 'May'), ('6', 'June'), ('7', 'July'), ('8', 'August'),
    ('9', 'September'), ('10', 'October'), ('11', 'November'), ('12', 'December')
]

# ─────────────────────────────────────────────
# SALARY COMPONENTS MASTER
# ─────────────────────────────────────────────
class KimSalaryComponent(models.Model):
    _name = 'kim.salary.component'
    _description = 'KIM Salary Component Master'
    _order = 'sort_order, id'

    name = fields.Char(string='Component Name', required=True)
    code = fields.Char(string='Code', required=True, help="e.g. BASIC, HRA, PF_EMP, ESI_EMP")
    component_type = fields.Selection([
        ('earning', 'Earning'),
        ('deduction', 'Deduction'),
        ('employer_contribution', 'Employer Contribution')
    ], string='Component Type', default='earning', required=True)
    
    calc_type = fields.Selection([
        ('percentage_of_ctc', 'Percentage of CTC'),
        ('percentage_of_basic', 'Percentage of Basic'),
        ('percentage_of_gross', 'Percentage of Gross Earnings'),
        ('slab', 'Slab Rate Lookup'),
        ('fixed', 'Fixed Value')
    ], string='Calculation Basis', default='fixed', required=True)
    
    calc_value = fields.Float(string='Value / Percentage', default=0.0)
    cap_amount = fields.Float(string='Cap Amount Limit', help="Maximum base value for percentage calculations")
    
    slabs_json = fields.Text(
        string='Slabs JSON Config', 
        default='[{"min":0, "max":10000, "value":0}, {"min":10001, "max":null, "value":200}]',
        help="JSON array of slabs, e.g. [{'min': 0, 'max': 15000, 'value': 0}, {'min': 15001, 'max': null, 'value': 200}]"
    )
    
    apply_if_gross_below = fields.Float(string='Apply If Gross Below')
    apply_if_gross_above = fields.Float(string='Apply If Gross Above')
    
    show_on_payslip = fields.Boolean(string='Show On Payslip', default=True)
    is_active = fields.Boolean(string='Active', default=True)
    sort_order = fields.Integer(string='Display/Sort Order', default=10)

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'Component code must be unique!')
    ]


# ─────────────────────────────────────────────
# SALARY TEMPLATES
# ─────────────────────────────────────────────
class KimSalaryTemplate(models.Model):
    _name = 'kim.salary.template'
    _description = 'KIM Salary Template Structure'

    name = fields.Char(string='Template Name', required=True)
    description = fields.Text(string='Description')
    component_ids = fields.One2many(
        'kim.salary.template.line', 
        'template_id', 
        string='Salary Components Overrides',
        copy=True
    )


class KimSalaryTemplateLine(models.Model):
    _name = 'kim.salary.template.line'
    _description = 'KIM Salary Template Component Line'
    _order = 'sort_order'

    template_id = fields.Many2one('kim.salary.template', string='Template Reference', ondelete='cascade')
    component_id = fields.Many2one('kim.salary.component', string='Component', required=True)
    
    override_value = fields.Float(string='Override Value/Percentage')
    
    code = fields.Char(related='component_id.code', string='Code', readonly=True)
    component_type = fields.Selection(related='component_id.component_type', string='Type', readonly=True)
    calc_type = fields.Selection(related='component_id.calc_type', string='Calculation', readonly=True)
    sort_order = fields.Integer(related='component_id.sort_order', string='Sort', readonly=True)


# ─────────────────────────────────────────────
# ARREARS RECORDS
# ─────────────────────────────────────────────
class KimArrear(models.Model):
    _name = 'kim.arrear'
    _description = 'KIM Arrear / Salary Held Record'
    _order = 'create_date desc'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True, ondelete='cascade')
    held_month = fields.Selection(MONTH_SELECTION, string='Held Month', required=True)
    held_year = fields.Integer(string='Held Year', required=True, default=lambda self: fields.Date.today().year)
    amount_held = fields.Monetary(string='Amount Held', currency_field='currency_id', required=True)
    
    status = fields.Selection([
        ('held', 'Held (Deducted from Payslip)'),
        ('paid', 'Paid (Added to Payslip)')
    ], string='Arrear Status', default='held', required=True)
    
    paid_in_month = fields.Selection(MONTH_SELECTION, string='Payout Month')
    paid_in_year = fields.Integer(string='Payout Year')
    remarks = fields.Text(string='Remarks')

    currency_id = fields.Many2one(
        'res.currency', 
        string='Currency', 
        related='employee_id.company_id.currency_id', 
        readonly=True
    )


# ─────────────────────────────────────────────
# PAYSLIPS GENERATION ENGINE
# ─────────────────────────────────────────────
class KimPayrollRecord(models.Model):
    _name = 'kim.payroll.record'
    _description = 'KIM Employee Payslip Record'
    _order = 'year desc, month desc, employee_id'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True, ondelete='cascade')
    month = fields.Selection(MONTH_SELECTION, string='Month', required=True, default=lambda self: str(fields.Date.today().month))
    year = fields.Integer(string='Year', required=True, default=lambda self: fields.Date.today().year)
    
    salary_calculation_method = fields.Selection([
        ('pro_rata', 'Pro-Rata (Reduces base CTC directly)'),
        ('deduction', 'LOP Deduction (Standard CTC + Loss of Pay deduction)')
    ], string='Calculation Method', default='pro_rata', required=True)
    
    lop_calculation_base = fields.Selection([
        ('gross', 'Gross Earnings'),
        ('ctc', 'Basic CTC Salary'),
        ('net_pay', 'Net Pay')
    ], string='LOP Deduction Base', default='gross', required=True)
    
    lop_denominator_basis = fields.Selection([
        ('calendar_days', 'Calendar Days in Month'),
        ('working_days', 'Shift/Working Days in Month')
    ], string='LOP Denominator Basis', default='working_days', required=True)
    
    enable_sandwich_highlight = fields.Boolean(string='Enable Sandwich LOP', default=True)
    
    # Calculations Metrics
    working_days = fields.Float(string='Total Working Days', readonly=True, default=0.0)
    present_days = fields.Float(string='Present Days', readonly=True, default=0.0)
    absent_days = fields.Float(string='Absent Days', readonly=True, default=0.0)
    leave_days = fields.Float(string='Paid Leave Days', readonly=True, default=0.0)
    lop_days = fields.Float(string='Loss Of Pay (LOP) Days', readonly=True, default=0.0)
    on_duty_days = fields.Float(string='On-Duty Days', readonly=True, default=0.0)
    
    # Financial breakdowns
    basic_salary = fields.Monetary(string='Basic/CTC Salary', readonly=True, currency_field='currency_id')
    total_earnings = fields.Monetary(string='Total Earnings', readonly=True, currency_field='currency_id')
    total_deductions = fields.Monetary(string='Total Deductions', readonly=True, currency_field='currency_id')
    net_salary = fields.Monetary(string='Net Pay Salary', readonly=True, currency_field='currency_id')
    
    arrears_held = fields.Monetary(string='Arrears Held', readonly=True, currency_field='currency_id')
    arrears_paid = fields.Monetary(string='Arrears Payouts', readonly=True, currency_field='currency_id')
    
    components_breakdown = fields.Text(string='Components Calculation Breakdown', readonly=True)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('finalized', 'Finalized')
    ], string='Status', default='draft', required=True)
    
    finalized_at = fields.Datetime(string='Finalized Date', readonly=True)

    currency_id = fields.Many2one(
        'res.currency', 
        string='Currency', 
        related='employee_id.company_id.currency_id', 
        readonly=True
    )
    
    _sql_constraints = [
        ('employee_month_year_unique', 'unique(employee_id, month, year)', 'A payslip for this employee, month, and year already exists!')
    ]

    # ─────────────────────────────────────────────
    # LOP & ATTENDANCE STANDALONE COMPUTATIONS
    # ─────────────────────────────────────────────
    def _compute_attendance_metrics(self):
        """
        Dynamically scans native Odoo hr.attendance and kim.leave tables
        to calculate present, absent, leave, LOP and working days.
        """
        self.ensure_one()
        emp = self.employee_id
        month = int(self.month)
        year = self.year
        
        # Get start/end dates
        start_date = datetime.date(year, month, 1)
        _, days_in_month = monthrange(year, month)
        end_date = datetime.date(year, month, days_in_month)
        
        # Determine shift weekdays
        working_weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
        
        if emp.shift_id:
            working_weekdays = [d.strip() for d in emp.shift_id.working_days.split(',')]
            
        day_map = {0: 'Mon', 1: 'Tue', 2: 'Wed', 3: 'Thu', 4: 'Fri', 5: 'Sat', 6: 'Sun'}
        
        # Determine working days in month (denominator)
        total_working_days = 0
        calendar_working_days = []
        for d in range(1, days_in_month + 1):
            dt = datetime.date(year, month, d)
            day_name = day_map[dt.weekday()]
            if day_name in working_weekdays:
                total_working_days += 1
                calendar_working_days.append(dt)
                
        # Initialize counts
        pres_days = 0.0
        abs_days = 0.0
        paid_lvs = 0.0
        loss_of_pay = 0.0
        od_days = 0.0
        
        daily_statuses = {} # date -> status
        
        # Pre-fetch Native Odoo Attendances for this month
        user_tz_name = self.env.user.tz or 'UTC'
        import pytz
        user_tz = pytz.timezone(user_tz_name)
        
        # Format datetimes in local timezone boundaries, then localize and convert to UTC
        local_start = user_tz.localize(datetime.datetime(year, month, 1, 0, 0, 0))
        local_end = user_tz.localize(datetime.datetime(year, month, days_in_month, 23, 59, 59))
        
        utc_start = local_start.astimezone(pytz.utc).replace(tzinfo=None)
        utc_end = local_end.astimezone(pytz.utc).replace(tzinfo=None)
        
        attendances = self.env['hr.attendance'].search([
            ('employee_id', '=', emp.id),
            ('check_in', '>=', utc_start),
            ('check_in', '<=', utc_end)
        ])
        
        # Group native check-ins by local date
        att_by_date = {}
        for att in attendances:
            if not att.check_in:
                continue
            # convert check_in from naive UTC to local time
            utc_dt = pytz.utc.localize(att.check_in)
            local_dt = utc_dt.astimezone(user_tz)
            local_date = local_dt.date()
            if local_date not in att_by_date:
                att_by_date[local_date] = []
            att_by_date[local_date].append(att)
            
        # Pre-fetch Standalone KIM approved Leaves
        leaves = self.env['kim.leave'].search([
            ('employee_id', '=', emp.id),
            ('state', '=', 'approved'),
            ('from_date', '<=', end_date),
            ('to_date', '>=', start_date)
        ])
        
        # Pre-fetch Holidays
        holidays = self.env['kim.holiday'].search([
            ('date', '>=', start_date),
            ('date', '<=', end_date)
        ])
        holiday_dates = {h.date for h in holidays}
        
        def get_leave_on_date(dt):
            for lv in leaves:
                if lv.from_date <= dt <= lv.to_date:
                    return lv
            return None

        # Scan each calendar day of the month
        for d in range(1, days_in_month + 1):
            dt = datetime.date(year, month, d)
            is_working = dt in calendar_working_days
            
            # Check standard check-ins first
            day_atts = att_by_date.get(dt, [])
            
            if day_atts:
                # 1. Has attendance record. Calculate worked hours and late status
                total_hours = sum(att.worked_hours or 0.0 for att in day_atts)
                
                # Check late arrival against shift start_time
                is_late = False
                if emp.shift_id:
                    # Find first check_in time on this date
                    first_att = min(day_atts, key=lambda a: a.check_in)
                    utc_first = pytz.utc.localize(first_att.check_in)
                    local_first = utc_first.astimezone(user_tz)
                    
                    # Shift start time
                    try:
                        sh_h, sh_m = map(int, emp.shift_id.start_time.split(':'))
                        shift_start = local_first.replace(hour=sh_h, minute=sh_m, second=0, microsecond=0)
                        
                        # Grace threshold
                        grace_delta = datetime.timedelta(minutes=emp.shift_id.grace_minutes)
                        if local_first > (shift_start + grace_delta):
                            is_late = True
                    except Exception:
                        pass
                
                # Assign status based on shift rules
                half_day_hrs = emp.shift_id.half_day_hours if emp.shift_id else 4.0
                
                if total_hours < half_day_hrs:
                    pres_days += 0.5
                    loss_of_pay += 0.5
                    daily_statuses[dt] = 'half_day'
                elif is_late:
                    pres_days += 1.0
                    daily_statuses[dt] = 'late'
                else:
                    pres_days += 1.0
                    daily_statuses[dt] = 'present'
                    
                continue
                
            # If no attendance, check if it's a Weekly Off or Holiday
            if not is_working:
                daily_statuses[dt] = 'weekly_off'
                continue
                
            if dt in holiday_dates:
                daily_statuses[dt] = 'holiday'
                continue
                
            # 2. Check approved Leaves
            leave = get_leave_on_date(dt)
            if leave:
                is_unpaid = not leave.leave_type_id.is_paid
                if is_unpaid:
                    loss_of_pay += 1.0
                    daily_statuses[dt] = 'leave_unpaid'
                else:
                    paid_lvs += 1.0
                    daily_statuses[dt] = 'leave_paid'
                continue
                
            # 3. Absence (No attendance, no leave, no holiday on working day)
            abs_days += 1.0
            loss_of_pay += 1.0
            daily_statuses[dt] = 'absent'

        # 4. Sandwich LOP checks
        if self.enable_sandwich_highlight:
            for d in range(1, days_in_month + 1):
                dt = datetime.date(year, month, d)
                # If weekly off or holiday, check sandwich rules
                if daily_statuses[dt] in ['weekly_off', 'holiday']:
                    prev_dt = dt - datetime.timedelta(days=1)
                    next_dt = dt + datetime.timedelta(days=1)
                    
                    def is_absent_status(target_dt):
                        if target_dt.month != month or target_dt.year != year:
                            return False
                        status = daily_statuses.get(target_dt)
                        return status in ['absent', 'leave_unpaid', 'sandwich_lop']
                        
                    if is_absent_status(prev_dt) and is_absent_status(next_dt):
                        loss_of_pay += 1.0
                        daily_statuses[dt] = 'sandwich_lop'

        if emp.salary_category == 'fixed':
            loss_of_pay = 0.0

        denominator = total_working_days if self.lop_denominator_basis == 'working_days' else days_in_month
        self.write({
            'working_days': total_working_days,
            'present_days': pres_days,
            'absent_days': abs_days,
            'leave_days': paid_lvs,
            'lop_days': loss_of_pay,
            'on_duty_days': od_days
        })
        
        return denominator


    # ─────────────────────────────────────────────
    # STANDALONE PAYROLL ENGINE COMPUTATION
    # ─────────────────────────────────────────────
    def compute_payroll_sheet(self):
        for record in self:
            if record.status == 'finalized':
                continue
                
            # LOP stats
            denominator = record._compute_attendance_metrics()
            emp = record.employee_id
            
            # Dynamic Helper to retrieve standard Odoo localization values
            def get_std_payroll_val(substring):
                for f_name in emp._fields:
                    if f_name == 'basic_salary':
                        continue
                    if 'percent' in f_name.lower() or 'pct' in f_name.lower():
                        continue
                    if substring in f_name.lower():
                        try:
                            val = getattr(emp, f_name)
                            if isinstance(val, (int, float)) and val > 0.0:
                                return float(val)
                        except Exception:
                            pass
                if 'contract_id' in emp._fields and emp.contract_id:
                    for f_name in emp.contract_id._fields:
                        if 'percent' in f_name.lower() or 'pct' in f_name.lower():
                            continue
                        if substring in f_name.lower():
                            try:
                                val = getattr(emp.contract_id, f_name)
                                if isinstance(val, (int, float)) and val > 0.0:
                                    return float(val)
                            except Exception:
                                pass
                return 0.0

            # Fetch wages dynamically: check if standard employee has a 'wage' or 'wages' field, or 'contract_id'
            ctc_wage = 0.0
            if 'wage' in emp._fields:
                ctc_wage = float(emp.wage or 0.0)
            elif 'wages' in emp._fields:
                ctc_wage = float(emp.wages or 0.0)
            elif 'contract_id' in emp._fields:
                try:
                    ctc_wage = float(emp.contract_id.wage or 0.0)
                except Exception:
                    pass
            
            ctc = float(ctc_wage or emp.basic_salary or 0.0)
            
            # Resolve components template
            resolved = []
            if emp.salary_template_id:
                for line in emp.salary_template_id.component_ids:
                    comp = line.component_id
                    if not comp.is_active:
                        continue
                    override_val = line.override_value
                    resolved.append({
                        'name': comp.name,
                        'code': comp.code,
                        'component_type': comp.component_type,
                        'calc_type': comp.calc_type,
                        'calc_value': override_val if override_val > 0.0 else comp.calc_value,
                        'cap_amount': comp.cap_amount,
                        'slabs_json': comp.slabs_json,
                        'apply_if_gross_below': comp.apply_if_gross_below,
                        'apply_if_gross_above': comp.apply_if_gross_above,
                        'show_on_payslip': comp.show_on_payslip,
                        'sort_order': comp.sort_order,
                    })
            else:
                # Add all active components as fallback
                components = self.env['kim.salary.component'].search([('is_active', '=', True)], order='sort_order')
                for comp in components:
                    resolved.append({
                        'name': comp.name,
                        'code': comp.code,
                        'component_type': comp.component_type,
                        'calc_type': comp.calc_type,
                        'calc_value': comp.calc_value,
                        'cap_amount': comp.cap_amount,
                        'slabs_json': comp.slabs_json,
                        'apply_if_gross_below': comp.apply_if_gross_below,
                        'apply_if_gross_above': comp.apply_if_gross_above,
                        'show_on_payslip': comp.show_on_payslip,
                        'sort_order': comp.sort_order,
                    })
                    
            resolved = sorted(resolved, key=lambda x: x['sort_order'])
            
            # Scale CTC (pro-rata)
            effective_ctc = ctc
            if record.salary_calculation_method == 'pro_rata' and record.lop_days > 0 and denominator > 0:
                paid_days = denominator - record.lop_days
                effective_ctc = round(ctc * (paid_days / denominator), 2)
                
            # Compute values
            computed_components = {'CTC': effective_ctc}
            earnings_breakdown = {}
            deductions_breakdown = {}
            contributions_breakdown = {}
            
            for comp in resolved:
                calc_type = comp['calc_type']
                val = float(comp['calc_value'] or 0.0)
                amount = 0.0
                
                if calc_type == 'percentage_of_ctc':
                    amount = round(effective_ctc * val / 100.0, 2)
                    
                elif calc_type == 'percentage_of_basic':
                    # Look up BASIC code, or code '1' (common basic salary code in user's DB)
                    base = computed_components.get('BASIC', 0.0) or computed_components.get('1', 0.0)
                    if not base:
                        # Fallback: scan for any key in computed_components containing 'basic' in its name
                        for k, v in computed_components.items():
                            comp_rec = self.env['kim.salary.component'].search([('code', '=', k)], limit=1)
                            if comp_rec and 'basic' in comp_rec.name.lower():
                                base = v
                                break
                    if not base:
                        # Secondary fallback: scan accumulated earnings_breakdown keys containing 'basic'
                        for k, v in earnings_breakdown.items():
                            if 'basic' in k.lower():
                                base = v
                                break
                    if comp.get('cap_amount') and comp['cap_amount'] > 0.0:
                        base = min(base, float(comp['cap_amount']))
                    amount = round(base * val / 100.0, 2)
                    
                elif calc_type == 'percentage_of_gross':
                    base = effective_ctc
                    if comp.get('cap_amount') and comp['cap_amount'] > 0.0:
                        base = min(base, float(comp['cap_amount']))
                    amount = round(base * val / 100.0, 2)
                    
                elif calc_type == 'slab':
                    gross = sum(earnings_breakdown.values())
                    amount = 0.0
                    if comp.get('slabs_json'):
                        try:
                            slabs = json.loads(comp['slabs_json'])
                            for slab in slabs:
                                s_min = float(slab.get('min', 0.0))
                                s_max = slab.get('max')
                                if s_max is None:
                                    s_max = float('inf')
                                else:
                                    s_max = float(s_max)
                                    
                                if s_min <= gross <= s_max:
                                    amount = float(slab.get('value', 0.0))
                                    break
                        except Exception as e:
                            _logger.error("Failed to parse slab JSON: %s", e)
                else:
                    amount = round(val, 2)
                    
                # Threshold filters
                gross_earnings_so_far = sum(earnings_breakdown.values())
                if comp.get('apply_if_gross_below') and comp['apply_if_gross_below'] > 0.0:
                    if gross_earnings_so_far > comp['apply_if_gross_below']:
                        amount = 0.0
                if comp.get('apply_if_gross_above') and comp['apply_if_gross_above'] > 0.0:
                    if gross_earnings_so_far < comp['apply_if_gross_above']:
                        amount = 0.0
                        
                code = comp['code']
                computed_components[code] = amount
                
                if not comp['show_on_payslip']:
                    continue
                    
                if comp['component_type'] == 'earning':
                    earnings_breakdown[comp['name']] = amount
                elif comp['component_type'] == 'deduction':
                    deductions_breakdown[comp['name']] = amount
                elif comp['component_type'] == 'employer_contribution':
                    contributions_breakdown[comp['name']] = amount

            # Balancing fallback: If total earnings so far are less than effective_ctc,
            # allocate the remaining balance to the "Fixed Allowance" component so total matches CTC/Gross!
            if effective_ctc > 0.0:
                total_resolved_earnings = sum(earnings_breakdown.values())
                if effective_ctc > total_resolved_earnings:
                    balance = round(effective_ctc - total_resolved_earnings, 2)
                    allowance_key = None
                    for key in list(earnings_breakdown.keys()):
                        if any(x in key.lower() for x in ['fixed allowance', 'special allowance', 'standard allowance', 'allowance']):
                            allowance_key = key
                            break
                    if allowance_key:
                        earnings_breakdown[allowance_key] = round(earnings_breakdown[allowance_key] + balance, 2)
                    else:
                        earnings_breakdown['Fixed Allowance'] = balance

            # Fallback: If Basic Salary computed to 0.00 (or is missing) but effective_ctc > 0.00,
            # set the Basic Salary to the effective_ctc so the employee gets paid!
            has_basic = False
            basic_key = None
            for key in list(earnings_breakdown.keys()):
                if 'basic' in key.lower():
                    has_basic = True
                    basic_key = key
                    break
            
            if effective_ctc > 0.0:
                if not has_basic or earnings_breakdown.get(basic_key, 0.0) == 0.0:
                    key_name = basic_key or 'Basic Salary'
                    earnings_breakdown[key_name] = effective_ctc
                    computed_components['BASIC'] = effective_ctc

            # LOP deduction adjustments (if 'deduction' method)
            if record.salary_calculation_method == 'deduction' and record.lop_days > 0 and denominator > 0:
                full_gross_earnings = sum(earnings_breakdown.values())
                full_deductions_before_lop = sum(deductions_breakdown.values())
                net_pay_before_lop = full_gross_earnings - full_deductions_before_lop
                
                lop_deduction = 0.0
                if record.lop_calculation_base == 'gross':
                    lop_deduction = round(full_gross_earnings * (record.lop_days / denominator), 2)
                elif record.lop_calculation_base == 'net_pay':
                    lop_deduction = round(net_pay_before_lop * (record.lop_days / denominator), 2)
                else: # ctc
                    lop_deduction = round(ctc * (record.lop_days / denominator), 2)
                    
                if lop_deduction > 0:
                    deductions_breakdown['Loss of Pay (LOP)'] = lop_deduction

            # Arrears allocations
            # Held arrears
            arrear_holds = self.env['kim.arrear'].search([
                ('employee_id', '=', emp.id),
                ('held_month', '=', record.month),
                ('held_year', '=', record.year),
                ('status', '=', 'held')
            ])
            held_total = sum(rec.amount_held for rec in arrear_holds)
            if held_total > 0:
                deductions_breakdown['Salary Held (Arrears)'] = round(held_total, 2)
                
            # Paid arrears
            arrear_payouts = self.env['kim.arrear'].search([
                ('employee_id', '=', emp.id),
                ('paid_in_month', '=', record.month),
                ('paid_in_year', '=', record.year),
                ('status', '=', 'paid')
            ])
            paid_total = sum(rec.amount_held for rec in arrear_payouts)
            for payout in arrear_payouts:
                month_name = dict(MONTH_SELECTION).get(payout.held_month, 'Arrear')
                label = f"Arrear Payout ({month_name} {payout.held_year})"
                earnings_breakdown[label] = round(payout.amount_held, 2)

            total_e = round(sum(earnings_breakdown.values()), 2)
            total_d = round(sum(deductions_breakdown.values()), 2)
            net_s = round(total_e - total_d, 2)
            
            full_breakdown = {
                'earnings': earnings_breakdown,
                'deductions': deductions_breakdown,
                'contributions': contributions_breakdown
            }
            
            record.write({
                'basic_salary': ctc,
                'total_earnings': total_e,
                'total_deductions': total_d,
                'net_salary': net_s,
                'arrears_held': held_total,
                'arrears_paid': paid_total,
                'components_breakdown': json.dumps(full_breakdown)
            })

    def button_finalize(self):
        for record in self:
            if record.status == 'finalized':
                continue
            record.compute_payroll_sheet()
            record.write({
                'status': 'finalized',
                'finalized_at': fields.Datetime.now()
            })
            
    def button_recalculate(self):
        for record in self:
            if record.status == 'finalized':
                raise UserError(_("Cannot recalculate a finalized payslip record."))
            record.compute_payroll_sheet()

    def get_breakdown_dict(self):
        self.ensure_one()
        if self.components_breakdown:
            return json.loads(self.components_breakdown)
        return {'earnings': {}, 'deductions': {}, 'contributions': {}}


# ─────────────────────────────────────────────
# BULK PAYSLIPS GENERATION WIZARD
# ─────────────────────────────────────────────
class KimPayrollBulkGenerate(models.TransientModel):
    _name = 'kim.payroll.bulk.generate'
    _description = 'KIM Bulk Payslips Generator'

    month = fields.Selection(MONTH_SELECTION, string='Month', required=True, default=lambda self: str(fields.Date.today().month))
    year = fields.Integer(string='Year', required=True, default=lambda self: fields.Date.today().year)
    
    salary_calculation_method = fields.Selection([
        ('pro_rata', 'Pro-Rata (Reduces base CTC directly)'),
        ('deduction', 'LOP Deduction (Standard CTC + Loss of Pay deduction)')
    ], string='Calculation Method', default='pro_rata', required=True)
    
    lop_calculation_base = fields.Selection([
        ('gross', 'Gross Earnings'),
        ('ctc', 'Basic CTC Salary'),
        ('net_pay', 'Net Pay')
    ], string='LOP Deduction Base', default='gross', required=True)
    
    lop_denominator_basis = fields.Selection([
        ('calendar_days', 'Calendar Days in Month'),
        ('working_days', 'Shift/Working Days in Month')
    ], string='LOP Denominator Basis', default='working_days', required=True)
    
    enable_sandwich_highlight = fields.Boolean(string='Enable Sandwich LOP', default=True)

    def action_bulk_generate(self):
        self.ensure_one()
        employees = self.env['hr.employee'].search([('active', '=', True)])
        created_count = 0
        skipped_count = 0
        
        payslip_obj = self.env['kim.payroll.record']
        
        for emp in employees:
            # Check if payslip already exists
            existing = payslip_obj.search([
                ('employee_id', '=', emp.id),
                ('month', '=', self.month),
                ('year', '=', self.year)
            ])
            if existing:
                skipped_count += 1
                continue
                
            # Create draft payslip
            payslip = payslip_obj.create({
                'employee_id': emp.id,
                'month': self.month,
                'year': self.year,
                'salary_calculation_method': self.salary_calculation_method,
                'lop_calculation_base': self.lop_calculation_base,
                'lop_denominator_basis': self.lop_denominator_basis,
                'enable_sandwich_highlight': self.enable_sandwich_highlight,
                'status': 'draft'
            })
            # Compute sheet
            try:
                payslip.compute_payroll_sheet()
            except Exception as e:
                _logger.error("Failed to compute sheet for bulk: %s", e)
            created_count += 1
            
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Bulk Generation Completed'),
                'message': _('Successfully generated %s payslips. Skipped %s (already existed).') % (created_count, skipped_count),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.act_window',
                    'res_model': 'kim.payroll.record',
                    'view_mode': 'list,form',
                    'domain': [('month', '=', self.month), ('year', '=', self.year)],
                    'target': 'current',
                }
            }
        }
