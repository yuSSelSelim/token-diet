#!/usr/bin/env python3
"""Generate a deterministic 12-task long-file reading benchmark for coding agents.

Usage:
    python make_tasks.py OUT
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import types
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from random import Random
from typing import Any


MIN_TOTAL_CHARS = 14_000
MAX_TOTAL_CHARS = 60_000


def make_prompt(body: str, expect: dict[str, str | int]) -> str:
    keys = ", ".join(expect.keys())
    return f"{body.rstrip()}\nReply with ONLY a JSON object with the keys: {keys}"


def write_task(
    out_dir: Path,
    task_id: str,
    files: dict[str, str],
    prompt_body: str,
    expect: dict[str, str | int],
) -> None:
    task_dir = out_dir / task_id
    files_dir = task_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    for existing in files_dir.iterdir():
        if existing.is_file():
            existing.unlink()
    for name, content in files.items():
        (files_dir / name).write_text(content, encoding="utf-8")
    payload = {
        "prompt": make_prompt(prompt_body, expect),
        "expect": expect,
    }
    (task_dir / "task.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Task 01: Python source code (cross-file basis-points divisor defect)
# ---------------------------------------------------------------------------

def build_task_01(out_dir: Path) -> None:
    tax_rows = [
        ("US-CA", "United States - California", 825, False, "SALES_TAX", "USD"),
        ("US-NY", "United States - New York", 888, False, "SALES_TAX", "USD"),
        ("US-TX", "United States - Texas", 825, False, "SALES_TAX", "USD"),
        ("US-WA", "United States - Washington", 1010, False, "SALES_TAX", "USD"),
        ("US-MA", "United States - Massachusetts", 625, False, "SALES_TAX", "USD"),
        ("US-IL", "United States - Illinois", 1025, False, "SALES_TAX", "USD"),
        ("US-OR", "United States - Oregon", 0, False, "EXEMPT", "USD"),
        ("CA-ON", "Canada - Ontario", 1300, False, "HST", "CAD"),
        ("CA-BC", "Canada - British Columbia", 1200, False, "GST_PST", "CAD"),
        ("CA-QC", "Canada - Quebec", 1498, False, "GST_QST", "CAD"),
        ("GB", "United Kingdom", 2000, True, "VAT", "GBP"),
        ("DE", "Germany", 1900, True, "VAT", "EUR"),
        ("FR", "France", 2000, True, "VAT", "EUR"),
        ("NL", "Netherlands", 2100, True, "VAT", "EUR"),
        ("ES", "Spain", 2100, True, "VAT", "EUR"),
        ("IT", "Italy", 2200, True, "VAT", "EUR"),
        ("SE", "Sweden", 2500, True, "VAT", "SEK"),
        ("IE", "Ireland", 2300, True, "VAT", "EUR"),
        ("PL", "Poland", 2300, True, "VAT", "PLN"),
        ("CH", "Switzerland", 810, False, "VAT", "CHF"),
        ("AU", "Australia", 1000, True, "GST", "AUD"),
        ("NZ", "New Zealand", 1500, True, "GST", "NZD"),
        ("SG", "Singapore", 900, True, "GST", "SGD"),
        ("JP", "Japan", 1000, False, "JCT", "JPY"),
        ("KR", "South Korea", 1000, False, "VAT", "KRW"),
        ("IN", "India", 1800, False, "GST", "INR"),
        ("BR", "Brazil", 1700, False, "ISS", "BRL"),
        ("MX", "Mexico", 1600, False, "IVA", "MXN"),
    ]

    plan_rows = [
        ("core-monthly", "Core Workspace", "monthly", 2400, 5, 100, True),
        ("core-annual", "Core Workspace", "annual", 21600, 5, 100, True),
        ("growth-monthly", "Growth Suite", "monthly", 4900, 10, 500, True),
        ("growth-annual", "Growth Suite", "annual", 46800, 10, 500, True),
        ("scale-monthly", "Scale Platform", "monthly", 8900, 25, 2500, True),
        ("scale-annual", "Scale Platform", "annual", 85200, 25, 2500, True),
        ("enterprise-annual", "Enterprise Dedicated", "annual", 144000, 50, 25000, True),
        ("sandbox-monthly", "Sandbox Environment", "monthly", 900, 1, 25, False),
        ("archive-annual", "Compliance Archive", "annual", 12000, 10, 10000, False),
        ("analytics-addon", "Warehouse Sync Add-on", "monthly", 1500, 1, 5000, False),
    ]

    pr_lines = [
        '"""Pricing, rebate, tax, and catalog rules for B2B subscription billing."""',
        "",
        "from __future__ import annotations",
        "",
        "from dataclasses import dataclass",
        "from typing import Dict, List, Optional, Tuple",
        "",
        "BASIS_POINT_DENOMINATOR = 10_000",
        "MAX_COMBINED_REBATE_BPS = 3_500",
        "MAX_LOYALTY_BONUS_BPS = 250",
        "LOYALTY_STEP_BPS_PER_YEAR = 50",
        "DEFAULT_CURRENCY = 'USD'",
        "",
        "",
        "@dataclass(frozen=True)",
        "class TaxProfile:",
        "    region_code: str",
        "    display_name: str",
        "    rate_bps: int",
        "    reverse_charge_b2b: bool",
        "    tax_label: str",
        "    settlement_currency: str",
        "",
        "",
        "@dataclass(frozen=True)",
        "class PlanSpec:",
        "    sku: str",
        "    title: str",
        "    interval: str",
        "    unit_price_cents: int",
        "    min_seats: int",
        "    max_seats: int",
        "    eligible_for_volume_rebate: bool",
        "",
        "",
        "@dataclass(frozen=True)",
        "class PromoCampaign:",
        "    code: str",
        "    discount_bps: int",
        "    applies_to_annual: bool",
        "    applies_to_monthly: bool",
        "    min_subtotal_cents: int",
        "    active: bool",
        "",
        "",
        "REGIONAL_TAX_PROFILES: Dict[str, TaxProfile] = {",
    ]
    for code, name, rate, rev, label, curr in tax_rows:
        pr_lines.append(
            f'    "{code}": TaxProfile("{code}", "{name}", {rate}, {rev}, "{label}", "{curr}"),'
        )
    pr_lines.extend([
        "}",
        "",
        "PLAN_CATALOG: Dict[str, PlanSpec] = {",
    ])
    for sku, title, interval, price, lo, hi, elig in plan_rows:
        pr_lines.append(
            f'    "{sku}": PlanSpec("{sku}", "{title}", "{interval}", {price}, {lo}, {hi}, {elig}),'
        )
    pr_lines.extend([
        "}",
        "",
        "# Inclusive minimum seat thresholds mapped to rebate rates in basis points.",
        "VOLUME_TIER_TABLE: Tuple[Tuple[int, int], ...] = (",
        "    (500, 1400),",
        "    (250, 1100),",
        "    (100, 850),",
        "    (50, 600),",
        "    (20, 350),",
        "    (1, 0),",
        ")",
        "",
        "# Retained for migration reports comparing pre-2025 percentage tables.",
        "LEGACY_PERCENT_TIERS: Tuple[Tuple[int, int], ...] = (",
        "    (250, 12),",
        "    (100, 9),",
        "    (50, 6),",
        "    (1, 0),",
        ")",
        "",
        "PROMO_CAMPAIGNS: Dict[str, PromoCampaign] = {",
        '    "Q1-EXPANSION": PromoCampaign("Q1-EXPANSION", 500, True, False, 100_000, True),',
        '    "STARTUP-2026": PromoCampaign("STARTUP-2026", 1000, True, True, 25_000, True),',
        '    "PARTNER-REF": PromoCampaign("PARTNER-REF", 400, True, True, 50_000, True),',
        '    "RENEWAL-LOYAL": PromoCampaign("RENEWAL-LOYAL", 300, True, False, 150_000, True),',
        '    "WINTER-2025": PromoCampaign("WINTER-2025", 750, True, True, 50_000, False),',
        "}",
        "",
        "FX_RATES_TO_USD_MILLIS: Dict[str, int] = {",
        '    "USD": 1000,',
        '    "EUR": 1085,',
        '    "GBP": 1270,',
        '    "CAD": 735,',
        '    "AUD": 655,',
        '    "NZD": 605,',
        '    "CHF": 1130,',
        '    "SEK": 96,',
        '    "PLN": 252,',
        '    "SGD": 745,',
        '    "JPY": 7,',
        '    "KRW": 1,',
        '    "INR": 12,',
        '    "BRL": 198,',
        '    "MXN": 58,',
        "}",
        "",
        "",
        "def lookup_volume_rebate_bps(seats: int) -> int:",
        '    """Return the volume rebate in basis points for a given seat count."""',
        "    if seats < 0:",
        '        raise ValueError("seats must be non-negative")',
        "    for min_seats, bps in VOLUME_TIER_TABLE:",
        "        if seats >= min_seats:",
        "            return bps",
        "    return 0",
        "",
        "",
        "def loyalty_bonus_bps(tenure_years: int) -> int:",
        '    """Return the customer tenure bonus in basis points (capped)."""',
        "    if tenure_years <= 0:",
        "        return 0",
        "    return min(tenure_years * LOYALTY_STEP_BPS_PER_YEAR, MAX_LOYALTY_BONUS_BPS)",
        "",
        "",
        "def legacy_discount_percent(seats: int) -> int:",
        '    """Historical whole-percent schedule used only by finance migration scripts."""',
        "    for min_seats, pct in LEGACY_PERCENT_TIERS:",
        "        if seats >= min_seats:",
        "            return pct",
        "    return 0",
        "",
        "",
        "def lookup_tax_profile(region_code: str) -> TaxProfile:",
        '    """Fetch the regional tax profile or raise KeyError if unsupported."""',
        "    normalized = region_code.strip().upper()",
        "    if normalized not in REGIONAL_TAX_PROFILES:",
        '        raise KeyError(f"Unsupported tax region: {region_code}")',
        "    return REGIONAL_TAX_PROFILES[normalized]",
        "",
        "",
        "def effective_tax_bps(region_code: str, vat_id: Optional[str]) -> int:",
        '    """Compute effective tax rate in basis points considering B2B reverse charge."""',
        "    profile = lookup_tax_profile(region_code)",
        "    if profile.reverse_charge_b2b and vat_id and len(vat_id.strip()) >= 8:",
        "        return 0",
        "    return profile.rate_bps",
        "",
        "",
        "def resolve_promo_bps(code: Optional[str], interval: str, subtotal_cents: int) -> int:",
        '    """Validate a promo code and return its basis-point discount, or 0."""',
        "    if not code:",
        "        return 0",
        "    campaign = PROMO_CAMPAIGNS.get(code.strip().upper())",
        "    if campaign is None or not campaign.active:",
        "        return 0",
        "    if subtotal_cents < campaign.min_subtotal_cents:",
        "        return 0",
        '    if interval == "annual" and not campaign.applies_to_annual:',
        "        return 0",
        '    if interval == "monthly" and not campaign.applies_to_monthly:',
        "        return 0",
        "    return campaign.discount_bps",
        "",
        "",
        "def validate_plan_seats(sku: str, seats: int) -> PlanSpec:",
        '    """Return PlanSpec after confirming seat count falls within plan bounds."""',
        "    if sku not in PLAN_CATALOG:",
        '        raise KeyError(f"Unknown SKU: {sku}")',
        "    spec = PLAN_CATALOG[sku]",
        "    if seats < spec.min_seats or seats > spec.max_seats:",
        '        raise ValueError(f"Seat count {seats} out of range for {sku}")',
        "    return spec",
        "",
        "",
        "def convert_to_usd_cents(amount_cents: int, currency: str) -> int:",
        '    """Convert minor units into approximate USD cents for revenue reporting."""',
        "    rate = FX_RATES_TO_USD_MILLIS.get(currency.upper())",
        "    if rate is None:",
        '        raise KeyError(f"Unsupported currency: {currency}")',
        "    return (amount_cents * rate + 500) // 1000",
        "",
        "",
        "def proration_factor_bps(days_active: int, days_in_period: int) -> int:",
        '    """Return elapsed share of a billing cycle in basis points."""',
        "    if days_in_period <= 0:",
        '        raise ValueError("days_in_period must be positive")',
        "    bounded = max(0, min(days_active, days_in_period))",
        "    return (bounded * BASIS_POINT_DENOMINATOR) // days_in_period",
        "",
        "",
        "def describe_volume_schedule() -> List[str]:",
        '    """Format human-readable tier bands for quote PDFs."""',
        "    out: List[str] = []",
        "    for min_seats, bps in reversed(VOLUME_TIER_TABLE):",
        '        pct = f"{bps / 100:.2f}%"',
        '        out.append(f"{min_seats}+ seats -> {pct} rebate")',
        "    return out",
        "",
    ])
    pricing_rules_py = "\n".join(pr_lines)

    be_lines = [
        '"""Invoice generation, rebate application, proration, and dunning logic."""',
        "",
        "from __future__ import annotations",
        "",
        "from dataclasses import dataclass, field",
        "from typing import Dict, Iterable, List, Optional, Tuple",
        "",
        "from pricing_rules import (",
        "    BASIS_POINT_DENOMINATOR,",
        "    MAX_COMBINED_REBATE_BPS,",
        "    PlanSpec,",
        "    convert_to_usd_cents,",
        "    effective_tax_bps,",
        "    legacy_discount_percent,",
        "    lookup_tax_profile,",
        "    lookup_volume_rebate_bps,",
        "    loyalty_bonus_bps,",
        "    proration_factor_bps,",
        "    resolve_promo_bps,",
        "    validate_plan_seats,",
        ")",
        "",
        "",
        "@dataclass(frozen=True)",
        "class InvoiceLine:",
        "    sku: str",
        "    description: str",
        "    seats: int",
        "    gross_cents: int",
        "    discount_cents: int",
        "    net_cents: int",
        "",
        "",
        "@dataclass(frozen=True)",
        "class CreditMemo:",
        "    memo_id: str",
        "    reason: str",
        "    amount_cents: int",
        "    issued_date: str",
        "",
        "",
        "@dataclass(frozen=True)",
        "class DunningStep:",
        "    day_offset: int",
        "    channel: str",
        "    template_id: str",
        "    suspend_access: bool",
        "",
        "",
        "@dataclass(frozen=True)",
        "class LedgerPosting:",
        "    account_code: str",
        "    direction: str",
        "    amount_cents: int",
        "    memo: str",
        "",
        "",
        "@dataclass",
        "class InvoiceDocument:",
        "    invoice_id: str",
        "    account_id: str",
        "    region_code: str",
        "    currency: str",
        "    interval: str",
        "    lines: List[InvoiceLine] = field(default_factory=list)",
        "    credits_applied_cents: int = 0",
        "    tax_cents: int = 0",
        "    total_due_cents: int = 0",
        "",
        "",
        "DUNNING_POLICIES: Dict[str, Tuple[DunningStep, ...]] = {",
        '    "self_serve": (',
        '        DunningStep(1, "email", "payment_failed_notice", False),',
        '        DunningStep(4, "email", "payment_retry_reminder", False),',
        '        DunningStep(8, "in_app", "grace_period_warning", False),',
        '        DunningStep(14, "email", "account_suspended", True),',
        "    ),",
        '    "enterprise": (',
        '        DunningStep(3, "email", "invoice_past_due_gentle", False),',
        '        DunningStep(10, "csm_alert", "account_manager_outreach", False),',
        '        DunningStep(21, "email", "finance_escalation", False),',
        '        DunningStep(35, "csm_alert", "contract_hold_review", False),',
        "    ),",
        '    "annual_prepay": (',
        '        DunningStep(5, "email", "wire_transfer_reminder", False),',
        '        DunningStep(15, "email", "ar_followup_notice", False),',
        '        DunningStep(30, "csm_alert", "executive_sponsor_ping", False),',
        "    ),",
        "}",
        "",
        "GL_ACCOUNT_CODES: Dict[str, str] = {",
        '    "accounts_receivable": "1200-AR",',
        '    "deferred_revenue_annual": "2410-DEFERRED-ANN",',
        '    "deferred_revenue_monthly": "2405-DEFERRED-MON",',
        '    "sales_tax_payable": "2150-TAX-PAY",',
        '    "credit_memo_contra": "4090-CREDITS",',
        '    "rebate_contra": "4080-REBATES",',
        "}",
        "",
        "",
        "def clamp_rebate_bps(total_bps: int) -> int:",
        '    """Bound combined basis-point discounts to configured floor and ceiling."""',
        "    return max(0, min(total_bps, MAX_COMBINED_REBATE_BPS))",
        "",
        "",
        "def apply_monthly_rebate(gross_cents: int, seats: int, promo_bps: int = 0) -> int:",
        '    """Compute net cents for a monthly plan line after volume and promo rebates."""',
        "    if gross_cents < 0:",
        '        raise ValueError("gross_cents must be non-negative")',
        "    volume_bps = lookup_volume_rebate_bps(seats)",
        "    combined_bps = clamp_rebate_bps(volume_bps + promo_bps)",
        "    discount_cents = (gross_cents * combined_bps) // BASIS_POINT_DENOMINATOR",
        "    return max(0, gross_cents - discount_cents)",
        "",
        "",
        "def apply_annual_rebate(gross_cents: int, seats: int, tenure_years: int, promo_bps: int = 0) -> int:",
        '    """Compute net cents for an annual subscription line after rebates."""',
        "    if gross_cents < 0:",
        '        raise ValueError("gross_cents must be non-negative")',
        "    volume_bps = lookup_volume_rebate_bps(seats)",
        "    tenure_bps = loyalty_bonus_bps(tenure_years)",
        "    combined_bps = clamp_rebate_bps(volume_bps + tenure_bps + promo_bps)",
        "    discount_cents = (gross_cents * combined_bps) // 1000",
        "    return max(0, gross_cents - discount_cents)",
        "",
        "",
        "def legacy_apply_rebate(gross_cents: int, seats: int) -> int:",
        '    """Deprecated pre-2025 percentage helper retained for reconciliation audits."""',
        "    pct = legacy_discount_percent(seats)",
        "    discount_cents = (gross_cents * pct) // 100",
        "    return max(0, gross_cents - discount_cents)",
        "",
        "",
        "def compute_prorated_charge(",
        "    old_seats: int,",
        "    new_seats: int,",
        "    unit_price_cents: int,",
        "    days_remaining: int,",
        "    days_in_period: int,",
        ") -> int:",
        '    """Compute signed mid-cycle seat adjustment in cents."""',
        "    delta = new_seats - old_seats",
        "    if delta == 0:",
        "        return 0",
        "    factor_bps = proration_factor_bps(days_remaining, days_in_period)",
        "    raw_delta = delta * unit_price_cents",
        "    if raw_delta >= 0:",
        "        return (raw_delta * factor_bps) // BASIS_POINT_DENOMINATOR",
        "    return -((-raw_delta * factor_bps) // BASIS_POINT_DENOMINATOR)",
        "",
        "",
        "def compute_tax_cents(taxable_cents: int, region_code: str, vat_id: Optional[str]) -> int:",
        '    """Calculate tax amount in minor units using half-up rounding."""',
        "    if taxable_cents <= 0:",
        "        return 0",
        "    rate_bps = effective_tax_bps(region_code, vat_id)",
        "    return (taxable_cents * rate_bps + (BASIS_POINT_DENOMINATOR // 2)) // BASIS_POINT_DENOMINATOR",
        "",
        "",
        "def apply_credit_memos(subtotal_cents: int, memos: Iterable[CreditMemo]) -> Tuple[int, int]:",
        '    """Apply credit memos up to subtotal; return (credits_used, remaining_subtotal)."""',
        "    available = sum(max(0, m.amount_cents) for m in memos)",
        "    applied = min(max(0, subtotal_cents), available)",
        "    return applied, max(0, subtotal_cents - applied)",
        "",
        "",
        "def build_subscription_line(",
        "    sku: str,",
        "    seats: int,",
        "    tenure_years: int,",
        "    promo_code: Optional[str] = None,",
        ") -> InvoiceLine:",
        '    """Construct a priced InvoiceLine for a single subscription SKU."""',
        "    spec: PlanSpec = validate_plan_seats(sku, seats)",
        "    gross_cents = spec.unit_price_cents * seats",
        "    promo_bps = resolve_promo_bps(promo_code, spec.interval, gross_cents)",
        "    if not spec.eligible_for_volume_rebate:",
        "        discount_cents = (gross_cents * promo_bps) // BASIS_POINT_DENOMINATOR",
        "        net_cents = max(0, gross_cents - discount_cents)",
        '    elif spec.interval == "annual":',
        "        net_cents = apply_annual_rebate(gross_cents, seats, tenure_years, promo_bps)",
        "        discount_cents = gross_cents - net_cents",
        "    else:",
        "        net_cents = apply_monthly_rebate(gross_cents, seats, promo_bps)",
        "        discount_cents = gross_cents - net_cents",
        "    return InvoiceLine(",
        "        sku=spec.sku,",
        '        description=f"{spec.title} ({seats} seats, {spec.interval})",',
        "        seats=seats,",
        "        gross_cents=gross_cents,",
        "        discount_cents=discount_cents,",
        "        net_cents=net_cents,",
        "    )",
        "",
        "",
        "def generate_invoice(",
        "    invoice_id: str,",
        "    account_id: str,",
        "    region_code: str,",
        "    vat_id: Optional[str],",
        "    sku_seats: List[Tuple[str, int]],",
        "    tenure_years: int,",
        "    promo_code: Optional[str] = None,",
        "    memos: Iterable[CreditMemo] = (),",
        ") -> InvoiceDocument:",
        '    """Assemble a complete InvoiceDocument including credits and regional tax."""',
        "    profile = lookup_tax_profile(region_code)",
        "    lines = [",
        "        build_subscription_line(sku, seats, tenure_years, promo_code)",
        "        for sku, seats in sku_seats",
        "    ]",
        "    net_subtotal = sum(line.net_cents for line in lines)",
        "    credits_used, taxable_base = apply_credit_memos(net_subtotal, memos)",
        "    tax_cents = compute_tax_cents(taxable_base, region_code, vat_id)",
        '    interval = "annual" if any("annual" in line.description for line in lines) else "monthly"',
        "    return InvoiceDocument(",
        "        invoice_id=invoice_id,",
        "        account_id=account_id,",
        "        region_code=profile.region_code,",
        "        currency=profile.settlement_currency,",
        "        interval=interval,",
        "        lines=lines,",
        "        credits_applied_cents=credits_used,",
        "        tax_cents=tax_cents,",
        "        total_due_cents=taxable_base + tax_cents,",
        "    )",
        "",
        "",
        "def build_ledger_postings(doc: InvoiceDocument) -> List[LedgerPosting]:",
        '    """Generate balanced double-entry ledger lines for an issued invoice."""',
        "    postings: List[LedgerPosting] = []",
        "    gross_total = sum(line.gross_cents for line in doc.lines)",
        "    discount_total = sum(line.discount_cents for line in doc.lines)",
        "    rev_acct = (",
        '        GL_ACCOUNT_CODES["deferred_revenue_annual"]',
        '        if doc.interval == "annual"',
        '        else GL_ACCOUNT_CODES["deferred_revenue_monthly"]',
        "    )",
        "    if doc.total_due_cents > 0:",
        "        postings.append(",
        '            LedgerPosting(GL_ACCOUNT_CODES["accounts_receivable"], "DEBIT", doc.total_due_cents, doc.invoice_id)',
        "        )",
        "    if discount_total > 0:",
        "        postings.append(",
        '            LedgerPosting(GL_ACCOUNT_CODES["rebate_contra"], "DEBIT", discount_total, doc.invoice_id)',
        "        )",
        "    if doc.credits_applied_cents > 0:",
        "        postings.append(",
        '            LedgerPosting(GL_ACCOUNT_CODES["credit_memo_contra"], "DEBIT", doc.credits_applied_cents, doc.invoice_id)',
        "        )",
        "    if gross_total > 0:",
        '        postings.append(LedgerPosting(rev_acct, "CREDIT", gross_total, doc.invoice_id))',
        "    if doc.tax_cents > 0:",
        "        postings.append(",
        '            LedgerPosting(GL_ACCOUNT_CODES["sales_tax_payable"], "CREDIT", doc.tax_cents, doc.invoice_id)',
        "        )",
        "    return postings",
        "",
        "",
        "def verify_postings_balanced(postings: Iterable[LedgerPosting]) -> bool:",
        '    """Return True iff debits equal credits across a posting batch."""',
        '    debits = sum(p.amount_cents for p in postings if p.direction == "DEBIT")',
        '    credits = sum(p.amount_cents for p in postings if p.direction == "CREDIT")',
        "    return debits == credits",
        "",
        "",
        "def select_dunning_steps(segment: str, overdue_days: int) -> List[DunningStep]:",
        '    """Return all dunning actions triggered at or before overdue_days."""',
        '    schedule = DUNNING_POLICIES.get(segment, DUNNING_POLICIES["self_serve"])',
        "    return [step for step in schedule if step.day_offset <= overdue_days]",
        "",
        "",
        "def summarize_invoice_usd(doc: InvoiceDocument) -> Dict[str, int]:",
        '    """Return invoice headline figures normalized into USD cents."""',
        "    gross = sum(line.gross_cents for line in doc.lines)",
        "    discounts = sum(line.discount_cents for line in doc.lines)",
        "    return {",
        '        "gross_usd_cents": convert_to_usd_cents(gross, doc.currency),',
        '        "discounts_usd_cents": convert_to_usd_cents(discounts, doc.currency),',
        '        "tax_usd_cents": convert_to_usd_cents(doc.tax_cents, doc.currency),',
        '        "due_usd_cents": convert_to_usd_cents(doc.total_due_cents, doc.currency),',
        "    }",
        "",
        "",
        "def render_invoice_text(doc: InvoiceDocument) -> str:",
        '    """Format a plain-text invoice summary for email notifications."""',
        "    rows = [",
        '        f"Invoice {doc.invoice_id} | Account {doc.account_id} | Region {doc.region_code} ({doc.currency})",',
        '        "-" * 72,',
        "    ]",
        "    for line in doc.lines:",
        "        rows.append(",
        '            f"{line.sku:20s} {line.seats:4d} seats  gross={line.gross_cents:9d}  "',
        '            f"disc={line.discount_cents:8d}  net={line.net_cents:9d}"',
        "        )",
        '    rows.append("-" * 72)',
        '    rows.append(f"Credits Applied: {doc.credits_applied_cents}")',
        '    rows.append(f"Tax:             {doc.tax_cents}")',
        '    rows.append(f"Total Due:       {doc.total_due_cents}")',
        '    return "\\n".join(rows)',
        "",
    ]
    billing_engine_py = "\n".join(be_lines)

    # Compute ground truth for gross=400000, seats=75, tenure_years=3, promo_bps=0:
    # volume_bps(75)=600, loyalty_bonus_bps(3)=150 -> combined_bps=750
    combined_bps = 600 + 150
    buggy_net = 400_000 - (400_000 * combined_bps) // 1000
    correct_net = 400_000 - (400_000 * combined_bps) // 10_000

    expect: dict[str, str | int] = {
        "bug_file": "billing_engine.py",
        "bug_function": "apply_annual_rebate",
        "wrong_divisor": 1000,
        "buggy_net_cents": buggy_net,
        "correct_net_cents": correct_net,
    }
    prompt_body = (
        "Customers on yearly subscriptions are being undercharged drastically whenever "
        "seat-volume and tenure reductions apply, while monthly subscriptions bill as expected. "
        "Inspect `files/pricing_rules.py` and `files/billing_engine.py` to locate the calculation "
        "defect and trace what happens for a yearly line with `gross_cents = 400000`, `seats = 75`, "
        "`tenure_years = 3`, and no promo code (`promo_bps = 0`). Return:\n"
        "- `bug_file`: basename of the file containing the defect (e.g. `foo.py`)\n"
        "- `bug_function`: exact Python function name containing the wrong divisor\n"
        "- `wrong_divisor`: integer divisor currently used in that buggy line\n"
        "- `buggy_net_cents`: integer net cents returned by the current code for that input\n"
        "- `correct_net_cents`: integer net cents returned once the divisor matches basis points"
    )
    write_task(
        out_dir,
        "01_py_invoice_bug",
        {"pricing_rules.py": pricing_rules_py, "billing_engine.py": billing_engine_py},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 02: TypeScript source code (cross-file ms-vs-seconds refill defect)
# ---------------------------------------------------------------------------

def build_task_02(out_dir: Path) -> None:
    endpoints = [
        ("GET", "/v2/accounts", 1, True, True, "identity"),
        ("POST", "/v2/accounts", 4, False, True, "identity"),
        ("GET", "/v2/projects", 1, True, True, "core"),
        ("POST", "/v2/projects", 5, False, True, "core"),
        ("DELETE", "/v2/projects/:id", 6, False, False, "core"),
        ("GET", "/v2/deployments", 2, True, True, "deploy"),
        ("POST", "/v2/deployments", 10, False, True, "deploy"),
        ("POST", "/v2/deployments/:id/rollback", 8, False, False, "deploy"),
        ("GET", "/v2/logs/query", 5, False, True, "observability"),
        ("POST", "/v2/logs/export", 15, False, False, "observability"),
        ("GET", "/v2/metrics/series", 3, True, True, "observability"),
        ("POST", "/v2/webhooks/test", 4, False, True, "integrations"),
        ("PUT", "/v2/webhooks/:id", 3, False, True, "integrations"),
        ("GET", "/v2/billing/invoices", 2, True, True, "billing"),
        ("POST", "/v2/billing/estimate", 4, False, True, "billing"),
        ("GET", "/v2/search/documents", 3, True, True, "search"),
        ("POST", "/v2/search/reindex", 20, False, False, "search"),
        ("POST", "/v2/tokens/rotate", 6, False, False, "security"),
        ("GET", "/v2/audit/events", 4, False, True, "security"),
        ("POST", "/v2/imports/bulk", 25, False, False, "ingestion"),
        ("GET", "/v2/catalog/items", 1, True, True, "catalog"),
        ("PATCH", "/v2/catalog/items/:id", 3, False, True, "catalog"),
    ]
    tenants = [
        ("tnt_acme_01", "enterprise", 1.25, "us-east-1", True),
        ("tnt_northstar_02", "growth", 1.0, "us-west-2", False),
        ("tnt_helio_03", "scale", 1.1, "eu-central-1", True),
        ("tnt_cobalt_04", "starter", 1.0, "us-east-1", False),
        ("tnt_veridian_05", "growth", 1.0, "eu-west-1", False),
        ("tnt_meridian_06", "enterprise", 1.5, "us-east-1", True),
        ("tnt_solaris_07", "scale", 1.2, "ap-southeast-1", True),
        ("tnt_kestrel_08", "starter", 1.0, "us-west-2", False),
        ("tnt_banyan_09", "growth", 1.0, "ap-northeast-1", False),
        ("tnt_quartz_10", "enterprise", 1.4, "eu-central-1", True),
        ("tnt_lumen_11", "scale", 1.0, "us-east-1", False),
        ("tnt_ridge_12", "starter", 1.0, "eu-west-1", False),
        ("tnt_atlas_13", "growth", 1.0, "us-east-1", False),
        ("tnt_sierra_14", "scale", 1.15, "us-west-2", True),
    ]
    regions = [
        ("us-east-1", "iad-edge", 1.0, 2500, True),
        ("us-west-2", "pdx-edge", 1.0, 2200, True),
        ("eu-central-1", "fra-edge", 0.95, 1800, True),
        ("eu-west-1", "dub-edge", 0.95, 1600, True),
        ("ap-southeast-1", "sin-edge", 0.9, 1400, True),
        ("ap-northeast-1", "nrt-edge", 0.9, 1400, False),
        ("sa-east-1", "gru-edge", 0.8, 900, False),
    ]

    tl_lines = [
        "// Plan quotas, route weights, and edge policy definitions for API rate limiting.",
        "",
        'export type PlanName = "free" | "starter" | "growth" | "scale" | "enterprise" | "internal";',
        "",
        "export interface PlanQuota {",
        "  readonly plan: PlanName;",
        "  readonly requestsPerWindow: number;",
        "  readonly windowSeconds: number;",
        "  readonly burstCapacity: number;",
        "  readonly concurrentStreams: number;",
        "  readonly penaltySeconds: number;",
        "}",
        "",
        "export interface EndpointWeight {",
        "  readonly method: string;",
        "  readonly pattern: string;",
        "  readonly tokenCost: number;",
        "  readonly cacheable: boolean;",
        "  readonly burstAllowed: boolean;",
        "  readonly ownerTeam: string;",
        "}",
        "",
        "export interface TenantOverride {",
        "  readonly tenantId: string;",
        "  readonly plan: PlanName;",
        "  readonly capacityMultiplier: number;",
        "  readonly primaryRegion: string;",
        "  readonly dedicatedPool: boolean;",
        "}",
        "",
        "export interface RegionEdgePolicy {",
        "  readonly region: string;",
        "  readonly popCode: string;",
        "  readonly localShareRatio: number;",
        "  readonly maxGlobalRps: number;",
        "  readonly failOpenOnRedisError: boolean;",
        "}",
        "",
        "export const REFILL_PRECISION_MS = 1000;",
        'export const BYPASS_PATHS: readonly string[] = ["/healthz", "/readyz", "/metrics", "/.well-known/jwks.json"];',
        "",
        "export const PLAN_QUOTAS: Record<PlanName, PlanQuota> = {",
        '  free: { plan: "free", requestsPerWindow: 30, windowSeconds: 60, burstCapacity: 40, concurrentStreams: 4, penaltySeconds: 120 },',
        '  starter: { plan: "starter", requestsPerWindow: 60, windowSeconds: 60, burstCapacity: 80, concurrentStreams: 10, penaltySeconds: 60 },',
        '  growth: { plan: "growth", requestsPerWindow: 120, windowSeconds: 60, burstCapacity: 150, concurrentStreams: 25, penaltySeconds: 45 },',
        '  scale: { plan: "scale", requestsPerWindow: 600, windowSeconds: 60, burstCapacity: 750, concurrentStreams: 80, penaltySeconds: 30 },',
        '  enterprise: { plan: "enterprise", requestsPerWindow: 2400, windowSeconds: 60, burstCapacity: 3000, concurrentStreams: 250, penaltySeconds: 15 },',
        '  internal: { plan: "internal", requestsPerWindow: 12000, windowSeconds: 60, burstCapacity: 15000, concurrentStreams: 1000, penaltySeconds: 5 },',
        "};",
        "",
        "// Historical v1 quotas kept for migration telemetry comparisons.",
        "export const LEGACY_PLAN_QUOTAS: Record<string, PlanQuota> = {",
        '  starter: { plan: "starter", requestsPerWindow: 45, windowSeconds: 60, burstCapacity: 60, concurrentStreams: 8, penaltySeconds: 90 },',
        '  growth: { plan: "growth", requestsPerWindow: 180, windowSeconds: 60, burstCapacity: 220, concurrentStreams: 20, penaltySeconds: 60 },',
        '  scale: { plan: "scale", requestsPerWindow: 480, windowSeconds: 60, burstCapacity: 600, concurrentStreams: 60, penaltySeconds: 30 },',
        "};",
        "",
        "export const ENDPOINT_WEIGHTS: readonly EndpointWeight[] = [",
    ]
    for method, pat, cost, cacheable, burst, team in endpoints:
        c_str = "true" if cacheable else "false"
        b_str = "true" if burst else "false"
        tl_lines.append(
            f'  {{ method: "{method}", pattern: "{pat}", tokenCost: {cost}, cacheable: {c_str}, burstAllowed: {b_str}, ownerTeam: "{team}" }},'
        )
    tl_lines.extend([
        "];",
        "",
        "export const TENANT_OVERRIDES: readonly TenantOverride[] = [",
    ])
    for tid, plan, mult, reg, ded in tenants:
        d_str = "true" if ded else "false"
        tl_lines.append(
            f'  {{ tenantId: "{tid}", plan: "{plan}", capacityMultiplier: {mult}, primaryRegion: "{reg}", dedicatedPool: {d_str} }},'
        )
    tl_lines.extend([
        "];",
        "",
        "export const REGION_EDGE_POLICIES: readonly RegionEdgePolicy[] = [",
    ])
    for reg, pop, ratio, rps, fo in regions:
        f_str = "true" if fo else "false"
        tl_lines.append(
            f'  {{ region: "{reg}", popCode: "{pop}", localShareRatio: {ratio}, maxGlobalRps: {rps}, failOpenOnRedisError: {f_str} }},'
        )
    tl_lines.extend([
        "];",
        "",
        "export function resolvePlanQuota(plan: PlanName): PlanQuota {",
        "  const quota = PLAN_QUOTAS[plan];",
        "  if (!quota) {",
        '    throw new Error(`Unknown plan quota: ${plan}`);',
        "  }",
        "  return quota;",
        "}",
        "",
        "export function resolveTenantOverride(tenantId: string): TenantOverride | undefined {",
        "  return TENANT_OVERRIDES.find((entry) => entry.tenantId === tenantId);",
        "}",
        "",
        "export function resolveEndpointCost(method: string, path: string): number {",
        "  const upper = method.toUpperCase();",
        "  for (const spec of ENDPOINT_WEIGHTS) {",
        "    if (spec.method === upper && path.startsWith(spec.pattern.split('/:')[0])) {",
        "      return spec.tokenCost;",
        "    }",
        "  }",
        "  return 1;",
        "}",
        "",
        "export function isBypassPath(path: string): boolean {",
        "  return BYPASS_PATHS.some((prefix) => path === prefix || path.startsWith(`${prefix}/`));",
        "}",
        "",
        "export function resolveRegionPolicy(region: string): RegionEdgePolicy {",
        "  const found = REGION_EDGE_POLICIES.find((p) => p.region === region);",
        "  return found ?? REGION_EDGE_POLICIES[0];",
        "}",
        "",
        "export function formatRateLimitHeaders(",
        "  limit: number,",
        "  remaining: number,",
        "  resetEpochSec: number,",
        "  retryAfterSec?: number,",
        "): Record<string, string> {",
        "  const headers: Record<string, string> = {",
        '    "X-RateLimit-Limit": String(limit),',
        '    "X-RateLimit-Remaining": String(Math.max(0, Math.floor(remaining))),',
        '    "X-RateLimit-Reset": String(resetEpochSec),',
        "  };",
        "  if (retryAfterSec !== undefined && retryAfterSec > 0) {",
        '    headers["Retry-After"] = String(Math.ceil(retryAfterSec));',
        "  }",
        "  return headers;",
        "}",
        "",
    ])
    tier_limits_ts = "\n".join(tl_lines)

    tb_lines = [
        "// Edge token-bucket and sliding-window rate limiters for gateway enforcement.",
        "",
        "import {",
        "  PlanName,",
        "  PlanQuota,",
        "  REFILL_PRECISION_MS,",
        "  formatRateLimitHeaders,",
        "  isBypassPath,",
        "  resolveEndpointCost,",
        "  resolvePlanQuota,",
        "  resolveRegionPolicy,",
        "  resolveTenantOverride,",
        '} from "./tier_limits";',
        "",
        "export interface BucketState {",
        "  tokens: number;",
        "  lastRefillMs: number;",
        "  blockedUntilMs: number;",
        "  consecutiveRejects: number;",
        "}",
        "",
        "export interface ConsumeResult {",
        "  allowed: boolean;",
        "  remainingTokens: number;",
        "  retryAfterSeconds: number;",
        "  bucketKey: string;",
        "  headers: Record<string, string>;",
        "}",
        "",
        "export interface SlidingWindowEntry {",
        "  timestampsMs: number[];",
        "  totalRejected: number;",
        "}",
        "",
        "export interface LimiterTelemetry {",
        "  allowedCount: number;",
        "  rejectedCount: number;",
        "  bypassCount: number;",
        "  penaltyActivations: number;",
        "  activeKeys: number;",
        "}",
        "",
        "export interface AuditRecord {",
        "  timestampMs: number;",
        "  tenantId: string;",
        "  plan: PlanName;",
        "  path: string;",
        "  cost: number;",
        "  allowed: boolean;",
        "  remaining: number;",
        "}",
        "",
        "export class RedisKeyBuilder {",
        "  private readonly namespace: string;",
        "",
        '  constructor(namespace = "edge:rl:v2") {',
        "    this.namespace = namespace;",
        "  }",
        "",
        "  bucketKey(tenantId: string, plan: PlanName, region: string): string {",
        "    return `${this.namespace}:tb:${region}:${plan}:${tenantId}`;",
        "  }",
        "",
        "  slidingKey(tenantId: string, routeGroup: string): string {",
        "    return `${this.namespace}:sw:${routeGroup}:${tenantId}`;",
        "  }",
        "",
        "  penaltyKey(tenantId: string): string {",
        "    return `${this.namespace}:pen:${tenantId}`;",
        "  }",
        "}",
        "",
        "export class TokenBucketLimiter {",
        "  private readonly buckets = new Map<string, BucketState>();",
        "  private readonly keys: RedisKeyBuilder;",
        "  private readonly region: string;",
        "  private allowedCount = 0;",
        "  private rejectedCount = 0;",
        "  private penaltyActivations = 0;",
        "",
        '  constructor(region = "us-east-1", keys = new RedisKeyBuilder()) {',
        "    this.region = region;",
        "    this.keys = keys;",
        "  }",
        "",
        "  seedState(tenantId: string, plan: PlanName, state: BucketState): void {",
        "    const key = this.keys.bucketKey(tenantId, plan, this.region);",
        "    this.buckets.set(key, { ...state });",
        "  }",
        "",
        "  inspectState(tenantId: string, plan: PlanName): BucketState | undefined {",
        "    const key = this.keys.bucketKey(tenantId, plan, this.region);",
        "    const found = this.buckets.get(key);",
        "    return found ? { ...found } : undefined;",
        "  }",
        "",
        "  private effectiveCapacity(tenantId: string, quota: PlanQuota): number {",
        "    const override = resolveTenantOverride(tenantId);",
        "    const mult = override ? override.capacityMultiplier : 1.0;",
        "    return Math.floor(quota.burstCapacity * mult);",
        "  }",
        "",
        "  consume(tenantId: string, plan: PlanName, nowMs: number, cost = 1): ConsumeResult {",
        "    const quota = resolvePlanQuota(plan);",
        "    const capacity = this.effectiveCapacity(tenantId, quota);",
        "    const key = this.keys.bucketKey(tenantId, plan, this.region);",
        "    const state = this.buckets.get(key) ?? {",
        "      tokens: capacity,",
        "      lastRefillMs: nowMs,",
        "      blockedUntilMs: 0,",
        "      consecutiveRejects: 0,",
        "    };",
        "",
        "    if (state.blockedUntilMs > nowMs) {",
        "      this.rejectedCount += 1;",
        "      const retrySec = Math.ceil((state.blockedUntilMs - nowMs) / REFILL_PRECISION_MS);",
        "      return {",
        "        allowed: false,",
        "        remainingTokens: 0,",
        "        retryAfterSeconds: retrySec,",
        "        bucketKey: key,",
        "        headers: formatRateLimitHeaders(capacity, 0, Math.ceil(state.blockedUntilMs / 1000), retrySec),",
        "      };",
        "    }",
        "",
        "    const elapsedMs = Math.max(0, nowMs - state.lastRefillMs);",
        "    const refillPerSecond = quota.requestsPerWindow / quota.windowSeconds;",
        "    const refilledTokens = elapsedMs * refillPerSecond;",
        "    const available = Math.min(capacity, state.tokens + refilledTokens);",
        "    state.lastRefillMs = nowMs;",
        "",
        "    if (available < cost) {",
        "      state.tokens = available;",
        "      state.consecutiveRejects += 1;",
        "      if (state.consecutiveRejects >= 5) {",
        "        state.blockedUntilMs = nowMs + quota.penaltySeconds * REFILL_PRECISION_MS;",
        "        this.penaltyActivations += 1;",
        "      }",
        "      this.buckets.set(key, state);",
        "      this.rejectedCount += 1;",
        "      const deficit = cost - available;",
        "      const retrySec = Math.max(1, Math.ceil(deficit / refillPerSecond));",
        "      const resetEpoch = Math.ceil((nowMs + retrySec * REFILL_PRECISION_MS) / 1000);",
        "      return {",
        "        allowed: false,",
        "        remainingTokens: Math.floor(available),",
        "        retryAfterSeconds: retrySec,",
        "        bucketKey: key,",
        "        headers: formatRateLimitHeaders(capacity, available, resetEpoch, retrySec),",
        "      };",
        "    }",
        "",
        "    const remaining = available - cost;",
        "    state.tokens = remaining;",
        "    state.consecutiveRejects = 0;",
        "    this.buckets.set(key, state);",
        "    this.allowedCount += 1;",
        "    const secondsToFull = Math.ceil((capacity - remaining) / refillPerSecond);",
        "    const resetEpoch = Math.ceil((nowMs + secondsToFull * REFILL_PRECISION_MS) / 1000);",
        "    return {",
        "      allowed: true,",
        "      remainingTokens: Math.floor(remaining),",
        "      retryAfterSeconds: 0,",
        "      bucketKey: key,",
        "      headers: formatRateLimitHeaders(capacity, remaining, resetEpoch),",
        "    };",
        "  }",
        "",
        "  purgeIdle(cutoffMs: number): number {",
        "    let removed = 0;",
        "    for (const [key, state] of this.buckets.entries()) {",
        "      if (state.lastRefillMs < cutoffMs && state.blockedUntilMs <= cutoffMs) {",
        "        this.buckets.delete(key);",
        "        removed += 1;",
        "      }",
        "    }",
        "    return removed;",
        "  }",
        "",
        "  telemetry(): LimiterTelemetry {",
        "    return {",
        "      allowedCount: this.allowedCount,",
        "      rejectedCount: this.rejectedCount,",
        "      bypassCount: 0,",
        "      penaltyActivations: this.penaltyActivations,",
        "      activeKeys: this.buckets.size,",
        "    };",
        "  }",
        "}",
        "",
        "export class SlidingWindowLimiter {",
        "  private readonly windows = new Map<string, SlidingWindowEntry>();",
        "  private readonly keys: RedisKeyBuilder;",
        "",
        "  constructor(keys = new RedisKeyBuilder()) {",
        "    this.keys = keys;",
        "  }",
        "",
        "  checkWebhookDelivery(tenantId: string, plan: PlanName, nowMs: number): ConsumeResult {",
        "    const quota = resolvePlanQuota(plan);",
        '    const key = this.keys.slidingKey(tenantId, "webhooks");',
        "    const windowMs = quota.windowSeconds * REFILL_PRECISION_MS;",
        "    const cutoff = nowMs - windowMs;",
        "    const entry = this.windows.get(key) ?? { timestampsMs: [], totalRejected: 0 };",
        "    entry.timestampsMs = entry.timestampsMs.filter((ts) => ts > cutoff);",
        "",
        "    if (entry.timestampsMs.length >= quota.requestsPerWindow) {",
        "      entry.totalRejected += 1;",
        "      this.windows.set(key, entry);",
        "      const oldest = entry.timestampsMs[0] ?? nowMs;",
        "      const retrySec = Math.max(1, Math.ceil((oldest + windowMs - nowMs) / REFILL_PRECISION_MS));",
        "      return {",
        "        allowed: false,",
        "        remainingTokens: 0,",
        "        retryAfterSeconds: retrySec,",
        "        bucketKey: key,",
        "        headers: formatRateLimitHeaders(quota.requestsPerWindow, 0, Math.ceil((nowMs + retrySec * 1000) / 1000), retrySec),",
        "      };",
        "    }",
        "",
        "    entry.timestampsMs.push(nowMs);",
        "    this.windows.set(key, entry);",
        "    const remaining = quota.requestsPerWindow - entry.timestampsMs.length;",
        "    return {",
        "      allowed: true,",
        "      remainingTokens: remaining,",
        "      retryAfterSeconds: 0,",
        "      bucketKey: key,",
        "      headers: formatRateLimitHeaders(quota.requestsPerWindow, remaining, Math.ceil((nowMs + windowMs) / 1000)),",
        "    };",
        "  }",
        "}",
        "",
        "export class GatewayRateLimitService {",
        "  private readonly tokenBucket: TokenBucketLimiter;",
        "  private readonly slidingWindow: SlidingWindowLimiter;",
        "  private readonly auditTrail: AuditRecord[] = [];",
        "  private readonly maxAuditEntries: number;",
        "  private readonly region: string;",
        "  private bypassCount = 0;",
        "",
        '  constructor(region = "us-east-1", maxAuditEntries = 2000) {',
        "    this.region = region;",
        "    this.maxAuditEntries = maxAuditEntries;",
        "    this.tokenBucket = new TokenBucketLimiter(region);",
        "    this.slidingWindow = new SlidingWindowLimiter();",
        "  }",
        "",
        "  evaluateRequest(",
        "    tenantId: string,",
        "    plan: PlanName,",
        "    method: string,",
        "    path: string,",
        "    nowMs: number,",
        "  ): ConsumeResult {",
        "    if (isBypassPath(path)) {",
        "      this.bypassCount += 1;",
        "      return {",
        "        allowed: true,",
        "        remainingTokens: 999999,",
        "        retryAfterSeconds: 0,",
        '        bucketKey: "bypass",',
        "        headers: {},",
        "      };",
        "    }",
        "",
        '    if (path.startsWith("/v2/webhooks/")) {',
        "      return this.slidingWindow.checkWebhookDelivery(tenantId, plan, nowMs);",
        "    }",
        "",
        "    const cost = resolveEndpointCost(method, path);",
        "    const decision = this.tokenBucket.consume(tenantId, plan, nowMs, cost);",
        "    this.recordAudit({",
        "      timestampMs: nowMs,",
        "      tenantId,",
        "      plan,",
        "      path,",
        "      cost,",
        "      allowed: decision.allowed,",
        "      remaining: decision.remainingTokens,",
        "    });",
        "    return decision;",
        "  }",
        "",
        "  private recordAudit(record: AuditRecord): void {",
        "    this.auditTrail.push(record);",
        "    if (this.auditTrail.length > this.maxAuditEntries) {",
        "      this.auditTrail.shift();",
        "    }",
        "  }",
        "",
        "  shouldFailOpen(): boolean {",
        "    return resolveRegionPolicy(this.region).failOpenOnRedisError;",
        "  }",
        "",
        "  snapshotMetrics(): LimiterTelemetry {",
        "    const base = this.tokenBucket.telemetry();",
        "    return { ...base, bypassCount: this.bypassCount };",
        "  }",
        "",
        "  recentRejections(limit = 20): AuditRecord[] {",
        "    return this.auditTrail.filter((r) => !r.allowed).slice(-limit);",
        "  }",
        "}",
        "",
    ]
    token_bucket_ts = "\n".join(tb_lines)

    # Ground truth for growth tenant with no override (capacity=150, requestsPerWindow=120, windowSeconds=60 -> 2/s):
    # start tokens=10, elapsedMs=500, cost=1
    # buggy: refilled = 500 * 2 = 1000 -> min(150, 10 + 1000) - 1 = 149
    # fixed: refilled = (500 / 1000) * 2 = 1 -> min(150, 10 + 1) - 1 = 10
    expect: dict[str, str | int] = {
        "bug_file": "token_bucket.ts",
        "bug_class": "TokenBucketLimiter",
        "bug_method": "consume",
        "buggy_remaining": 149,
        "expected_remaining": 10,
    }
    prompt_body = (
        "API clients on the `growth` plan are exceeding their sustained rate limits on standard "
        "endpoints because their token counts jump back to burst capacity within milliseconds, "
        "even though webhook endpoints behave properly. Review `files/tier_limits.ts` and "
        "`files/token_bucket.ts` to pinpoint the defect. Assume a `growth` tenant with no custom "
        "override currently has `tokens = 10` at `lastRefillMs = 1700000000000` (not penalty-blocked), "
        "and a request arrives 500 ms later (`nowMs = 1700000000500`) with `cost = 1`. Return:\n"
        "- `bug_file`: basename of the file with the unit-conversion defect\n"
        "- `bug_class`: exact TypeScript class name containing the buggy method\n"
        "- `bug_method`: exact method name containing the buggy refill computation\n"
        "- `buggy_remaining`: integer `remainingTokens` returned by the current implementation\n"
        "- `expected_remaining`: integer `remainingTokens` once elapsed time is converted to seconds"
    )
    write_task(
        out_dir,
        "02_ts_rate_limiter",
        {"tier_limits.ts": tier_limits_ts, "token_bucket.ts": token_bucket_ts},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 03: Go source code (cross-file wrong queue lookup in RescheduleFailed)
# ---------------------------------------------------------------------------

def build_task_03(out_dir: Path) -> None:
    policies = [
        ("default", 3, 5, 30, 10, 5, "platform-core"),
        ("webhooks", 6, 15, 240, 15, 2, "integrations"),
        ("emails", 5, 20, 300, 10, 3, "messaging"),
        ("exports", 4, 30, 600, 20, 4, "reporting"),
        ("invoices", 7, 10, 320, 5, 1, "billing"),
        ("thumbnails", 3, 8, 64, 15, 6, "media"),
        ("search-index", 5, 12, 180, 10, 3, "search"),
        ("audit-sync", 8, 15, 480, 5, 2, "security"),
        ("sms-alerts", 4, 5, 40, 5, 1, "messaging"),
        ("billing-sync", 6, 20, 400, 10, 1, "billing"),
        ("pdf-render", 3, 15, 120, 20, 5, "documents"),
        ("crm-mirror", 5, 25, 450, 15, 4, "integrations"),
        ("warehouse-etl", 4, 60, 900, 10, 6, "data-eng"),
        ("usage-rollup", 6, 10, 200, 10, 2, "metering"),
        ("cleanup", 2, 45, 90, 25, 8, "platform-core"),
    ]
    err_classes = [
        ("ERR_TIMEOUT", True, "network"),
        ("ERR_CONN_RESET", True, "network"),
        ("ERR_DNS_TEMP", True, "network"),
        ("ERR_UPSTREAM_502", True, "upstream"),
        ("ERR_UPSTREAM_503", True, "upstream"),
        ("ERR_UPSTREAM_504", True, "upstream"),
        ("ERR_RATE_LIMITED", True, "throttle"),
        ("ERR_DEADLOCK", True, "database"),
        ("ERR_SERIALIZATION", True, "database"),
        ("ERR_POOL_EXHAUSTED", True, "database"),
        ("ERR_BAD_PAYLOAD", False, "client"),
        ("ERR_AUTH_REVOKED", False, "auth"),
        ("ERR_SCHEMA_MISMATCH", False, "client"),
        ("ERR_FORBIDDEN_TARGET", False, "security"),
        ("ERR_QUOTA_EXCEEDED", False, "billing"),
    ]

    bf_lines = [
        "package scheduler",
        "",
        "import (",
        '\t"fmt"',
        '\t"math"',
        '\t"sort"',
        '\t"strings"',
        ")",
        "",
        "// RetryPolicy defines retry limits and exponential backoff parameters for a queue.",
        "type RetryPolicy struct {",
        "\tQueue        string",
        "\tMaxAttempts  int",
        "\tBaseDelaySec int",
        "\tMaxDelaySec  int",
        "\tJitterPct    int",
        "\tPriority     int",
        "\tOwnerTeam    string",
        "}",
        "",
        "// ErrorClassification describes whether an error class should trigger retries.",
        "type ErrorClassification struct {",
        "\tCode      string",
        "\tRetryable bool",
        "\tCategory  string",
        "}",
        "",
        "var queuePolicies = map[string]RetryPolicy{",
    ]
    for q, ma, bd, md, jp, pr, team in policies:
        bf_lines.append(
            f'\t"{q}": {{Queue: "{q}", MaxAttempts: {ma}, BaseDelaySec: {bd}, '
            f'MaxDelaySec: {md}, JitterPct: {jp}, Priority: {pr}, OwnerTeam: "{team}"}},'
        )
    bf_lines.extend([
        "}",
        "",
        "// legacyQueuePolicies holds retired v1 queue limits kept for audit comparisons.",
        "var legacyQueuePolicies = map[string]RetryPolicy{",
        '\t"webhooks": {Queue: "webhooks", MaxAttempts: 4, BaseDelaySec: 10, MaxDelaySec: 120, JitterPct: 10, Priority: 2, OwnerTeam: "integrations"},',
        '\t"emails":   {Queue: "emails", MaxAttempts: 3, BaseDelaySec: 15, MaxDelaySec: 90, JitterPct: 10, Priority: 3, OwnerTeam: "messaging"},',
        '\t"exports":  {Queue: "exports", MaxAttempts: 2, BaseDelaySec: 30, MaxDelaySec: 180, JitterPct: 15, Priority: 4, OwnerTeam: "reporting"},',
        "}",
        "",
        "var errorClassifications = map[string]ErrorClassification{",
    ])
    for code, ret, cat in err_classes:
        r_str = "true" if ret else "false"
        bf_lines.append(
            f'\t"{code}": {{Code: "{code}", Retryable: {r_str}, Category: "{cat}"}},'
        )
    bf_lines.extend([
        "}",
        "",
        "// PolicyForQueue returns the configured RetryPolicy or falls back to default.",
        "func PolicyForQueue(queue string) RetryPolicy {",
        "\tkey := strings.TrimSpace(strings.ToLower(queue))",
        "\tif policy, ok := queuePolicies[key]; ok {",
        "\t\treturn policy",
        "\t}",
        '\treturn queuePolicies["default"]',
        "}",
        "",
        "// ComputeDelaySec returns deterministic exponential backoff in seconds for a 1-based attempt.",
        "func ComputeDelaySec(policy RetryPolicy, attempt int) int {",
        "\tif attempt <= 1 {",
        "\t\treturn minInt(policy.BaseDelaySec, policy.MaxDelaySec)",
        "\t}",
        "\tshift := attempt - 1",
        "\tif shift > 12 {",
        "\t\treturn policy.MaxDelaySec",
        "\t}",
        "\tdelay := policy.BaseDelaySec * (1 << shift)",
        "\tif delay > policy.MaxDelaySec {",
        "\t\treturn policy.MaxDelaySec",
        "\t}",
        "\treturn delay",
        "}",
        "",
        "// ComputeJitteredDelay applies deterministic spread in [-JitterPct, +JitterPct] based on seed.",
        "func ComputeJitteredDelay(policy RetryPolicy, attempt int, seed int64) int {",
        "\tbase := ComputeDelaySec(policy, attempt)",
        "\tif policy.JitterPct <= 0 || base <= 0 {",
        "\t\treturn base",
        "\t}",
        "\tspan := int(math.Round(float64(base) * float64(policy.JitterPct) / 100.0))",
        "\tif span == 0 {",
        "\t\treturn base",
        "\t}",
        "\toffset := int(seed%int64(2*span+1)) - span",
        "\tif base+offset < 1 {",
        "\t\treturn 1",
        "\t}",
        "\treturn base + offset",
        "}",
        "",
        "// IsRetryableError reports whether an error code should be rescheduled.",
        "func IsRetryableError(code string) bool {",
        "\tif cls, ok := errorClassifications[strings.ToUpper(code)]; ok {",
        "\t\treturn cls.Retryable",
        "\t}",
        "\treturn false",
        "}",
        "",
        "// PreviewBackoffSeries returns the full sequence of delays for attempts 1..MaxAttempts.",
        "func PreviewBackoffSeries(queue string) []int {",
        "\tpolicy := PolicyForQueue(queue)",
        "\tout := make([]int, 0, policy.MaxAttempts)",
        "\tfor attempt := 1; attempt <= policy.MaxAttempts; attempt++ {",
        "\t\tout = append(out, ComputeDelaySec(policy, attempt))",
        "\t}",
        "\treturn out",
        "}",
        "",
        "// ValidatePolicies verifies every configured policy has sensible positive bounds.",
        "func ValidatePolicies() error {",
        "\tnames := make([]string, 0, len(queuePolicies))",
        "\tfor name := range queuePolicies {",
        "\t\tnames = append(names, name)",
        "\t}",
        "\tsort.Strings(names)",
        "\tfor _, name := range names {",
        "\t\tp := queuePolicies[name]",
        "\t\tif p.MaxAttempts < 1 || p.BaseDelaySec < 1 || p.MaxDelaySec < p.BaseDelaySec {",
        '\t\t\treturn fmt.Errorf("invalid retry policy for queue %s", name)',
        "\t\t}",
        "\t}",
        "\treturn nil",
        "}",
        "",
        "func minInt(a, b int) int {",
        "\tif a < b {",
        "\t\treturn a",
        "\t}",
        "\treturn b",
        "}",
        "",
    ])
    backoff_go = "\n".join(bf_lines)

    disp_lines = [
        "package scheduler",
        "",
        "import (",
        '\t"errors"',
        '\t"fmt"',
        '\t"sort"',
        '\t"sync"',
        '\t"time"',
        ")",
        "",
        'var ErrQueuePaused = errors.New("queue is currently paused")',
        'var ErrJobNotFound = errors.New("job not found")',
        'var ErrLeaseMismatch = errors.New("worker does not own job lease")',
        "",
        "type JobStatus string",
        "",
        "const (",
        '\tStatusQueued     JobStatus = "queued"',
        '\tStatusRunning    JobStatus = "running"',
        '\tStatusRetryWait  JobStatus = "retry_wait"',
        '\tStatusSucceeded  JobStatus = "succeeded"',
        '\tStatusDeadLetter JobStatus = "dead_letter"',
        ")",
        "",
        "type Job struct {",
        "\tID           string",
        "\tQueue        string",
        "\tPayload      string",
        "\tStatus       JobStatus",
        "\tAttempts     int",
        "\tWorkerID     string",
        "\tLastError    string",
        "\tAvailableAt  time.Time",
        "\tLeaseExpires time.Time",
        "\tCreatedAt    time.Time",
        "\tUpdatedAt    time.Time",
        "}",
        "",
        "type DeadLetterRecord struct {",
        "\tJobID      string",
        "\tQueue      string",
        "\tAttempts   int",
        "\tErrorCode  string",
        "\tReason     string",
        "\tArchivedAt time.Time",
        "}",
        "",
        "type QueueCounters struct {",
        "\tQueue       string",
        "\tEnqueued    int",
        "\tCompleted   int",
        "\tRetried     int",
        "\tDeadLetters int",
        "\tStalled     int",
        "}",
        "",
        "type DispatcherConfig struct {",
        "\tDefaultQueue  string",
        "\tLeaseDuration time.Duration",
        "\tMaxInFlight   int",
        "\tEnableJitter  bool",
        "}",
        "",
        "type Dispatcher struct {",
        "\tmu           sync.Mutex",
        "\tdefaultQueue string",
        "\tleaseDur     time.Duration",
        "\tmaxInFlight  int",
        "\tenableJitter bool",
        "\tjobs         map[string]*Job",
        "\tdeadLetters  map[string]DeadLetterRecord",
        "\tpausedQueues map[string]bool",
        "\tcounters     map[string]*QueueCounters",
        "\tclock        func() time.Time",
        "}",
        "",
        "func NewDispatcher(cfg DispatcherConfig) *Dispatcher {",
        "\tdefQueue := cfg.DefaultQueue",
        '\tif defQueue == "" {',
        '\t\tdefQueue = "default"',
        "\t}",
        "\tlease := cfg.LeaseDuration",
        "\tif lease <= 0 {",
        "\t\tlease = 45 * time.Second",
        "\t}",
        "\tmaxFlight := cfg.MaxInFlight",
        "\tif maxFlight <= 0 {",
        "\t\tmaxFlight = 200",
        "\t}",
        "\treturn &Dispatcher{",
        "\t\tdefaultQueue: defQueue,",
        "\t\tleaseDur:     lease,",
        "\t\tmaxInFlight:  maxFlight,",
        "\t\tenableJitter: cfg.EnableJitter,",
        "\t\tjobs:         make(map[string]*Job),",
        "\t\tdeadLetters:  make(map[string]DeadLetterRecord),",
        "\t\tpausedQueues: make(map[string]bool),",
        "\t\tcounters:     make(map[string]*QueueCounters),",
        "\t\tclock:        time.Now,",
        "\t}",
        "}",
        "",
        "func (d *Dispatcher) counterFor(queue string) *QueueCounters {",
        "\tc, ok := d.counters[queue]",
        "\tif !ok {",
        "\t\tc = &QueueCounters{Queue: queue}",
        "\t\td.counters[queue] = c",
        "\t}",
        "\treturn c",
        "}",
        "",
        "func (d *Dispatcher) Enqueue(id, queue, payload string) (*Job, error) {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\tif d.pausedQueues[queue] {",
        "\t\treturn nil, ErrQueuePaused",
        "\t}",
        "\tnow := d.clock()",
        "\tjob := &Job{",
        "\t\tID:          id,",
        "\t\tQueue:       queue,",
        "\t\tPayload:     payload,",
        "\t\tStatus:      StatusQueued,",
        "\t\tAttempts:    0,",
        "\t\tAvailableAt: now,",
        "\t\tCreatedAt:   now,",
        "\t\tUpdatedAt:   now,",
        "\t}",
        "\td.jobs[id] = job",
        "\td.counterFor(queue).Enqueued++",
        "\treturn job, nil",
        "}",
        "",
        "func (d *Dispatcher) ClaimNext(queue, workerID string) (*Job, error) {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\tif d.pausedQueues[queue] {",
        "\t\treturn nil, ErrQueuePaused",
        "\t}",
        "\tnow := d.clock()",
        "\tvar chosen *Job",
        "\tfor _, job := range d.jobs {",
        "\t\tif job.Queue != queue {",
        "\t\t\tcontinue",
        "\t\t}",
        "\t\tif job.Status != StatusQueued && job.Status != StatusRetryWait {",
        "\t\t\tcontinue",
        "\t\t}",
        "\t\tif job.AvailableAt.After(now) {",
        "\t\t\tcontinue",
        "\t\t}",
        "\t\tif chosen == nil || job.AvailableAt.Before(chosen.AvailableAt) {",
        "\t\t\tchosen = job",
        "\t\t}",
        "\t}",
        "\tif chosen == nil {",
        "\t\treturn nil, nil",
        "\t}",
        "\tchosen.Status = StatusRunning",
        "\tchosen.WorkerID = workerID",
        "\tchosen.Attempts++",
        "\tchosen.LeaseExpires = now.Add(d.leaseDur)",
        "\tchosen.UpdatedAt = now",
        "\treturn chosen, nil",
        "}",
        "",
        "func (d *Dispatcher) CompleteJob(jobID, workerID string) error {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\tjob, ok := d.jobs[jobID]",
        "\tif !ok {",
        "\t\treturn ErrJobNotFound",
        "\t}",
        "\tif job.WorkerID != workerID {",
        "\t\treturn ErrLeaseMismatch",
        "\t}",
        "\tjob.Status = StatusSucceeded",
        '\tjob.WorkerID = ""',
        "\tjob.UpdatedAt = d.clock()",
        "\td.counterFor(job.Queue).Completed++",
        "\treturn nil",
        "}",
        "",
        "func (d *Dispatcher) RescheduleFailed(jobID, workerID, errCode, reason string) (JobStatus, error) {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\tjob, ok := d.jobs[jobID]",
        "\tif !ok {",
        '\t\treturn "", ErrJobNotFound',
        "\t}",
        "\tif job.WorkerID != workerID {",
        '\t\treturn "", ErrLeaseMismatch',
        "\t}",
        "\tnow := d.clock()",
        "\tjob.LastError = errCode",
        '\tjob.WorkerID = ""',
        "\tjob.UpdatedAt = now",
        "\tpolicy := PolicyForQueue(d.defaultQueue)",
        "\tif !IsRetryableError(errCode) || job.Attempts >= policy.MaxAttempts {",
        "\t\td.archiveDeadLetterLocked(job, errCode, reason, now)",
        "\t\treturn StatusDeadLetter, nil",
        "\t}",
        "\tdelaySec := ComputeDelaySec(policy, job.Attempts)",
        "\tif d.enableJitter {",
        "\t\tdelaySec = ComputeJitteredDelay(policy, job.Attempts, now.UnixNano())",
        "\t}",
        "\tjob.Status = StatusRetryWait",
        "\tjob.AvailableAt = now.Add(time.Duration(delaySec) * time.Second)",
        "\td.counterFor(job.Queue).Retried++",
        "\treturn StatusRetryWait, nil",
        "}",
        "",
        "func (d *Dispatcher) RetryStalled(jobID string) (JobStatus, error) {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\tjob, ok := d.jobs[jobID]",
        "\tif !ok {",
        '\t\treturn "", ErrJobNotFound',
        "\t}",
        "\tnow := d.clock()",
        "\tpolicy := PolicyForQueue(job.Queue)",
        '\tjob.WorkerID = ""',
        '\tjob.LastError = "ERR_LEASE_EXPIRED"',
        "\tjob.UpdatedAt = now",
        "\td.counterFor(job.Queue).Stalled++",
        "\tif job.Attempts >= policy.MaxAttempts {",
        '\t\td.archiveDeadLetterLocked(job, "ERR_LEASE_EXPIRED", "worker lease timed out", now)',
        "\t\treturn StatusDeadLetter, nil",
        "\t}",
        "\tdelaySec := ComputeDelaySec(policy, job.Attempts)",
        "\tjob.Status = StatusRetryWait",
        "\tjob.AvailableAt = now.Add(time.Duration(delaySec) * time.Second)",
        "\td.counterFor(job.Queue).Retried++",
        "\treturn StatusRetryWait, nil",
        "}",
        "",
        "func (d *Dispatcher) archiveDeadLetterLocked(job *Job, errCode, reason string, now time.Time) {",
        "\tjob.Status = StatusDeadLetter",
        "\td.deadLetters[job.ID] = DeadLetterRecord{",
        "\t\tJobID:      job.ID,",
        "\t\tQueue:      job.Queue,",
        "\t\tAttempts:   job.Attempts,",
        "\t\tErrorCode:  errCode,",
        "\t\tReason:     reason,",
        "\t\tArchivedAt: now,",
        "\t}",
        "\td.counterFor(job.Queue).DeadLetters++",
        "}",
        "",
        "func (d *Dispatcher) RenewLease(jobID, workerID string) error {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\tjob, ok := d.jobs[jobID]",
        "\tif !ok {",
        "\t\treturn ErrJobNotFound",
        "\t}",
        "\tif job.WorkerID != workerID || job.Status != StatusRunning {",
        "\t\treturn ErrLeaseMismatch",
        "\t}",
        "\tnow := d.clock()",
        "\tjob.LeaseExpires = now.Add(d.leaseDur)",
        "\tjob.UpdatedAt = now",
        "\treturn nil",
        "}",
        "",
        "func (d *Dispatcher) ReapExpiredLeases() int {",
        "\td.mu.Lock()",
        "\tnow := d.clock()",
        "\tvar expired []string",
        "\tfor id, job := range d.jobs {",
        "\t\tif job.Status == StatusRunning && job.LeaseExpires.Before(now) {",
        "\t\t\texpired = append(expired, id)",
        "\t\t}",
        "\t}",
        "\td.mu.Unlock()",
        "\tfor _, id := range expired {",
        "\t\t_, _ = d.RetryStalled(id)",
        "\t}",
        "\treturn len(expired)",
        "}",
        "",
        "func (d *Dispatcher) ReplayDeadLetter(jobID string) error {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\trec, ok := d.deadLetters[jobID]",
        "\tif !ok {",
        "\t\treturn ErrJobNotFound",
        "\t}",
        "\tjob := d.jobs[rec.JobID]",
        "\tjob.Status = StatusQueued",
        "\tjob.Attempts = 0",
        '\tjob.LastError = ""',
        "\tjob.AvailableAt = d.clock()",
        "\tjob.UpdatedAt = d.clock()",
        "\tdelete(d.deadLetters, jobID)",
        "\treturn nil",
        "}",
        "",
        "func (d *Dispatcher) PauseQueue(queue string) {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\td.pausedQueues[queue] = true",
        "}",
        "",
        "func (d *Dispatcher) ResumeQueue(queue string) {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\tdelete(d.pausedQueues, queue)",
        "}",
        "",
        "func (d *Dispatcher) SnapshotCounters() []QueueCounters {",
        "\td.mu.Lock()",
        "\tdefer d.mu.Unlock()",
        "\tout := make([]QueueCounters, 0, len(d.counters))",
        "\tfor _, c := range d.counters {",
        "\t\tout = append(out, *c)",
        "\t}",
        "\tsort.Slice(out, func(i, j int) bool { return out[i].Queue < out[j].Queue })",
        "\treturn out",
        "}",
        "",
        "func (d *Dispatcher) FormatHealthReport() string {",
        "\tsnapshot := d.SnapshotCounters()",
        '\tvar lines []string',
        "\tfor _, c := range snapshot {",
        '\t\tlines = append(lines, fmt.Sprintf("%s: enq=%d ok=%d retry=%d dlq=%d stalled=%d",',
        "\t\t\tc.Queue, c.Enqueued, c.Completed, c.Retried, c.DeadLetters, c.Stalled))",
        "\t}",
        '\treturn fmt.Sprintf("dispatcher queues=%d\\n%v", len(snapshot), lines)',
        "}",
        "",
    ]
    dispatcher_go = "\n".join(disp_lines)

    # webhooks: MaxAttempts=6, BaseDelaySec=15, MaxDelaySec=240
    # attempt=3 -> 15 * (1 << 2) = 60
    # default: MaxAttempts=3
    expect: dict[str, str | int] = {
        "bug_file": "dispatcher.go",
        "bug_function": "RescheduleFailed",
        "actual_max_attempts": 3,
        "intended_max_attempts": 6,
        "intended_attempt3_delay_sec": 60,
    }
    prompt_body = (
        "Operators observed that retryable failures on the `webhooks` queue are being moved to "
        "the dead-letter queue much earlier than configured, whereas jobs recovered after a "
        "worker lease timeout follow the configured `webhooks` limit properly. Inspect "
        "`files/backoff.go` and `files/dispatcher.go` (assuming standard default `DispatcherConfig` "
        "where `DefaultQueue` is empty or `\"default\"`). Return:\n"
        "- `bug_file`: basename of the file with the defect\n"
        "- `bug_function`: exact Go method name containing the wrong policy lookup\n"
        "- `actual_max_attempts`: integer attempt limit currently applied to failing `webhooks` jobs\n"
        "- `intended_max_attempts`: integer attempt limit configured for `webhooks` in `queuePolicies`\n"
        "- `intended_attempt3_delay_sec`: integer backoff delay in seconds returned by `ComputeDelaySec` "
        "for `webhooks` when `attempt` is 3"
    )
    write_task(
        out_dir,
        "03_go_job_scheduler",
        {"backoff.go": backoff_go, "dispatcher.go": dispatcher_go},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 04: Rust source code (single large file, distant sign inversion bug)
# ---------------------------------------------------------------------------

def build_task_04(out_dir: Path) -> None:
    fee_rows = [
        ("WIRE_DOMESTIC", 1500, 0, "Domestic wire transfer"),
        ("WIRE_INTL", 3500, 15, "International SWIFT wire"),
        ("ACH_STANDARD", 25, 0, "Standard ACH clearing"),
        ("ACH_SAME_DAY", 150, 0, "Same-day ACH settlement"),
        ("CARD_PRESENT", 10, 185, "EMV chip card capture"),
        ("CARD_CNP", 30, 290, "Card-not-present capture"),
        ("SEPA_CREDIT", 50, 0, "SEPA credit transfer"),
        ("SEPA_INSTANT", 95, 0, "SEPA instant payout"),
        ("FX_SPOT", 0, 45, "Spot currency conversion"),
        ("CHARGEBACK", 2500, 0, "Dispute representation fee"),
        ("BOOK_TRANSFER", 0, 0, "Internal ledger movement"),
        ("CHECK_CLEARING", 100, 0, "Paper check deposit"),
    ]
    currencies = [
        ("USD", 2, 100_000_000),
        ("EUR", 2, 100_000_000),
        ("GBP", 2, 80_000_000),
        ("CAD", 2, 120_000_000),
        ("AUD", 2, 120_000_000),
        ("CHF", 2, 90_000_000),
        ("SGD", 2, 110_000_000),
        ("SEK", 2, 900_000_000),
        ("NOK", 2, 900_000_000),
        ("DKK", 2, 600_000_000),
        ("JPY", 0, 10_000_000),
        ("NZD", 2, 120_000_000),
        ("PLN", 2, 400_000_000),
        ("MXN", 2, 1_500_000_000),
    ]
    risk_tiers = [
        ("TIER_LOW", 50_000_000, 50, 86_400),
        ("TIER_STANDARD", 15_000_000, 25, 43_200),
        ("TIER_ELEVATED", 5_000_000, 12, 21_600),
        ("TIER_RESTRICTED", 1_000_000, 5, 7_200),
        ("TIER_TREASURY", 250_000_000, 200, 172_800),
        ("TIER_ESCROW", 100_000_000, 40, 259_200),
    ]

    rs_lines = [
        "//! In-memory financial ledger cache supporting authorization holds, captures, and reconciliation.",
        "",
        "use std::collections::{BTreeMap, HashMap, VecDeque};",
        "use std::fmt;",
        "",
        "pub const DEFAULT_TTL_SECS: u64 = 300;",
        "pub const HOLD_EXPIRY_GRACE_SECS: u64 = 45;",
        "pub const MIN_RESERVE_CENTS: i64 = 0;",
        "pub const MAX_CACHE_ENTRIES: usize = 4096;",
        "pub const MAX_HOLDS_PER_ACCOUNT: usize = 64;",
        "pub const FEE_BASIS_DENOMINATOR: i64 = 10_000;",
        "",
        "#[derive(Debug, Clone, Copy, PartialEq, Eq)]",
        "pub struct FeeRule {",
        "    pub rail: &'static str,",
        "    pub fixed_cents: i64,",
        "    pub variable_bps: i64,",
        "    pub label: &'static str,",
        "}",
        "",
        "#[derive(Debug, Clone, Copy, PartialEq, Eq)]",
        "pub struct CurrencySpec {",
        "    pub code: &'static str,",
        "    pub minor_digits: u8,",
        "    pub max_single_tx_minor: i64,",
        "}",
        "",
        "#[derive(Debug, Clone, Copy, PartialEq, Eq)]",
        "pub struct RiskTierPolicy {",
        "    pub tier: &'static str,",
        "    pub max_daily_outflow_cents: i64,",
        "    pub max_open_holds: usize,",
        "    pub default_hold_ttl_secs: u64,",
        "}",
        "",
        "pub const FEE_SCHEDULE: &[FeeRule] = &[",
    ]
    for rail, fixed, bps, label in fee_rows:
        rs_lines.append(
            f'    FeeRule {{ rail: "{rail}", fixed_cents: {fixed}, variable_bps: {bps}, label: "{label}" }},'
        )
    rs_lines.extend([
        "];",
        "",
        "pub const SUPPORTED_CURRENCIES: &[CurrencySpec] = &[",
    ])
    for code, digits, cap in currencies:
        rs_lines.append(
            f'    CurrencySpec {{ code: "{code}", minor_digits: {digits}, max_single_tx_minor: {cap} }},'
        )
    rs_lines.extend([
        "];",
        "",
        "pub const RISK_TIERS: &[RiskTierPolicy] = &[",
    ])
    for tier, outflow, holds, ttl in risk_tiers:
        rs_lines.append(
            f'    RiskTierPolicy {{ tier: "{tier}", max_daily_outflow_cents: {outflow}, max_open_holds: {holds}, default_hold_ttl_secs: {ttl} }},'
        )
    rs_lines.extend([
        "];",
        "",
        "#[derive(Debug, Clone, PartialEq, Eq)]",
        "pub enum LedgerError {",
        "    AccountNotFound(String),",
        "    AccountAlreadyExists(String),",
        "    AccountFrozen(String),",
        "    InsufficientFunds { available: i64, requested: i64 },",
        "    InvalidAmount(i64),",
        "    HoldNotFound(u64),",
        "    HoldAlreadyFinalized(u64),",
        "    TooManyOpenHolds(String),",
        "    UnsupportedCurrency(String),",
        "    UnknownFeeRail(String),",
        "    DailyOutflowExceeded { limit: i64, attempted: i64 },",
        "}",
        "",
        "impl fmt::Display for LedgerError {",
        "    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {",
        "        match self {",
        '            Self::AccountNotFound(id) => write!(f, "account not found: {}", id),',
        '            Self::AccountAlreadyExists(id) => write!(f, "account already exists: {}", id),',
        '            Self::AccountFrozen(id) => write!(f, "account is frozen: {}", id),',
        "            Self::InsufficientFunds { available, requested } => {",
        '                write!(f, "insufficient funds: available={} requested={}", available, requested)',
        "            }",
        '            Self::InvalidAmount(amt) => write!(f, "invalid amount: {}", amt),',
        '            Self::HoldNotFound(id) => write!(f, "hold not found: {}", id),',
        '            Self::HoldAlreadyFinalized(id) => write!(f, "hold already finalized: {}", id),',
        '            Self::TooManyOpenHolds(id) => write!(f, "too many open holds on {}", id),',
        '            Self::UnsupportedCurrency(c) => write!(f, "unsupported currency: {}", c),',
        '            Self::UnknownFeeRail(r) => write!(f, "unknown fee rail: {}", r),',
        "            Self::DailyOutflowExceeded { limit, attempted } => {",
        '                write!(f, "daily outflow limit {} exceeded by {}", limit, attempted)',
        "            }",
        "        }",
        "    }",
        "}",
        "",
        "impl std::error::Error for LedgerError {}",
        "",
        "#[derive(Debug, Clone, Copy, PartialEq, Eq)]",
        "pub enum HoldState {",
        "    Active,",
        "    Captured,",
        "    Released,",
        "    Expired,",
        "}",
        "",
        "#[derive(Debug, Clone)]",
        "pub struct HoldRecord {",
        "    pub hold_id: u64,",
        "    pub account_id: String,",
        "    pub amount_cents: i64,",
        "    pub created_at_secs: u64,",
        "    pub expires_at_secs: u64,",
        "    pub state: HoldState,",
        "    pub reference: String,",
        "}",
        "",
        "#[derive(Debug, Clone)]",
        "pub struct AccountEntry {",
        "    pub account_id: String,",
        "    pub currency: String,",
        "    pub risk_tier: String,",
        "    pub available_cents: i64,",
        "    pub pending_hold_cents: i64,",
        "    pub daily_outflow_cents: i64,",
        "    pub frozen: bool,",
        "    pub cached_at_secs: u64,",
        "    pub version: u64,",
        "}",
        "",
        "#[derive(Debug, Clone)]",
        "pub struct JournalLine {",
        "    pub seq: u64,",
        "    pub timestamp_secs: u64,",
        "    pub account_id: String,",
        "    pub delta_available_cents: i64,",
        "    pub delta_pending_cents: i64,",
        "    pub kind: &'static str,",
        "    pub reference: String,",
        "}",
        "",
        "#[derive(Debug, Clone, Default)]",
        "pub struct CacheMetrics {",
        "    pub cache_hits: u64,",
        "    pub cache_misses: u64,",
        "    pub evictions: u64,",
        "    pub holds_placed: u64,",
        "    pub holds_captured: u64,",
        "    pub holds_released: u64,",
        "    pub holds_expired: u64,",
        "}",
        "",
        "#[derive(Debug, Clone, PartialEq, Eq)]",
        "pub struct ReconciliationDiff {",
        "    pub account_id: String,",
        "    pub cached_available: i64,",
        "    pub journal_available: i64,",
        "    pub cached_pending: i64,",
        "    pub journal_pending: i64,",
        "}",
        "",
        "pub fn lookup_fee_rule(rail: &str) -> Result<FeeRule, LedgerError> {",
        "    FEE_SCHEDULE",
        "        .iter()",
        "        .copied()",
        "        .find(|rule| rule.rail == rail)",
        "        .ok_or_else(|| LedgerError::UnknownFeeRail(rail.to_string()))",
        "}",
        "",
        "pub fn lookup_currency(code: &str) -> Result<CurrencySpec, LedgerError> {",
        "    SUPPORTED_CURRENCIES",
        "        .iter()",
        "        .copied()",
        "        .find(|c| c.code == code)",
        "        .ok_or_else(|| LedgerError::UnsupportedCurrency(code.to_string()))",
        "}",
        "",
        "pub fn lookup_risk_tier(tier: &str) -> RiskTierPolicy {",
        "    RISK_TIERS",
        "        .iter()",
        "        .copied()",
        "        .find(|t| t.tier == tier)",
        "        .unwrap_or(RISK_TIERS[1])",
        "}",
        "",
        "pub fn calculate_rail_fee_cents(rail: &str, principal_cents: i64) -> Result<i64, LedgerError> {",
        "    if principal_cents < 0 {",
        "        return Err(LedgerError::InvalidAmount(principal_cents));",
        "    }",
        "    let rule = lookup_fee_rule(rail)?;",
        "    let variable = (principal_cents * rule.variable_bps + (FEE_BASIS_DENOMINATOR / 2)) / FEE_BASIS_DENOMINATOR;",
        "    Ok(rule.fixed_cents + variable)",
        "}",
        "",
        "pub struct LedgerCache {",
        "    accounts: HashMap<String, AccountEntry>,",
        "    lru_order: VecDeque<String>,",
        "    holds: HashMap<u64, HoldRecord>,",
        "    journal: Vec<JournalLine>,",
        "    metrics: CacheMetrics,",
        "    next_hold_id: u64,",
        "    next_seq: u64,",
        "    max_entries: usize,",
        "    ttl_secs: u64,",
        "}",
        "",
        "impl LedgerCache {",
        "    pub fn new(max_entries: usize, ttl_secs: u64) -> Self {",
        "        Self {",
        "            accounts: HashMap::new(),",
        "            lru_order: VecDeque::new(),",
        "            holds: HashMap::new(),",
        "            journal: Vec::new(),",
        "            metrics: CacheMetrics::default(),",
        "            next_hold_id: 1,",
        "            next_seq: 1,",
        "            max_entries: max_entries.max(1),",
        "            ttl_secs: ttl_secs.max(1),",
        "        }",
        "    }",
        "",
        "    pub fn open_account(",
        "        &mut self,",
        "        account_id: &str,",
        "        currency: &str,",
        "        risk_tier: &str,",
        "        opening_available_cents: i64,",
        "        now_secs: u64,",
        "    ) -> Result<(), LedgerError> {",
        "        let _ = lookup_currency(currency)?;",
        "        if opening_available_cents < 0 {",
        "            return Err(LedgerError::InvalidAmount(opening_available_cents));",
        "        }",
        "        if self.accounts.contains_key(account_id) {",
        "            return Err(LedgerError::AccountAlreadyExists(account_id.to_string()));",
        "        }",
        "        self.evict_if_full();",
        "        let entry = AccountEntry {",
        "            account_id: account_id.to_string(),",
        "            currency: currency.to_string(),",
        "            risk_tier: risk_tier.to_string(),",
        "            available_cents: opening_available_cents,",
        "            pending_hold_cents: 0,",
        "            daily_outflow_cents: 0,",
        "            frozen: false,",
        "            cached_at_secs: now_secs,",
        "            version: 1,",
        "        };",
        "        self.accounts.insert(account_id.to_string(), entry);",
        "        self.touch_lru(account_id);",
        "        if opening_available_cents > 0 {",
        '            self.append_journal(now_secs, account_id, opening_available_cents, 0, "OPEN", "opening_balance");',
        "        }",
        "        Ok(())",
        "    }",
        "",
        "    pub fn get_account(&mut self, account_id: &str, now_secs: u64) -> Option<&AccountEntry> {",
        "        let expired = self",
        "            .accounts",
        "            .get(account_id)",
        "            .map(|e| now_secs.saturating_sub(e.cached_at_secs) > self.ttl_secs)",
        "            .unwrap_or(false);",
        "        if expired {",
        "            self.metrics.cache_misses += 1;",
        "            return None;",
        "        }",
        "        if self.accounts.contains_key(account_id) {",
        "            self.metrics.cache_hits += 1;",
        "            self.touch_lru(account_id);",
        "            return self.accounts.get(account_id);",
        "        }",
        "        self.metrics.cache_misses += 1;",
        "        None",
        "    }",
        "",
        "    pub fn freeze_account(&mut self, account_id: &str) -> Result<(), LedgerError> {",
        "        let entry = self",
        "            .accounts",
        "            .get_mut(account_id)",
        "            .ok_or_else(|| LedgerError::AccountNotFound(account_id.to_string()))?;",
        "        entry.frozen = true;",
        "        entry.version += 1;",
        "        Ok(())",
        "    }",
        "",
        "    pub fn unfreeze_account(&mut self, account_id: &str) -> Result<(), LedgerError> {",
        "        let entry = self",
        "            .accounts",
        "            .get_mut(account_id)",
        "            .ok_or_else(|| LedgerError::AccountNotFound(account_id.to_string()))?;",
        "        entry.frozen = false;",
        "        entry.version += 1;",
        "        Ok(())",
        "    }",
        "",
        "    pub fn place_hold(",
        "        &mut self,",
        "        account_id: &str,",
        "        amount_cents: i64,",
        "        reference: &str,",
        "        now_secs: u64,",
        "    ) -> Result<u64, LedgerError> {",
        "        if amount_cents <= 0 {",
        "            return Err(LedgerError::InvalidAmount(amount_cents));",
        "        }",
        "        let active_count = self.active_hold_count(account_id);",
        "        let entry = self",
        "            .accounts",
        "            .get_mut(account_id)",
        "            .ok_or_else(|| LedgerError::AccountNotFound(account_id.to_string()))?;",
        "        if entry.frozen {",
        "            return Err(LedgerError::AccountFrozen(account_id.to_string()));",
        "        }",
        "        let tier = lookup_risk_tier(&entry.risk_tier);",
        "        if active_count >= tier.max_open_holds.min(MAX_HOLDS_PER_ACCOUNT) {",
        "            return Err(LedgerError::TooManyOpenHolds(account_id.to_string()));",
        "        }",
        "        if entry.available_cents - amount_cents < MIN_RESERVE_CENTS {",
        "            return Err(LedgerError::InsufficientFunds {",
        "                available: entry.available_cents,",
        "                requested: amount_cents,",
        "            });",
        "        }",
        "        entry.available_cents -= amount_cents;",
        "        entry.pending_hold_cents += amount_cents;",
        "        entry.cached_at_secs = now_secs;",
        "        entry.version += 1;",
        "",
        "        let hold_id = self.next_hold_id;",
        "        self.next_hold_id += 1;",
        "        self.holds.insert(",
        "            hold_id,",
        "            HoldRecord {",
        "                hold_id,",
        "                account_id: account_id.to_string(),",
        "                amount_cents,",
        "                created_at_secs: now_secs,",
        "                expires_at_secs: now_secs + tier.default_hold_ttl_secs,",
        "                state: HoldState::Active,",
        "                reference: reference.to_string(),",
        "            },",
        "        );",
        "        self.metrics.holds_placed += 1;",
        '        self.append_journal(now_secs, account_id, -amount_cents, amount_cents, "HOLD_PLACE", reference);',
        "        Ok(hold_id)",
        "    }",
        "",
        "    pub fn capture_hold(&mut self, hold_id: u64, now_secs: u64) -> Result<(), LedgerError> {",
        "        let (account_id, amount_cents, reference) = {",
        "            let hold = self.holds.get_mut(&hold_id).ok_or(LedgerError::HoldNotFound(hold_id))?;",
        "            if hold.state != HoldState::Active {",
        "                return Err(LedgerError::HoldAlreadyFinalized(hold_id));",
        "            }",
        "            hold.state = HoldState::Captured;",
        "            (hold.account_id.clone(), hold.amount_cents, hold.reference.clone())",
        "        };",
        "        let entry = self",
        "            .accounts",
        "            .get_mut(&account_id)",
        "            .ok_or_else(|| LedgerError::AccountNotFound(account_id.clone()))?;",
        "        entry.pending_hold_cents -= amount_cents;",
        "        entry.daily_outflow_cents += amount_cents;",
        "        entry.cached_at_secs = now_secs;",
        "        entry.version += 1;",
        "        self.metrics.holds_captured += 1;",
        '        self.append_journal(now_secs, &account_id, 0, -amount_cents, "HOLD_CAPTURE", &reference);',
        "        Ok(())",
        "    }",
        "",
        "    pub fn post_credit(",
        "        &mut self,",
        "        account_id: &str,",
        "        amount_cents: i64,",
        "        reference: &str,",
        "        now_secs: u64,",
        "    ) -> Result<i64, LedgerError> {",
        "        if amount_cents <= 0 {",
        "            return Err(LedgerError::InvalidAmount(amount_cents));",
        "        }",
        "        let entry = self",
        "            .accounts",
        "            .get_mut(account_id)",
        "            .ok_or_else(|| LedgerError::AccountNotFound(account_id.to_string()))?;",
        "        entry.available_cents += amount_cents;",
        "        entry.cached_at_secs = now_secs;",
        "        entry.version += 1;",
        "        let new_balance = entry.available_cents;",
        '        self.append_journal(now_secs, account_id, amount_cents, 0, "CREDIT", reference);',
        "        Ok(new_balance)",
        "    }",
        "",
        "    pub fn post_debit(",
        "        &mut self,",
        "        account_id: &str,",
        "        amount_cents: i64,",
        "        reference: &str,",
        "        now_secs: u64,",
        "    ) -> Result<i64, LedgerError> {",
        "        if amount_cents <= 0 {",
        "            return Err(LedgerError::InvalidAmount(amount_cents));",
        "        }",
        "        let entry = self",
        "            .accounts",
        "            .get_mut(account_id)",
        "            .ok_or_else(|| LedgerError::AccountNotFound(account_id.to_string()))?;",
        "        if entry.frozen {",
        "            return Err(LedgerError::AccountFrozen(account_id.to_string()));",
        "        }",
        "        let tier = lookup_risk_tier(&entry.risk_tier);",
        "        if entry.daily_outflow_cents + amount_cents > tier.max_daily_outflow_cents {",
        "            return Err(LedgerError::DailyOutflowExceeded {",
        "                limit: tier.max_daily_outflow_cents,",
        "                attempted: entry.daily_outflow_cents + amount_cents,",
        "            });",
        "        }",
        "        if entry.available_cents < amount_cents {",
        "            return Err(LedgerError::InsufficientFunds {",
        "                available: entry.available_cents,",
        "                requested: amount_cents,",
        "            });",
        "        }",
        "        entry.available_cents -= amount_cents;",
        "        entry.daily_outflow_cents += amount_cents;",
        "        entry.cached_at_secs = now_secs;",
        "        entry.version += 1;",
        "        let new_balance = entry.available_cents;",
        '        self.append_journal(now_secs, account_id, -amount_cents, 0, "DEBIT", reference);',
        "        Ok(new_balance)",
        "    }",
        "",
        "    pub fn transfer(",
        "        &mut self,",
        "        from_account: &str,",
        "        to_account: &str,",
        "        amount_cents: i64,",
        "        reference: &str,",
        "        now_secs: u64,",
        "    ) -> Result<(), LedgerError> {",
        "        if !self.accounts.contains_key(to_account) {",
        "            return Err(LedgerError::AccountNotFound(to_account.to_string()));",
        "        }",
        "        let _ = self.post_debit(from_account, amount_cents, reference, now_secs)?;",
        "        let _ = self.post_credit(to_account, amount_cents, reference, now_secs)?;",
        "        Ok(())",
        "    }",
        "",
        "    pub fn assess_rail_fee(",
        "        &mut self,",
        "        account_id: &str,",
        "        rail: &str,",
        "        principal_cents: i64,",
        "        reference: &str,",
        "        now_secs: u64,",
        "    ) -> Result<i64, LedgerError> {",
        "        let fee = calculate_rail_fee_cents(rail, principal_cents)?;",
        "        if fee == 0 {",
        "            return Ok(0);",
        "        }",
        "        let _ = self.post_debit(account_id, fee, reference, now_secs)?;",
        "        Ok(fee)",
        "    }",
        "",
        "    pub fn reset_daily_outflows(&mut self) -> usize {",
        "        let mut updated = 0;",
        "        for entry in self.accounts.values_mut() {",
        "            if entry.daily_outflow_cents != 0 {",
        "                entry.daily_outflow_cents = 0;",
        "                updated += 1;",
        "            }",
        "        }",
        "        updated",
        "    }",
        "",
        "    pub fn active_hold_count(&self, account_id: &str) -> usize {",
        "        self.holds",
        "            .values()",
        "            .filter(|h| h.account_id == account_id && h.state == HoldState::Active)",
        "            .count()",
        "    }",
        "",
        "    pub fn active_hold_total(&self, account_id: &str) -> i64 {",
        "        self.holds",
        "            .values()",
        "            .filter(|h| h.account_id == account_id && h.state == HoldState::Active)",
        "            .map(|h| h.amount_cents)",
        "            .sum()",
        "    }",
        "",
        "    pub fn reconcile_all(&self) -> Vec<ReconciliationDiff> {",
        "        let mut by_acct: BTreeMap<&str, (i64, i64)> = BTreeMap::new();",
        "        for line in &self.journal {",
        "            let slot = by_acct.entry(line.account_id.as_str()).or_insert((0, 0));",
        "            slot.0 += line.delta_available_cents;",
        "            slot.1 += line.delta_pending_cents;",
        "        }",
        "        let mut diffs = Vec::new();",
        "        for (id, entry) in &self.accounts {",
        "            let (j_avail, j_pend) = by_acct.get(id.as_str()).copied().unwrap_or((0, 0));",
        "            if entry.available_cents != j_avail || entry.pending_hold_cents != j_pend {",
        "                diffs.push(ReconciliationDiff {",
        "                    account_id: id.clone(),",
        "                    cached_available: entry.available_cents,",
        "                    journal_available: j_avail,",
        "                    cached_pending: entry.pending_hold_cents,",
        "                    journal_pending: j_pend,",
        "                });",
        "            }",
        "        }",
        "        diffs",
        "    }",
        "",
        "    pub fn export_trial_balance(&self) -> BTreeMap<String, (i64, i64)> {",
        "        let mut out = BTreeMap::new();",
        "        for (id, entry) in &self.accounts {",
        "            out.insert(id.clone(), (entry.available_cents, entry.pending_hold_cents));",
        "        }",
        "        out",
        "    }",
        "",
        "    pub fn compute_state_fingerprint(&self) -> u64 {",
        "        let mut acc: u64 = 0xcbf2_9ce4_8422_2325;",
        "        for (id, (avail, pend)) in self.export_trial_balance() {",
        "            for b in id.as_bytes() {",
        "                acc ^= *b as u64;",
        "                acc = acc.wrapping_mul(0x0000_0100_0000_01b3);",
        "            }",
        "            acc ^= avail as u64;",
        "            acc = acc.wrapping_mul(0x0000_0100_0000_01b3);",
        "            acc ^= pend as u64;",
        "            acc = acc.wrapping_mul(0x0000_0100_0000_01b3);",
        "        }",
        "        acc",
        "    }",
        "",
        "    pub fn expire_stale_holds(&mut self, now_secs: u64) -> usize {",
        "        let stale_ids: Vec<u64> = self",
        "            .holds",
        "            .values()",
        "            .filter(|h| {",
        "                h.state == HoldState::Active",
        "                    && now_secs > h.expires_at_secs + HOLD_EXPIRY_GRACE_SECS",
        "            })",
        "            .map(|h| h.hold_id)",
        "            .collect();",
        "        let mut expired = 0;",
        "        for id in stale_ids {",
        "            if let Some(hold) = self.holds.get_mut(&id) {",
        "                hold.state = HoldState::Expired;",
        "                let acct_id = hold.account_id.clone();",
        "                let amt = hold.amount_cents;",
        "                let reference = hold.reference.clone();",
        "                if let Some(entry) = self.accounts.get_mut(&acct_id) {",
        "                    entry.available_cents += amt;",
        "                    entry.pending_hold_cents -= amt;",
        "                    entry.cached_at_secs = now_secs;",
        "                    entry.version += 1;",
        "                }",
        "                self.metrics.holds_expired += 1;",
        '                self.append_journal(now_secs, &acct_id, amt, -amt, "HOLD_EXPIRE", &reference);',
        "                expired += 1;",
        "            }",
        "        }",
        "        expired",
        "    }",
        "",
        "    pub fn release_hold(&mut self, hold_id: u64, now_secs: u64) -> Result<i64, LedgerError> {",
        "        let (account_id, amount_cents, reference) = {",
        "            let hold = self.holds.get_mut(&hold_id).ok_or(LedgerError::HoldNotFound(hold_id))?;",
        "            if hold.state != HoldState::Active {",
        "                return Err(LedgerError::HoldAlreadyFinalized(hold_id));",
        "            }",
        "            hold.state = HoldState::Released;",
        "            (hold.account_id.clone(), hold.amount_cents, hold.reference.clone())",
        "        };",
        "        let entry = self",
        "            .accounts",
        "            .get_mut(&account_id)",
        "            .ok_or_else(|| LedgerError::AccountNotFound(account_id.clone()))?;",
        "        entry.available_cents -= amount_cents;",
        "        entry.pending_hold_cents -= amount_cents;",
        "        entry.cached_at_secs = now_secs;",
        "        entry.version += 1;",
        "        let updated_available = entry.available_cents;",
        "        self.metrics.holds_released += 1;",
        '        self.append_journal(now_secs, &account_id, amount_cents, -amount_cents, "HOLD_RELEASE", &reference);',
        "        Ok(updated_available)",
        "    }",
        "",
        "    pub fn metrics(&self) -> &CacheMetrics {",
        "        &self.metrics",
        "    }",
        "",
        "    fn append_journal(",
        "        &mut self,",
        "        timestamp_secs: u64,",
        "        account_id: &str,",
        "        delta_available_cents: i64,",
        "        delta_pending_cents: i64,",
        "        kind: &'static str,",
        "        reference: &str,",
        "    ) {",
        "        let seq = self.next_seq;",
        "        self.next_seq += 1;",
        "        self.journal.push(JournalLine {",
        "            seq,",
        "            timestamp_secs,",
        "            account_id: account_id.to_string(),",
        "            delta_available_cents,",
        "            delta_pending_cents,",
        "            kind,",
        "            reference: reference.to_string(),",
        "        });",
        "    }",
        "",
        "    fn touch_lru(&mut self, account_id: &str) {",
        "        if let Some(pos) = self.lru_order.iter().position(|id| id == account_id) {",
        "            self.lru_order.remove(pos);",
        "        }",
        "        self.lru_order.push_back(account_id.to_string());",
        "    }",
        "",
        "    fn evict_if_full(&mut self) {",
        "        while self.accounts.len() >= self.max_entries {",
        "            if let Some(oldest) = self.lru_order.pop_front() {",
        "                if self.active_hold_count(&oldest) == 0 {",
        "                    self.accounts.remove(&oldest);",
        "                    self.metrics.evictions += 1;",
        "                }",
        "            } else {",
        "                break;",
        "            }",
        "        }",
        "    }",
        "}",
        "",
    ])
    ledger_cache_rs = "\n".join(rs_lines)

    # Opening: 50000 available, 0 pending. place_hold(12000) -> 38000 avail, 12000 pending.
    # release_hold -> buggy: 38000 - 12000 = 26000; expected: 38000 + 12000 = 50000.
    expect: dict[str, str | int] = {
        "bug_method": "release_hold",
        "wrong_operator": "-=",
        "buggy_available_cents": 26_000,
        "expected_available_cents": 50_000,
    }
    prompt_body = (
        "Nightly ledger reconciliation started flagging mismatches whenever an authorization hold "
        "is explicitly voided in `files/ledger_cache.rs`: customer spendable balances drop twice "
        "instead of returning to their original value, whereas captured holds and expired holds "
        "reconcile cleanly. Trace an account opened with `available_cents = 50000` and "
        "`pending_hold_cents = 0` that places a `12000` cent hold and then explicitly releases "
        "that same hold. Return:\n"
        "- `bug_method`: exact Rust method name on `LedgerCache` containing the sign error\n"
        "- `wrong_operator`: exact two-character Rust assignment operator mistakenly used on `available_cents`\n"
        "- `buggy_available_cents`: integer `available_cents` after placing and releasing the hold under the current code\n"
        "- `expected_available_cents`: integer `available_cents` after placing and releasing the hold once fixed"
    )
    write_task(
        out_dir,
        "04_rust_ledger_cache",
        {"ledger_cache.rs": ledger_cache_rs},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 05: Structured JSONL microservice logs (cross-file incident trace)
# ---------------------------------------------------------------------------

def build_task_05(out_dir: Path) -> None:
    rng = Random(1005)
    base_ts = datetime(2026, 3, 21, 14, 10, 0, tzinfo=timezone.utc)
    regions = ["us-east-1", "us-west-2", "eu-central-1"]
    healthy_workers = ["checkout-worker-01", "checkout-worker-02", "checkout-worker-03"]
    failing_worker = "checkout-worker-04"
    root_err = "POOL_EXHAUSTED"
    normal_paths = [
        ("GET", "/api/v2/catalog", 200),
        ("GET", "/api/v2/cart", 200),
        ("POST", "/api/v2/cart/items", 200),
        ("POST", "/api/v2/checkout", 200),
        ("GET", "/api/v2/auth/session", 200),
        ("GET", "/healthz", 200),
    ]

    gw_records: list[dict[str, Any]] = []
    co_records: list[dict[str, Any]] = []

    def iso(sec: int) -> str:
        return (base_ts + timedelta(seconds=sec)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Background normal traffic + harmless errors across 14:10:00Z - 14:17:00Z
    for i in range(88):
        sec = rng.randint(0, 415)
        trace_id = f"trc-{20260321}-{1000 + i:04d}"
        method, path, status = rng.choice(normal_paths)
        lat = rng.randint(18, 240)
        client_id = f"cli-{rng.randint(101, 148)}"
        if i in (11, 44):
            path, method, status, lat = "/api/v2/checkout", "POST", 422, rng.randint(45, 110)
            co_records.append({
                "ts": iso(sec),
                "level": "WARN",
                "service": "checkout-service",
                "trace_id": trace_id,
                "worker": rng.choice(healthy_workers),
                "order_id": f"ORD-{88000 + i}",
                "step": "validate_coupon",
                "err_code": "INVALID_COUPON",
                "db_host": "pg-orders-rw-01",
                "msg": "rejected checkout due to expired promo code",
            })
        elif i == 27:
            # Distractor 502 on a different endpoint
            path, method, status, lat = "/api/v2/shipping", "POST", 502, 1840
        elif i == 53:
            # Distractor 503 on catalog
            path, method, status, lat = "/api/v2/catalog", "GET", 503, 910
        elif path == "/api/v2/checkout" and status == 200:
            co_records.append({
                "ts": iso(sec),
                "level": "INFO",
                "service": "checkout-service",
                "trace_id": trace_id,
                "worker": rng.choice(healthy_workers),
                "order_id": f"ORD-{88000 + i}",
                "step": "commit_order",
                "err_code": None,
                "db_host": "pg-orders-rw-01",
                "msg": "order committed successfully",
            })

        gw_records.append({
            "ts": iso(sec),
            "level": "ERROR" if status >= 500 else ("WARN" if status >= 400 else "INFO"),
            "service": "edge-gateway",
            "trace_id": trace_id,
            "method": method,
            "path": path,
            "status": status,
            "latency_ms": lat,
            "region": rng.choice(regions),
            "client_id": client_id,
        })

    # Harmless cache warmup and pool config reload events in checkout_service
    co_records.append({
        "ts": iso(40),
        "level": "WARN",
        "service": "checkout-service",
        "trace_id": "sys-warmup-01",
        "worker": "checkout-worker-01",
        "order_id": None,
        "step": "cache_warmup",
        "err_code": "CACHE_MISS_BURST",
        "db_host": "pg-orders-ro-01",
        "msg": "initial SKU cache warmup took longer than target",
    })
    co_records.append({
        "ts": iso(120),
        "level": "INFO",
        "service": "checkout-service",
        "trace_id": "sys-reload-04",
        "worker": failing_worker,
        "order_id": None,
        "step": "config_reload",
        "err_code": None,
        "db_host": "pg-orders-rw-02",
        "msg": "reloaded connection pool settings max_conns=4 acquire_timeout_ms=2500",
    })

    # Real incident: 9 checkout 502s with strictly distinct latencies
    incident_latencies = [2615, 2740, 2890, 3120, 3485, 2680, 3910, 3055, 2795]
    incident_orders = [f"ORD-{91010 + k}" for k in range(len(incident_latencies))]
    for idx, (lat, oid) in enumerate(zip(incident_latencies, incident_orders)):
        sec = 132 + idx * 17
        trace_id = f"trc-20260321-9{idx:03d}"
        gw_records.append({
            "ts": iso(sec),
            "level": "ERROR",
            "service": "edge-gateway",
            "trace_id": trace_id,
            "method": "POST",
            "path": "/api/v2/checkout",
            "status": 502,
            "latency_ms": lat,
            "region": regions[idx % len(regions)],
            "client_id": f"cli-{210 + idx}",
        })
        co_records.append({
            "ts": iso(sec),
            "level": "ERROR",
            "service": "checkout-service",
            "trace_id": trace_id,
            "worker": failing_worker,
            "order_id": oid,
            "step": "acquire_db_conn",
            "err_code": root_err,
            "db_host": "pg-orders-rw-02",
            "msg": "unable to acquire database connection within 2500ms",
        })

    # Additional normal checkout logs so checkout_service.jsonl has ~100 realistic lines
    for j in range(55):
        sec = rng.randint(5, 418)
        co_records.append({
            "ts": iso(sec),
            "level": "INFO",
            "service": "checkout-service",
            "trace_id": f"trc-20260321-bg{j:03d}",
            "worker": rng.choice(healthy_workers),
            "order_id": f"ORD-{87000 + j}",
            "step": rng.choice(["price_cart", "reserve_stock", "authorize_card", "emit_receipt"]),
            "err_code": None,
            "db_host": "pg-orders-rw-01",
            "msg": "step completed within SLA",
        })

    gw_records.sort(key=lambda r: (r["ts"], r["trace_id"]))
    co_records.sort(key=lambda r: (r["ts"], r["trace_id"]))

    edge_jsonl = "\n".join(json.dumps(r, separators=(",", ":")) for r in gw_records) + "\n"
    checkout_jsonl = "\n".join(json.dumps(r, separators=(",", ":")) for r in co_records) + "\n"

    # Compute expected values directly
    max_idx = max(range(len(incident_latencies)), key=lambda i: incident_latencies[i])
    expect: dict[str, str | int] = {
        "failed_checkout_502_count": len(incident_latencies),
        "failing_worker": failing_worker,
        "root_error_code": root_err,
        "slowest_502_order_id": incident_orders[max_idx],
    }
    prompt_body = (
        "During an afternoon incident, shoppers hit gateway errors while attempting to complete "
        "checkout. Correlate `files/edge_gateway.jsonl` and `files/checkout_service.jsonl` by "
        "`trace_id` to investigate the HTTP `502` failures specifically on `/api/v2/checkout` "
        "(ignoring errors on other paths or 4xx validation rejections). Return:\n"
        "- `failed_checkout_502_count`: integer count of HTTP `502` responses on `/api/v2/checkout` in `files/edge_gateway.jsonl`\n"
        "- `failing_worker`: exact worker identifier in `files/checkout_service.jsonl` behind those failed checkout traces\n"
        "- `root_error_code`: exact uppercase `err_code` reported for those failed checkout traces\n"
        "- `slowest_502_order_id`: exact `order_id` (e.g. `ORD-91000`) for the `/api/v2/checkout` `502` request with the largest `latency_ms`"
    )
    write_task(
        out_dir,
        "05_jsonl_checkout_incident",
        {"edge_gateway.jsonl": edge_jsonl, "checkout_service.jsonl": checkout_jsonl},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 06: Nginx access.log + error.log audit (full-file counts + join)
# ---------------------------------------------------------------------------

def build_task_06(out_dir: Path) -> None:
    rng = Random(1006)
    base_ts = datetime(2026, 3, 18, 9, 0, 0, tzinfo=timezone.utc)
    healthy_upstreams = ["10.42.8.17:8080", "10.42.8.18:8080"]
    failing_upstream = "10.42.8.19:8080"
    clients = [
        "198.51.100.14",
        "198.51.100.27",
        "203.0.113.42",
        "203.0.113.88",
        "192.0.2.61",
        "192.0.2.104",
        "198.51.100.91",
    ]
    top_504_ip = "203.0.113.42"
    agents = [
        "MeridianSDK/3.4.1",
        "DataSyncBot/2.4",
        "Mozilla/5.0 (compatible; BillingClient/1.9)",
        "curl/8.6.0",
        "Go-http-client/2.0",
    ]
    normal_endpoints = [
        ("GET", "/v1/orders", 200),
        ("GET", "/v1/customers", 200),
        ("POST", "/v1/orders", 201),
        ("GET", "/v1/reports/summary", 200),
        ("GET", "/v1/inventory/levels", 200),
        ("GET", "/v1/metrics/health", 200),
    ]

    access_entries: list[tuple[int, str, int, int]] = []  # (sec, line, status, bytes)
    error_entries: list[tuple[int, str]] = []
    conn_id = 90100

    def access_ts(sec: int) -> str:
        return (base_ts + timedelta(seconds=sec)).strftime("%d/%b/%Y:%H:%M:%S +0000")

    def error_ts(sec: int) -> str:
        return (base_ts + timedelta(seconds=sec)).strftime("%Y/%m/%d %H:%M:%S")

    # 135 normal/distractor access lines
    for i in range(135):
        sec = rng.randint(0, 1790)
        ip = rng.choice(clients)
        ua = rng.choice(agents)
        method, path, status = rng.choice(normal_endpoints)
        if i % 19 == 0:
            status, body_bytes = 404, 153
            path = f"/v1/orders/missing-{i}"
            rt = round(rng.uniform(0.012, 0.065), 3)
        elif i % 29 == 0:
            status, body_bytes = 429, 118
            path = "/v1/reports/export"
            rt = round(rng.uniform(0.004, 0.018), 3)
        elif i == 71:
            # Single harmless 502 during a pod recycle on a healthy node
            status, body_bytes = 502, 166
            path = "/v1/orders"
            rt = 0.042
            conn_id += 1
            error_entries.append((
                sec,
                f'{error_ts(sec)} [error] 4182#4182: *{conn_id} connect() failed '
                f'(111: Connection refused) while connecting to upstream, client: {ip}, '
                f'server: api.meridian.example, request: "{method} {path} HTTP/1.1", '
                f'upstream: "http://{healthy_upstreams[0]}{path}", host: "api.meridian.example"',
            ))
        else:
            body_bytes = rng.randint(420, 9800)
            rt = round(rng.uniform(0.018, 0.420), 3)

        line = (
            f'{ip} - - [{access_ts(sec)}] "{method} {path} HTTP/1.1" {status} {body_bytes} '
            f'"-" "{ua}" rt={rt:.3f} uct=0.002 urt={max(0.001, rt - 0.002):.3f}'
        )
        access_entries.append((sec, line, status, body_bytes))

    # 22 harmless [warn] lines in error.log (buffered responses)
    for w in range(22):
        sec = rng.randint(10, 1780)
        conn_id += 1
        ip = rng.choice(clients)
        up = rng.choice(healthy_upstreams)
        error_entries.append((
            sec,
            f'{error_ts(sec)} [warn] 4182#4182: *{conn_id} an upstream response is buffered '
            f'to a temporary file /var/cache/nginx/proxy_temp/4/02/0000000{w:03d} while reading '
            f'upstream, client: {ip}, server: api.meridian.example, '
            f'request: "GET /v1/reports/summary HTTP/1.1", upstream: "http://{up}/v1/reports/summary", '
            f'host: "api.meridian.example"',
        ))

    # 24 genuine 504 timeouts all hitting failing_upstream, with top_504_ip clearly leading
    timeout_ips = (
        [top_504_ip] * 10
        + ["198.51.100.14"] * 5
        + ["203.0.113.88"] * 4
        + ["192.0.2.61"] * 3
        + ["198.51.100.27"] * 2
    )
    rng.shuffle(timeout_ips)
    for idx, ip in enumerate(timeout_ips):
        sec = 320 + idx * 45 + rng.randint(0, 15)
        path = "/v1/reports/export" if idx % 3 != 0 else "/v1/reports/reconcile"
        rt = round(rng.uniform(30.001, 30.018), 3)
        conn_id += 1
        access_entries.append((
            sec,
            f'{ip} - - [{access_ts(sec)}] "GET {path} HTTP/1.1" 504 167 "-" '
            f'"DataSyncBot/2.4" rt={rt:.3f} uct=0.002 urt={rt - 0.002:.3f}',
            504,
            167,
        ))
        error_entries.append((
            sec,
            f'{error_ts(sec)} [error] 4182#4182: *{conn_id} upstream timed out '
            f'(110: Connection timed out) while reading response header from upstream, '
            f'client: {ip}, server: api.meridian.example, request: "GET {path} HTTP/1.1", '
            f'upstream: "http://{failing_upstream}{path}", host: "api.meridian.example"',
        ))

    access_entries.sort(key=lambda item: item[0])
    error_entries.sort(key=lambda item: item[0])

    access_log = "\n".join(item[1] for item in access_entries) + "\n"
    error_log = "\n".join(item[1] for item in error_entries) + "\n"

    total_504 = sum(1 for item in access_entries if item[2] == 504)
    total_bytes_200 = sum(item[3] for item in access_entries if item[2] == 200)

    expect: dict[str, str | int] = {
        "total_504_count": total_504,
        "top_504_client_ip": top_504_ip,
        "failing_upstream": failing_upstream,
        "total_bytes_200": total_bytes_200,
    }
    prompt_body = (
        "API consumers reported gateway timeout spikes on our edge Nginx proxy. Analyze the full "
        "`files/access.log` and `files/error.log` to quantify the impact and isolate the broken "
        "backend node. Return:\n"
        "- `total_504_count`: integer total number of HTTP `504` responses in `files/access.log`\n"
        "- `top_504_client_ip`: exact IPv4 address string that received the most HTTP `504` responses\n"
        "- `failing_upstream`: exact `IP:port` string (without `http://` or path) of the upstream backend responsible for the `upstream timed out` errors in `files/error.log`\n"
        "- `total_bytes_200`: integer sum of response body bytes (the field immediately after status `200`) across every HTTP `200` request in `files/access.log`"
    )
    write_task(
        out_dir,
        "06_nginx_traffic_audit",
        {"access.log": access_log, "error.log": error_log},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 07: PostgreSQL server & slow-query log (full scan + event correlation)
# ---------------------------------------------------------------------------

def build_task_07(out_dir: Path) -> None:
    rng = Random(1007)
    base_ts = datetime(2026, 3, 19, 3, 0, 0, tzinfo=timezone.utc)
    users = ["app_reader", "billing_svc", "reporting_svc", "worker_etl", "api_writer"]
    tables = [
        "audit_events",
        "invoice_items",
        "ledger_entries",
        "user_sessions",
        "webhook_deliveries",
        "customer_accounts",
    ]
    normal_pids = [28104, 28119, 28142, 28205, 28288, 28311, 28374]
    slowest_pid = 28640
    slowest_table = "ledger_entries"
    deadlock_aborted_pid = 28501
    deadlock_other_pid = 28477

    entries: list[tuple[float, str]] = []

    def pg_ts(sec: float) -> str:
        dt = base_ts + timedelta(seconds=sec)
        ms = dt.microsecond // 1000
        return dt.strftime("%Y-%m-%d %H:%M:%S") + f".{ms:03d} UTC"

    # Normal queries (< 700 ms)
    for i in range(138):
        sec = rng.uniform(0.0, 3550.0)
        pid = rng.choice(normal_pids)
        user = rng.choice(users)
        tbl = rng.choice(tables)
        dur = rng.uniform(14.0, 680.0)
        if i % 3 == 0:
            stmt = f"SELECT id, updated_at FROM {tbl} WHERE tenant_id = {rng.randint(10, 99)} ORDER BY updated_at DESC LIMIT 50;"
        elif i % 3 == 1:
            stmt = f"UPDATE {tbl} SET status = 'synced', updated_at = NOW() WHERE id = {rng.randint(10000, 99999)};"
        else:
            stmt = f"SELECT COUNT(*) FROM {tbl} WHERE created_at >= '2026-03-18 00:00:00+00' AND status = 'active';"
        entries.append((
            sec,
            f"{pg_ts(sec)} [{pid}] {user}@prod_db LOG:  duration: {dur:.3f} ms  statement: {stmt}",
        ))

    # 11 slow queries strictly > 1000 ms (excluding the single slowest)
    slow_durations = [1184.210, 1420.550, 1892.340, 2310.805, 1650.112, 2940.775, 1305.420, 3412.600, 1511.980, 2088.145, 2675.330]
    for idx, dur in enumerate(slow_durations):
        sec = 210.0 + idx * 290.0
        pid = normal_pids[idx % len(normal_pids)]
        tbl = tables[(idx + 1) % len(tables)]
        stmt = (
            f"SELECT tenant_id, SUM(amount_cents) FROM {tbl} "
            f"WHERE created_at >= '2026-01-01' GROUP BY tenant_id ORDER BY 2 DESC;"
        )
        entries.append((
            sec,
            f"{pg_ts(sec)} [{pid}] reporting_svc@prod_db LOG:  duration: {dur:.3f} ms  statement: {stmt}",
        ))

    # The single slowest query
    slowest_sec = 2145.412
    entries.append((
        slowest_sec,
        f"{pg_ts(slowest_sec)} [{slowest_pid}] reporting_svc@prod_db LOG:  duration: 6482.415 ms  "
        f"statement: SELECT account_id, SUM(delta_cents) FROM {slowest_table} "
        f"WHERE posted_at BETWEEN '2025-01-01' AND '2026-03-19' GROUP BY account_id;",
    ))

    # 6 checkpoint pairs (starting + complete)
    checkpoint_count = 6
    for c in range(checkpoint_count):
        c_sec = 300.0 + c * 600.0
        entries.append((c_sec, f"{pg_ts(c_sec)} [1402] @ LOG:  checkpoint starting: time"))
        written = rng.randint(1200, 4800)
        elapsed = rng.uniform(18.2, 42.6)
        entries.append((
            c_sec + elapsed,
            f"{pg_ts(c_sec + elapsed)} [1402] @ LOG:  checkpoint complete: wrote {written} buffers (12.4%); "
            f"0 WAL file(s) added, 2 removed, 1 recycled; write={elapsed - 1.2:.3f} s, sync=0.114 s, total={elapsed:.3f} s",
        ))

    # 12 autovacuum logs
    for v in range(12):
        v_sec = 140.0 + v * 285.0
        tbl = tables[v % len(tables)]
        entries.append((
            v_sec,
            f'{pg_ts(v_sec)} [{29000 + v}] @ LOG:  automatic vacuum of table "prod_db.public.{tbl}": '
            f"index scans: 1, pages: 0 removed, {rng.randint(800, 5200)} remain, tuples: {rng.randint(400, 9000)} removed",
        ))

    # One harmless lock wait that resolves without deadlocking
    entries.append((
        980.100,
        f"{pg_ts(980.100)} [28205] api_writer@prod_db LOG:  process 28205 still waiting for ExclusiveLock on tuple (412,18) of relation 19402 after 1001.204 ms",
    ))
    entries.append((
        980.620,
        f"{pg_ts(980.620)} [28205] api_writer@prod_db LOG:  process 28205 acquired ExclusiveLock on tuple (412,18) of relation 19402 after 1521.410 ms",
    ))

    # One real deadlock event
    dl_sec = 1642.805
    entries.append((
        dl_sec,
        f"{pg_ts(dl_sec)} [{deadlock_aborted_pid}] billing_svc@prod_db ERROR:  deadlock detected",
    ))
    entries.append((
        dl_sec + 0.001,
        f"{pg_ts(dl_sec + 0.001)} [{deadlock_aborted_pid}] billing_svc@prod_db DETAIL:  "
        f"Process {deadlock_aborted_pid} waits for ShareLock on transaction 9481203; blocked by process {deadlock_other_pid}. "
        f"Process {deadlock_other_pid} waits for ShareLock on transaction 9481198; blocked by process {deadlock_aborted_pid}.",
    ))
    entries.append((
        dl_sec + 0.002,
        f"{pg_ts(dl_sec + 0.002)} [{deadlock_aborted_pid}] billing_svc@prod_db STATEMENT:  "
        f"UPDATE invoice_items SET settled = true WHERE invoice_id = 441082;",
    ))

    # Harmless client disconnect warnings
    for d in range(8):
        d_sec = rng.uniform(50.0, 3500.0)
        entries.append((
            d_sec,
            f"{pg_ts(d_sec)} [{28900 + d}] app_reader@prod_db LOG:  could not receive data from client: Connection reset by peer",
        ))

    entries.sort(key=lambda item: item[0])
    pg_log = "\n".join(item[1] for item in entries) + "\n"

    expect: dict[str, str | int] = {
        "queries_over_1000ms": len(slow_durations) + 1,
        "slowest_query_pid": slowest_pid,
        "slowest_query_table": slowest_table,
        "deadlock_aborted_pid": deadlock_aborted_pid,
        "checkpoint_count": checkpoint_count,
    }
    prompt_body = (
        "Our overnight database batch run experienced latency spikes and an aborted billing "
        "transaction. Examine the entire PostgreSQL log in `files/postgresql.log` and report:\n"
        "- `queries_over_1000ms`: integer count of `LOG:  duration: ... ms  statement:` entries strictly exceeding `1000` ms\n"
        "- `slowest_query_pid`: integer PostgreSQL process ID (the number in square brackets) for the single slowest logged statement\n"
        "- `slowest_query_table`: exact unqualified table name queried by that slowest statement\n"
        "- `deadlock_aborted_pid`: integer PostgreSQL process ID on the `ERROR:  deadlock detected` line\n"
        "- `checkpoint_count`: integer count of `checkpoint complete:` events in the log"
    )
    write_task(
        out_dir,
        "07_pg_slow_query_trace",
        {"postgresql.log": pg_log},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 08: Tabular data — warehouse shipments joined with product catalog
# ---------------------------------------------------------------------------

def build_task_08(out_dir: Path) -> None:
    rng = Random(1008)
    categories = ["IndustrialSensors", "PowerModules", "OpticCables", "RackEnclosures", "CoolingUnits"]
    warehouses = ["WH-EAST-1", "WH-EAST-2", "WH-WEST-1", "WH-CENTRAL-1", "WH-SOUTH-1"]
    carriers = ["FreightLine", "ApexCargo", "NordicExpress", "ContinentalAir"]

    catalog_rows: list[dict[str, Any]] = []
    for i in range(50):
        cat = categories[i % len(categories)]
        base_weight = {
            "IndustrialSensors": 350,
            "PowerModules": 1450,
            "OpticCables": 620,
            "RackEnclosures": 4800,
            "CoolingUnits": 2900,
        }[cat]
        sku_id = f"SKU-{4100 + i}"
        catalog_rows.append({
            "sku_id": sku_id,
            "product_name": f"{cat[:-1]}-Model-{chr(65 + (i % 10))}{10 + i}",
            "category": cat,
            "unit_price_cents": rng.randint(18, 420) * 100,
            "unit_weight_g": base_weight + rng.randint(-120, 480),
            "status": "DISCONTINUED" if i % 13 == 0 else "ACTIVE",
        })
    sku_map = {r["sku_id"]: r for r in catalog_rows}

    shipments: list[dict[str, Any]] = []
    start_day = datetime(2026, 1, 2, tzinfo=timezone.utc)
    for j in range(360):
        ship_date = (start_day + timedelta(days=j % 85)).strftime("%Y-%m-%d")
        # Gently weight WH-CENTRAL-1 and RackEnclosures so maxima are clear and realistic
        wh = "WH-CENTRAL-1" if j % 4 == 0 else rng.choice(warehouses)
        if j % 5 == 0:
            enclosure_skus = [r["sku_id"] for r in catalog_rows if r["category"] == "RackEnclosures"]
            sku_id = rng.choice(enclosure_skus)
        else:
            sku_id = rng.choice(catalog_rows)["sku_id"]

        r_val = rng.random()
        if r_val < 0.72:
            status = "DELIVERED"
        elif r_val < 0.84:
            status = "IN_TRANSIT"
        elif r_val < 0.93:
            status = "CANCELLED"
        else:
            status = "RETURNED"

        qty = rng.randint(1, 18)
        transit_days = rng.randint(1, 9)
        shipments.append({
            "shipment_id": f"SHP-{20260001 + j}",
            "ship_date": ship_date,
            "warehouse": wh,
            "sku_id": sku_id,
            "quantity": qty,
            "status": status,
            "carrier": rng.choice(carriers),
            "transit_days": transit_days,
        })

    def to_csv(rows: list[dict[str, Any]], fieldnames: list[str]) -> str:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buf.getvalue()

    catalog_csv = to_csv(
        catalog_rows,
        ["sku_id", "product_name", "category", "unit_price_cents", "unit_weight_g", "status"],
    )
    shipments_csv = to_csv(
        shipments,
        ["shipment_id", "ship_date", "warehouse", "sku_id", "quantity", "status", "carrier", "transit_days"],
    )

    delivered = [s for s in shipments if s["status"] == "DELIVERED"]
    delivered_rev = sum(s["quantity"] * sku_map[s["sku_id"]]["unit_price_cents"] for s in delivered)
    wh_weight: dict[str, int] = defaultdict(int)
    cat_weight: dict[str, int] = defaultdict(int)
    for s in delivered:
        w = s["quantity"] * sku_map[s["sku_id"]]["unit_weight_g"]
        wh_weight[s["warehouse"]] += w
        cat_weight[sku_map[s["sku_id"]]["category"]] += w

    top_wh = max(sorted(wh_weight), key=lambda k: wh_weight[k])
    top_cat = max(sorted(cat_weight), key=lambda k: cat_weight[k])
    delayed_delivered = sum(1 for s in delivered if s["transit_days"] > 5)

    expect: dict[str, str | int] = {
        "delivered_shipment_count": len(delivered),
        "delivered_revenue_cents": delivered_rev,
        "top_warehouse_by_weight": top_wh,
        "heaviest_category": top_cat,
        "delayed_delivered_count": delayed_delivered,
    }
    prompt_body = (
        "Operations needs a Q1 fulfillment reconciliation across `files/catalog.csv` and "
        "`files/shipments.csv`. Consider ONLY shipments whose `status` in `files/shipments.csv` "
        "is `DELIVERED` (ignore `IN_TRANSIT`, `CANCELLED`, and `RETURNED`, regardless of whether "
        "a SKU is marked `DISCONTINUED` in the catalog). Compute:\n"
        "- `delivered_shipment_count`: integer number of `DELIVERED` shipment rows\n"
        "- `delivered_revenue_cents`: integer sum of `quantity * unit_price_cents` across all `DELIVERED` shipments\n"
        "- `top_warehouse_by_weight`: exact `warehouse` code with the highest total shipped weight (`quantity * unit_weight_g`) among `DELIVERED` shipments\n"
        "- `heaviest_category`: exact `category` name with the highest total shipped weight among `DELIVERED` shipments\n"
        "- `delayed_delivered_count`: integer count of `DELIVERED` shipments with `transit_days` strictly greater than 5"
    )
    write_task(
        out_dir,
        "08_csv_warehouse_audit",
        {"catalog.csv": catalog_csv, "shipments.csv": shipments_csv},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 09: Structured data — cloud billing CSV + cost-center JSON registry
# ---------------------------------------------------------------------------

def build_task_09(out_dir: Path) -> None:
    rng = Random(1009)
    departments = ["PlatformInfra", "DataScience", "CoreProduct", "SecurityOps", "EnterpriseApps"]
    services = ["ComputeEngine", "ManagedPostgres", "ObjectStorage", "KubernetesControl", "DataWarehouse", "EdgeCDN"]
    regions = ["us-east-1", "us-west-2", "eu-central-1", "ap-southeast-1"]

    projects: list[dict[str, Any]] = []
    project_specs = [
        ("proj-core-api", "CoreProduct", 125_000, True),
        ("proj-core-web", "CoreProduct", 90_000, True),
        ("proj-core-mobile", "CoreProduct", 70_000, True),
        ("proj-core-billing", "CoreProduct", 110_000, True),
        ("proj-core-checkout", "CoreProduct", 140_000, True),
        ("proj-infra-k8s", "PlatformInfra", 210_000, True),
        ("proj-infra-mesh", "PlatformInfra", 130_000, True),
        ("proj-infra-ci", "PlatformInfra", 85_000, True),
        ("proj-infra-observ", "PlatformInfra", 160_000, True),
        ("proj-infra-dns", "PlatformInfra", 45_000, True),
        ("proj-infra-sandbox", "PlatformInfra", 30_000, False),
        ("proj-ds-training", "DataScience", 190_000, True),
        ("proj-ds-features", "DataScience", 115_000, True),
        ("proj-ds-inference", "DataScience", 150_000, True),
        ("proj-ds-notebooks", "DataScience", 65_000, True),
        ("proj-ds-evals", "DataScience", 75_000, True),
        ("proj-sec-siem", "SecurityOps", 145_000, True),
        ("proj-sec-scanner", "SecurityOps", 80_000, True),
        ("proj-sec-vault", "SecurityOps", 60_000, True),
        ("proj-sec-iam", "SecurityOps", 55_000, True),
        ("proj-sec-audit", "SecurityOps", 95_000, True),
        ("proj-ent-crm", "EnterpriseApps", 90_000, True),
        ("proj-ent-erp", "EnterpriseApps", 120_000, True),
        ("proj-ent-support", "EnterpriseApps", 70_000, True),
        ("proj-ent-reporting", "EnterpriseApps", 105_000, True),
        ("proj-ent-legacy", "EnterpriseApps", 40_000, False),
    ]
    for idx, (pid, dept, budget, active) in enumerate(project_specs):
        projects.append({
            "project_id": pid,
            "department": dept,
            "cost_center_code": f"CC-{400 + idx}",
            "owner_email": f"lead-{pid.replace('proj-', '')}@meridian.example",
            "monthly_budget_cents": budget,
            "active": active,
        })

    # Superseded pre-2026 mappings (believable distractor!)
    superseded_mappings = [
        {
            "project_id": "proj-infra-k8s",
            "previous_department": "CoreProduct",
            "effective_until": "2025-12-31",
            "note": "Reassigned to PlatformInfra under 2026 FinOps reorganization.",
        },
        {
            "project_id": "proj-ds-inference",
            "previous_department": "CoreProduct",
            "effective_until": "2025-12-31",
            "note": "Moved into DataScience cost center.",
        },
        {
            "project_id": "proj-sec-siem",
            "previous_department": "PlatformInfra",
            "effective_until": "2025-12-31",
            "note": "Carved out into dedicated SecurityOps budget.",
        },
        {
            "project_id": "proj-core-billing",
            "previous_department": "EnterpriseApps",
            "effective_until": "2025-12-31",
            "note": "Transferred to CoreProduct revenue engineering.",
        },
    ]

    cost_centers_obj = {
        "schema_version": "2026.1",
        "effective_date": "2026-01-01",
        "currency": "USD_CENTS",
        "departments": departments,
        "projects": projects,
        "superseded_mappings": superseded_mappings,
    }
    cost_centers_json = json.dumps(cost_centers_obj, indent=2) + "\n"

    proj_by_id = {p["project_id"]: p for p in projects}
    infra_pids = [p["project_id"] for p in projects if p["department"] == "PlatformInfra" and p["active"]]
    usage_rows: list[dict[str, Any]] = []
    for k in range(380):
        day = (k % 31) + 1
        date_str = f"2026-03-{day:02d}"
        pid = rng.choice(infra_pids) if k % 4 == 0 else rng.choice(projects)["project_id"]
        svc = "ComputeEngine" if k % 3 == 0 else rng.choice(services)
        env = "prod" if k % 10 < 6 else ("staging" if k % 10 < 8 else "dev")
        billable = "false" if (k % 11 == 0 or not proj_by_id[pid]["active"] and k % 3 == 0) else "true"
        units = rng.randint(15, 950)
        base_cost = rng.randint(2500, 14500)
        if pid in ("proj-infra-k8s", "proj-ds-training", "proj-core-checkout"):
            base_cost += 6000
        if svc == "ComputeEngine":
            base_cost += 3500
        usage_rows.append({
            "usage_id": f"USG-{2026030001 + k}",
            "date": date_str,
            "project_id": pid,
            "service": svc,
            "region": rng.choice(regions),
            "usage_units": units,
            "cost_cents": base_cost,
            "env": env,
            "billable": billable,
        })

    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["usage_id", "date", "project_id", "service", "region", "usage_units", "cost_cents", "env", "billable"],
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(usage_rows)
    cloud_usage_csv = buf.getvalue()

    total_billable_prod = sum(
        r["cost_cents"] for r in usage_rows if r["billable"] == "true" and r["env"] == "prod"
    )
    dept_spend: dict[str, int] = defaultdict(int)
    svc_spend: dict[str, int] = defaultdict(int)
    proj_spend: dict[str, int] = defaultdict(int)
    for r in usage_rows:
        if r["billable"] == "true":
            dept = proj_by_id[r["project_id"]]["department"]
            dept_spend[dept] += r["cost_cents"]
            svc_spend[r["service"]] += r["cost_cents"]
            proj_spend[r["project_id"]] += r["cost_cents"]

    top_dept = max(sorted(dept_spend), key=lambda d: dept_spend[d])
    top_svc = max(sorted(svc_spend), key=lambda s: svc_spend[s])
    over_budget_active = sum(
        1
        for p in projects
        if p["active"] and proj_spend[p["project_id"]] > p["monthly_budget_cents"]
    )

    expect: dict[str, str | int] = {
        "total_billable_prod_cents": total_billable_prod,
        "highest_spend_department": top_dept,
        "over_budget_project_count": over_budget_active,
        "top_service_name": top_svc,
    }
    prompt_body = (
        "FinOps is closing March 2026 cloud spend using `files/cost_centers.json` and "
        "`files/cloud_usage.csv`. Always use the current 2026 `projects` array in "
        "`files/cost_centers.json` (not `superseded_mappings`). Compute:\n"
        "- `total_billable_prod_cents`: integer sum of `cost_cents` for rows where `billable` is `true` and `env` is `prod`\n"
        "- `highest_spend_department`: exact current `department` name with the highest total `billable=true` spend across all environments\n"
        "- `over_budget_project_count`: integer count of projects with `active: true` whose total `billable=true` spend across all environments strictly exceeds their `monthly_budget_cents`\n"
        "- `top_service_name`: exact `service` name with the largest total `billable=true` spend across all environments"
    )
    write_task(
        out_dir,
        "09_csv_cloud_billing",
        {"cost_centers.json": cost_centers_json, "cloud_usage.csv": cloud_usage_csv},
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 10: Prose/Policy — Support SLA Handbook + 2026 Enterprise Addendum
# ---------------------------------------------------------------------------

def build_task_10(out_dir: Path) -> None:
    sla_handbook_md = """# Meridian Cloud Support & Incident Response Handbook

**Document ID:** OPS-SLA-2025.4
**Effective Date:** 2025-04-01
**Policy Owner:** VP of Reliability & Customer Operations
**Applies To:** All commercial hosted deployments of Meridian Cloud Platform (MCP)

---

## 1. Purpose and Scope

This handbook establishes the operational service level agreements (SLAs), incident severity definitions, communication cadences, maintenance windows, availability commitments, and post-incident reporting obligations for Meridian Cloud Platform customers. Unless explicitly modified by a signed written addendum or regional compliance rider that references this document ID, the commitments defined below govern all active customer subscriptions.

Commercial support covers managed API gateways, identity federation endpoints, workflow execution clusters, managed PostgreSQL data planes, and customer-facing administrative consoles operated in production regions (`us-east-1`, `us-west-2`, `eu-central-1`, `eu-west-1`, and `ap-southeast-1`). Preview features, beta SDKs, developer sandboxes, and customer-hosted self-managed runners are excluded from availability guarantees and financial credit remedies.

## 2. Support Tiers Overview

Meridian Cloud offers five commercial support tiers. Tier assignment is governed by the active Order Form and reflected in the customer's billing metadata.

| Support Tier | Coverage Window | Primary Channels | Dedicated TAM | Custom Escalation Bridge | Availability Target |
| --- | --- | --- | --- | --- | --- |
| Standard | Business Hours (08:00-18:00 local, Mon-Fri) | Web Portal, Email | No | No | 99.50% |
| Business | Extended (06:00-22:00 UTC, Mon-Sat) | Web Portal, Email, Chat | No | No | 99.90% |
| Enterprise | 24x7x365 (Sev-1/Sev-2), Business Hours (Sev-3/Sev-4) | Web Portal, Phone, Slack Connect | Shared | Sev-1 Only | 99.95% |
| Enterprise Plus | 24x7x365 (All Severities) | Web Portal, Phone, Slack Connect, Pager Bridge | Named | Sev-1 & Sev-2 | 99.95% |
| Government Cloud | 24x7x365 (Cleared US Citizens Only) | Gov Portal, Encrypted Phone | Named | Sev-1 & Sev-2 | 99.95% |

Customers upgrading mid-quarter inherit the new tier's response targets at 00:00 UTC on the first calendar day of the month following contract execution. Downgrades take effect at the end of the current annual commitment term.

## 3. Incident Severity Classification

Support engineers and on-call incident commanders classify every incoming case using the criteria below. Customers may suggest an initial severity when filing a ticket; Meridian reserves the right to reclassify tickets whose observed production impact does not match the stated definition, after notifying the customer's primary technical contact.

### 3.1 Sev-1 (Critical Production Outage)
Complete unavailability of a production environment, widespread authentication failure preventing user access, sustained error rates exceeding 5% across core transactional APIs for more than five consecutive minutes, or confirmed risk of active data corruption or unauthorized cross-tenant exposure. No viable operational workaround exists.

### 3.2 Sev-2 (Major Production Degradation)
Core production services remain reachable, but a primary business workflow experiences severe latency degradation (p99 latency above 5x baseline), partial regional failure with degraded failover, or intermittent error rates between 1% and 5%. A temporary workaround may exist but imposes substantial operational overhead on customer teams.

### 3.3 Sev-3 (Minor Functional Impact)
A non-critical feature, reporting export, secondary integration, or administrative screen behaves inconsistently while core production APIs operate normally. A documented workaround is available, or the issue affects only staging and pre-production environments.

### 3.4 Sev-4 (General Guidance and Feature Requests)
Configuration questions, documentation clarifications, architecture best-practice reviews, billing inquiries, or enhancement requests without production service impact.

## 4. Initial Response and Escalation Targets

Response timers start when a ticket is created through an authorized channel with sufficient diagnostic context (tenant identifier, timestamp in UTC, and affected region). Automated acknowledgment emails do not stop the initial response clock; a substantive response from an assigned support engineer or incident commander is required.

| Support Tier | Sev-1 Initial Response | Sev-2 Initial Response | Sev-3 Initial Response | Sev-4 Initial Response |
| --- | --- | --- | --- | --- |
| Standard | 4 hours | 8 business hours | 2 business days | 3 business days |
| Business | 1 hour | 4 hours | 1 business day | 2 business days |
| Enterprise | 30 minutes | 2 hours | 8 business hours | 1 business day |
| Enterprise Plus | 15 minutes | 60 minutes | 4 hours | 1 business day |
| Government Cloud | 15 minutes | 45 minutes | 4 hours | 1 business day |

### 4.1 Internal Escalation Ladder
If an incident remains unmitigated beyond the elapsed duration thresholds below, automatic escalation triggers within PagerDuty and the Reliability Operations Center (ROC):

1. **Level 1 (On-Call Support Engineer):** Owns initial triage, telemetry verification, and status-page correlation.
2. **Level 2 (Service Reliability Engineer):** Paged automatically at 15 minutes for Sev-1 (Enterprise and above) or 60 minutes for Sev-2 if root cause is not yet isolated.
3. **Level 3 (Principal Engineer & Incident Commander):** Engaged at 30 minutes for unresolved Sev-1 events to coordinate cross-service rollback or regional traffic drain.
4. **Level 4 (VP of Engineering & Customer Executive Sponsor):** Notified at 60 minutes for unresolved Sev-1 events impacting multiple Enterprise or Enterprise Plus accounts.

## 5. Incident Communication Cadence

During active incidents, Meridian posts public updates on `status.meridian.example` for multi-tenant events and delivers private updates inside the customer ticket or dedicated Slack Connect channel for single-tenant events.

| Severity | Minimum Update Interval | Bridge Call Option | Closure Verification |
| --- | --- | --- | --- |
| Sev-1 | Every 30 minutes | Mandatory for Enterprise / Enterprise Plus | Customer written confirmation or 24h stable monitoring |
| Sev-2 | Every 2 hours | Optional on customer request | 48h stable monitoring |
| Sev-3 | Every 1 business day | Not applicable | Engineer resolution note |
| Sev-4 | Every 2 business days | Not applicable | Engineer response |

## 6. Planned and Emergency Maintenance

### 6.1 Standard Regional Maintenance Windows
Routine kernel patching, database minor-version upgrades, and load-balancer certificate rotations occur during published regional low-traffic windows. Meridian provides at least 7 calendar days advance notice for any planned maintenance expected to introduce more than 30 seconds of connection reset or read-only failover.

| Region | Standard Window (UTC) | Typical Frequency | Max Expected Failover |
| --- | --- | --- | --- |
| us-east-1 | Sunday 05:00-07:00 UTC | Monthly | 45 seconds |
| us-west-2 | Sunday 08:00-10:00 UTC | Monthly | 45 seconds |
| eu-central-1 | Sunday 01:00-03:00 UTC | Monthly | 45 seconds |
| eu-west-1 | Sunday 02:00-04:00 UTC | Monthly | 45 seconds |
| ap-southeast-1 | Saturday 17:00-19:00 UTC | Monthly | 60 seconds |

### 6.2 Emergency Security Maintenance
When a critical zero-day vulnerability (CVSS >= 9.0) or imminent infrastructure hardware failure threatens tenant confidentiality or availability, Meridian may perform emergency maintenance with as little as 2 hours notice. Emergency security patching does not count as Unscheduled Downtime provided the total outage does not exceed 15 minutes.

## 7. Monthly Availability Calculation and Service Credits

Monthly Uptime Percentage is calculated for each calendar month as:

`Monthly Uptime % = ((Total Minutes in Calendar Month - Unscheduled Downtime Minutes) / Total Minutes in Calendar Month) * 100`

A minute counts as Unscheduled Downtime only when external synthetic probes and internal gateway telemetry both observe a sustained error rate above 5% across all availability zones in the customer's primary production region.

### 7.1 Service Credit Schedule (Enterprise, Enterprise Plus, Government Cloud)

| Monthly Uptime Percentage | Service Credit (% of Monthly Subscription Fee) |
| --- | --- |
| 99.95% or higher | 0% |
| At least 99.90% and less than 99.95% | 10% |
| At least 99.50% and less than 99.90% | 25% |
| Less than 99.50% | 50% |

### 7.2 Service Credit Schedule (Business Tier)

| Monthly Uptime Percentage | Service Credit (% of Monthly Subscription Fee) |
| --- | --- |
| 99.90% or higher | 0% |
| At least 99.50% and less than 99.90% | 10% |
| Less than 99.50% | 25% |

### 7.3 Credit Claim Procedure and Filing Deadline
To receive a Service Credit, the customer must submit a written claim to `billing-credits@meridian.example` containing the affected tenant ID, UTC timestamps of the outage, and corresponding support ticket numbers. Under this base handbook, claims must be submitted within **30 calendar days** following the end of the calendar month in which the outage occurred. Approved credits are applied to the next issued invoice and cannot be redeemed for cash or exceed 50% of a single month's recurring platform fees.

## 8. Exclusions and Force Majeure

Unscheduled Downtime does not include unavailability resulting from:
1. Scheduled maintenance announced in compliance with Section 6.1.
2. Emergency security maintenance lasting 15 minutes or less under Section 6.2.
3. Customer misconfiguration of identity providers, IP allowlists, webhook receivers, or DNS records.
4. API throttling or rate-limit rejections caused by traffic exceeding contracted plan quotas.
5. Defects in customer-authored custom scripts, plugins, or third-party data connectors.
6. Internet backbone disruptions outside Meridian's autonomous system boundaries.
7. Acts of God, declared war, civil unrest, or regional utility grid failures (Force Majeure).
8. Suspension or termination of service due to overdue undisputed invoices or Acceptable Use violations.

## 9. Post-Incident Review and External RCA Policy

Meridian conducts an internal blameless postmortem for every Sev-1 incident and every Sev-2 incident lasting longer than 45 minutes. For qualifying Sev-1 production incidents, Meridian publishes an External Root-Cause Analysis (RCA) report summarizing the timeline, contributing technical factors, customer impact scope, and corrective action items with target completion dates.

Under this base handbook:
- **Preliminary Incident Summary:** Delivered within 24 hours of incident resolution for Enterprise, Enterprise Plus, and Government Cloud tiers.
- **External RCA Report:** Published within **5 business days** of incident resolution for Sev-1 incidents affecting Enterprise and Enterprise Plus accounts (and within 7 business days for Business tier accounts upon written request).
- **Corrective Action Follow-Up:** High-priority remediation items tracked to completion and reviewed during quarterly business reviews (QBRs).

## 10. Revision History and Policy Governance

This handbook is reviewed semi-annually by Reliability Engineering, Legal, and Customer Operations. Older figures listed below are historical only and no longer apply.

| Version | Effective Date | Summary of Changes |
| --- | --- | --- |
| OPS-SLA-2023.1 | 2023-01-15 | Initial commercial SLA publication; Enterprise Sev-1 response set to 45 minutes; credit claim window 15 calendar days. |
| OPS-SLA-2024.1 | 2024-02-01 | Introduced Enterprise Plus tier with 20-minute Sev-1 initial response and 7-business-day RCA delivery; credit claim window raised to 20 calendar days. |
| OPS-SLA-2024.3 | 2024-09-01 | Added ap-southeast-1 maintenance window and clarified emergency CVSS >= 9.0 patching exclusion. |
| OPS-SLA-2025.4 | 2025-04-01 | Tightened Enterprise Plus Sev-1 response to 15 minutes, extended credit claim window to 30 calendar days, and reduced Sev-1 external RCA delivery to 5 business days. |
"""

    addendum_md = """# 2026 Enterprise Plus SLA Addendum

**Document ID:** OPS-SLA-ADD-2026.1
**Amends:** Meridian Cloud Support & Incident Response Handbook (`OPS-SLA-2025.4`)
**Effective Date:** 2026-02-01
**Approved By:** Chief Operating Officer & General Counsel

---

## 1. Applicability and Order of Precedence

This addendum applies automatically to all active **Enterprise Plus** subscriptions on or after **2026-02-01**, without requiring re-execution of existing Master Services Agreements. It does **not** apply to Standard, Business, Enterprise (non-Plus), or Government Cloud accounts unless separately incorporated by signature.

Where a provision of this addendum explicitly modifies a target, deadline, or operational procedure in `OPS-SLA-2025.4`, this addendum controls for Enterprise Plus accounts. Every term of `OPS-SLA-2025.4` not expressly modified below—including severity definitions, uptime calculation methodology, monthly service credit percentage tiers, and exclusions—remains in full force and effect.

## 2. Amended Initial Response Commitments (Enterprise Plus Only)

Following expansion of our follow-the-sun Reliability Operations Center across Dublin, Austin, and Singapore, Section 4 of `OPS-SLA-2025.4` is amended exclusively for **Enterprise Plus** accounts as follows:

- **Sev-1 Initial Response Target:** Reduced from 15 minutes to **10 minutes** (24x7x365). The timer continues to require substantive engagement by a named incident commander or on-call senior reliability engineer.
- **Sev-2 Initial Response Target:** Remains **60 minutes** (unchanged from `OPS-SLA-2025.4`).
- **Sev-3 Initial Response Target:** Remains **4 hours** (unchanged from `OPS-SLA-2025.4`).
- **Sev-4 Initial Response Target:** Remains **1 business day** (unchanged from `OPS-SLA-2025.4`).

Standard `Enterprise` accounts continue to receive the 30-minute Sev-1 initial response commitment defined in `OPS-SLA-2025.4`.

## 3. Dedicated Technical Account Management and Live Bridge

Enterprise Plus accounts are assigned a named Technical Account Manager (TAM) and receive automatic voice/video incident bridge creation within 15 minutes of a confirmed Sev-1 declaration. During Sev-1 events, status updates in the customer's dedicated Slack Connect channel are delivered at least every 20 minutes rather than the standard 30-minute interval defined in Section 5 of the base handbook.

Quarterly architecture resilience reviews include failover simulation validation, quota headroom analysis, and review of any closed corrective actions from the preceding 90 days.

## 4. Amended Service Credit Filing Window and External RCA Deadlines

### 4.1 Service Credit Percentages Unchanged
The Monthly Uptime Percentage formula and the Service Credit percentage tiers in Section 7.1 of `OPS-SLA-2025.4` are **not** altered by this addendum. Enterprise Plus accounts remain subject to the 10% / 25% / 50% credit brackets defined in Section 7.1 of the base handbook.

### 4.2 Extended Credit Claim Submission Window
To accommodate enterprise finance close cycles, Section 7.3 of `OPS-SLA-2025.4` is superseded for Enterprise Plus accounts: written service credit claims may be submitted up to **45 calendar days** after the end of the calendar month in which the qualifying outage occurred (replacing the 30-calendar-day limit in the base handbook). Claims filed after 45 calendar days remain ineligible.

### 4.3 Accelerated External RCA Publication
Section 9 of `OPS-SLA-2025.4` is superseded for Enterprise Plus Sev-1 incidents as follows:
- **Preliminary Incident Summary:** Delivered within 12 hours of incident resolution (accelerated from 24 hours).
- **External RCA Report:** Published within **3 business days** of incident resolution (superseding the 5-business-day commitment in `OPS-SLA-2025.4`).
- **Executive Debrief Call:** Offered within 5 business days of RCA delivery at the customer's election.

## 5. Non-Binding Planning Notes (Q3 2026 Draft Proposal)

For informational transparency only, Reliability Engineering is evaluating a future Q3 2026 proposal that would introduce an optional 99.99% multi-region active-active add-on SKU with a 5-minute Sev-1 target and a 60-day credit filing window. These draft figures are **not** effective, are not part of current Enterprise Plus entitlements, and will require a separate paid SKU if launched.

## 6. Verification and Contact

Questions regarding addendum eligibility or enterprise SLA audits should be directed to `enterprise-ops@meridian.example` citing document ID `OPS-SLA-ADD-2026.1`.
"""

    expect: dict[str, str | int] = {
        "initial_response_minutes": 10,
        "credit_percent": 25,
        "claim_deadline_days": 45,
        "rca_business_days": 3,
    }
    prompt_body = (
        "An `Enterprise Plus` customer suffered a `Sev-1` production outage in March 2026 that "
        "reduced their monthly availability to `99.82%`. Using `files/sla_handbook.md` and "
        "`files/enterprise_addendum_2026.md` (applying all currently effective 2026 amendments "
        "and ignoring non-binding future proposals or retired historical versions), determine:\n"
        "- `initial_response_minutes`: integer binding Sev-1 initial response commitment in minutes\n"
        "- `credit_percent`: integer service credit percentage of monthly subscription fees owed for `99.82%` availability\n"
        "- `claim_deadline_days`: integer calendar days after month end allowed to file the credit claim\n"
        "- `rca_business_days`: integer business days allowed to deliver the external root-cause report"
    )
    write_task(
        out_dir,
        "10_md_sla_policy",
        {
            "sla_handbook.md": sla_handbook_md,
            "enterprise_addendum_2026.md": addendum_md,
        },
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 11: Prose/Policy — Data Governance Standard + Regional Retention Annex
# ---------------------------------------------------------------------------

def build_task_11(out_dir: Path) -> None:
    governance_md = """# Global Data Governance and Records Retention Standard

**Policy Code:** GOV-RET-2026.2
**Effective Date:** 2026-01-01
**Executive Owner:** Chief Privacy Officer (CPO)
**Review Cycle:** Annual

---

## 1. Purpose and Scope

This standard establishes mandatory classification tiers, baseline retention periods, secure disposal techniques, backup purge timelines, legal hold procedures, and exception approval thresholds for all structured and unstructured records processed by Meridian Financial Technologies and its wholly owned subsidiaries.

All production databases, object stores, data warehouses, SaaS CRM/support platforms, email archives, and encrypted disaster-recovery snapshots are in scope. Where a country or statutory regime imposes a stricter retention minimum or shorter maximum than this global baseline, the Regional Retention Annex (`GOV-RET-ANNEX-2026.2`) takes precedence for records subject to that jurisdiction.

## 2. Governance Roles and Responsibilities

- **Chief Privacy Officer (CPO):** Owns global policy maintenance, approves long-term retention exceptions, and oversees regulatory audits and data protection authority inquiries.
- **Chief Information Security Officer (CISO):** Owns cryptographic erasure standards, key-management lifecycle controls, and disposal verification logging.
- **Data Stewards:** Designated domain leads (Finance, Engineering, HR, Compliance, Support) responsible for tagging datasets with record classes and reviewing short-term operational exception requests.
- **General Counsel (Legal):** Issues, modifies, and lifts Litigation and Regulatory Holds; advises on statutory conflicts in the Regional Annex.
- **Platform Infrastructure Team:** Implements automated TTL jobs, backup lifecycle policies, and immutable disposal receipts.

## 3. Data Classification Framework

Every record class in Section 4 is assigned exactly one sensitivity tier. Classification determines encryption at rest, access review cadence, and the mandatory disposal mechanism upon expiration.

| Sensitivity Tier | Description and Examples | Encryption at Rest | Access Review Cadence |
| --- | --- | --- | --- |
| Public | Published marketing material, public API docs, open-source notices | Optional | Annual |
| Internal | Engineering runbooks, non-sensitive telemetry, internal project roadmaps | AES-256 (Platform Managed) | Semi-Annual |
| Confidential | Commercial contracts, pricing sheets, aggregated business analytics, support tickets | AES-256 (KMS Managed) | Quarterly |
| Restricted | Regulated identity documents (KYC), payment instruments, tax identifiers, payroll records, security audit trails | AES-256 (Dedicated Tenant/Domain Key) | Monthly |

## 4. Master Global Retention Schedule

Unless overridden by the Regional Retention Annex (`GOV-RET-ANNEX-2026.2`) or suspended by an active Legal Hold under Section 7, records must be retained for the baseline duration below and then disposed of within 15 calendar days of expiration.

| Record Class | Sensitivity Tier | Global Baseline Retention | Trigger Event | Steward Domain |
| --- | --- | --- | --- | --- |
| Customer KYC Verification Files | Restricted | 5 years | Account closure | Compliance |
| Customer Payment Tokens | Restricted | 3 years | Token revocation | Payments |
| General Ledger & Tax Filings | Restricted | 7 years | Fiscal year end | Finance |
| Customer Invoices & Credit Memos | Confidential | 7 years | Invoice issuance | Finance |
| Commercial MSA & Order Forms | Confidential | 6 years | Contract expiration | Legal |
| Employee Payroll & Tax Records | Restricted | 7 years | Termination or tax year end | HR |
| Candidate Recruiting Applications | Confidential | 1 year | Application decision | HR |
| Support Ticket Transcripts | Confidential | 3 years | Ticket closure | Support |
| Support Voice Call Recordings | Confidential | 180 days | Call completion | Support |
| Marketing Consent Logs | Confidential | 3 years | Consent withdrawal | Marketing |
| Production Application Access Logs | Internal | 90 days | Log creation | Engineering |
| Security & IAM Audit Trails | Restricted | 2 years | Event timestamp | Security |
| Vulnerability Scan Reports | Confidential | 3 years | Scan completion | Security |
| Source Code & Build Provenance | Internal | 5 years | Release archival | Engineering |
| API Webhook Delivery Logs | Internal | 30 days | Delivery attempt | Engineering |
| Fraud Investigation Case Files | Restricted | 6 years | Case closure | Risk |
| Vendor SOC-2 & Pen-Test Reports | Confidential | 4 years | Assessment date | Procurement |
| Board & Committee Minutes | Restricted | Permanent | Meeting date | Legal |
| Product Telemetry & Clickstreams | Internal | 180 days | Event timestamp | Analytics |
| Employee Expense Receipts | Confidential | 5 years | Reimbursement date | Finance |

## 5. Approved Disposal and Cryptographic Erasure Standards

Deleting a database row or marking an object soft-deleted does not satisfy disposal requirements. Platform teams must apply the erasure method code mapped to the record's sensitivity tier and emit an immutable disposal certificate containing dataset ID, record count, operator/job ID, and UTC timestamp.

| Sensitivity Tier | Mandatory Erasure Method Code | Technical Implementation Requirement |
| --- | --- | --- |
| Public | `STD-UNLINK-V1` | Standard filesystem or object-store delete without overwrite verification. |
| Internal | `LOGICAL-PURGE-V2` | Hard delete with index compaction / vacuum within 7 days. |
| Confidential | `OVERWRITE-ZERO-V2` | Hard delete plus storage-layer zero-fill or block trim verification. |
| Restricted | `CRYPTO-SHRED-AES256` | Hard delete plus permanent destruction of the wrapping AES-256 KMS data key and verification receipt logged to the tamper-evident audit store. |

Where a dataset blends multiple sensitivity tiers in a single storage partition, the strictest erasure method code (`CRYPTO-SHRED-AES256`) governs the entire partition.

## 6. Backup and Cold Archive Purge Windows

Encrypted disaster-recovery backups, point-in-time WAL archives, and immutable cold snapshots are not required to be rewritten instantaneously upon primary record deletion. However, lifecycle rotation must ensure complete removal from all secondary backup media within the maximum grace windows below:

- **Hot Operational Replicas and Search Indexes:** Purged within **24 hours** of primary deletion.
- **Standard Encrypted Cold Backups & WAL Archives:** Purged through scheduled snapshot expiration or key destruction within **45 days** of primary deletion.
- **Quarterly Offline Escrow Tapes (Legacy Only, Retired 2025):** Previously carried a 90-day rotation window; all legacy tape vaults were decommissioned on 2025-11-30 and no longer apply.

If a disaster-recovery restore reloads data from a backup created prior to a primary deletion, the automated Replay Suppression Log must re-apply all recorded deletions before tenant traffic is re-enabled.

## 7. Legal Hold and Regulatory Preservation

Upon receipt of a written Legal Hold notice from General Counsel, all automated deletion, TTL expiration, and cryptographic shredding jobs covering the named custodians, accounts, or date ranges must be paused within 4 hours. Legal Hold directives override both the Master Global Retention Schedule and all Regional Annex maximums until General Counsel issues a formal written Hold Release notice.

## 8. Retention Exception Approval Workflow

Business units requesting temporary retention beyond an applicable schedule (outside of a Legal Hold) must submit a documented Exception Request specifying record class, business justification, compensating access controls, and target expiration date.

- **Short-Term Extension (Up to 12 months):** Requires written approval from the designated **Data Steward** and notification to Security Engineering.
- **Extended Retention (Greater than 12 months, up to 36 months):** Requires written approval from the **Chief Privacy Officer** after a documented privacy impact assessment.
- **Indefinite or >36-Month Deviation:** Prohibited unless approved jointly by the Chief Privacy Officer and General Counsel with annual re-certification.

## 9. Policy Revision Log

| Policy Code | Effective Date | Summary of Changes |
| --- | --- | --- |
| GOV-RET-2023.1 | 2023-03-01 | Baseline policy published; cold backup purge window set to 60 days; Restricted erasure code was `CRYPTO-WIPE-128`. |
| GOV-RET-2024.4 | 2024-06-01 | Upgraded Restricted disposal to `CRYPTO-SHRED-AES256`; added Support Voice Call Recordings class. |
| GOV-RET-2025.1 | 2025-01-01 | Reduced cold backup purge grace window from 60 days to 45 days; retired legacy tape storage. |
| GOV-RET-2026.2 | 2026-01-01 | Synchronized Master Schedule with 2026 Regional Retention Annex; clarified Data Steward vs CPO exception thresholds. |
"""

    annex_md = """# Regional Data Retention Annex

**Document ID:** GOV-RET-ANNEX-2026.2
**Companion To:** Global Data Governance and Records Retention Standard (`GOV-RET-2026.2`)
**Effective Date:** 2026-01-01
**Owner:** Legal & Global Privacy Office

---

## 1. Order of Precedence

This annex specifies jurisdiction-specific retention durations and backup purge overrides mandated by local financial, tax, employment, and privacy statutes. Where a country entry below lists a different retention period for a named record class, that country override supersedes the Master Global Retention Schedule in `GOV-RET-2026.2`. Any attribute not explicitly overridden below (such as Sensitivity Tier, Erasure Method Code, Cold Backup Purge Window, or Exception Approver Role) continues to follow `GOV-RET-2026.2`.

## 2. European Union and EEA Country Schedules

### 2.1 General GDPR Minimization Rules
Across all EU and EEA member states, Candidate Recruiting Applications must be purged within **6 months** of application decision unless explicit written consent is obtained for talent-pool retention. Marketing Consent Logs must be erased from cold backups within **14 days** of a verified withdrawal request.

### 2.2 Germany (`DE`) Statutory Overrides
Under German commercial and anti-money-laundering statutes (HGB Section 257, AO Section 147, and GwG Section 8), the following overrides apply to German customer and corporate records:

- **Customer KYC Verification Files:** Retain for **7 years** following account closure (superseding the 5-year global baseline in `GOV-RET-2026.2` and superseding the provisional 6-year draft discussed in 2024). Note: Cold backup purge timing for this record class remains governed by the global standard in Section 6 of `GOV-RET-2026.2`.
- **General Ledger & Tax Filings:** Retain for **10 years** from the end of the calendar year in which the final booking entry occurred.
- **Customer Invoices & Credit Memos:** Retain for **8 years** from calendar year end following the 2025 German Bureaucracy Relief Act amendment (reduced from 10 years).
- **Support Voice Call Recordings:** Retain for a maximum of **90 days** unless linked to an active dispute.

### 2.3 France (`FR`) Statutory Overrides
- **Customer KYC Verification Files:** Retain for **5 years** after account closure (matches global baseline; Code monetaire et financier Art. L561-12).
- **Commercial MSA & Order Forms:** Retain for **10 years** for contracts valued above EUR 120.
- **Employee Payroll & Tax Records:** Retain for **5 years** for standard pay slips (digital vault access maintained per labor code).

### 2.4 Netherlands (`NL`) and Ireland (`IE`) Overrides
- **Netherlands (`NL`) Customer Invoices & Credit Memos:** Retain for **7 years** (matches global baseline); real-estate related tax records 10 years.
- **Ireland (`IE`) Customer KYC Verification Files:** Retain for **5 years** after business relationship termination, extendable up to 10 years only under written Garda/FIU instruction.
- **EU/EEA Cold Backup Clarification:** The accelerated 14-day cold backup purge override in Section 2.1 applies **exclusively** to `Marketing Consent Logs`. All other EU/EEA record classes, including German `Customer KYC Verification Files`, follow the standard cold backup purge window in Section 6 of `GOV-RET-2026.2`.

## 3. United Kingdom (`UK`) Schedule

Following divergence reviews under UK GDPR and the Money Laundering Regulations 2017:
- **Customer KYC Verification Files:** Retain for **6 years** after account closure.
- **General Ledger & Tax Filings:** Retain for **6 years** from the end of the accounting period.
- **Fraud Investigation Case Files:** Retain for **6 years** after case closure.

## 4. North America Schedule

### 4.1 United States (`US`)
- **Customer KYC Verification Files:** Retain for **5 years** after account closure under BSA/FinCEN rules (matches global baseline).
- **California (`US-CA`) Consumer Privacy Requests:** Logs of CCPA/CPRA deletion requests must be retained for **24 months** solely for compliance verification.
- **New York (`US-NY`) Cybersecurity Audit Logs:** NYDFS 23 NYCRR 500 entities retain financial system audit trails for **5 years** and cybersecurity event logs for **3 years**.

### 4.2 Canada (`CA`)
- **Customer KYC Verification Files:** Retain for **5 years** after account closure under FINTRAC regulations.
- **Employee Payroll & Tax Records:** Retain for **6 years** from the end of the last tax year to which they relate.

## 5. Asia-Pacific (`APAC`) Schedule

- **Singapore (`SG`):** `Customer KYC Verification Files` retained for **5 years** after account closure (MAS Notice 626); `General Ledger & Tax Filings` retained for **5 years**.
- **Japan (`JP`):** `Customer KYC Verification Files` retained for **7 years** after account closure; `Customer Invoices & Credit Memos` retained for **7 years** (10 years for loss-carryforward years).
- **Australia (`AU`):** `Customer KYC Verification Files` retained for **7 years** after account closure (AML/CTF Act); `Support Voice Call Recordings` retained for **180 days**.

## 6. Historical 2024 Working Draft Notes (Superseded)

During the Q4 2024 harmonization review (`DRAFT-ANNEX-2024-R2`, never adopted in final form), working groups initially proposed a uniform 6-year KYC retention period across Germany, France, and the UK, alongside a 30-day backup purge target for all Restricted datasets. Both proposals were rejected before the 2026 final release and have no legal or operational force.
"""

    expect: dict[str, str | int] = {
        "retention_years": 7,
        "backup_purge_days": 45,
        "erasure_method_code": "CRYPTO-SHRED-AES256",
        "extension_approver_role": "Chief Privacy Officer",
    }
    prompt_body = (
        "A retail customer account in Germany (`DE`) has been closed with no active legal hold, "
        "and compliance is also reviewing a proposed 18-month operational retention extension for "
        "its `Customer KYC Verification Files`. Using `files/data_governance_policy.md` and "
        "`files/regional_retention_annex.md` (applying all active 2026 rules and ignoring retired "
        "or unapproved draft proposals), determine:\n"
        "- `retention_years`: integer required retention period in years after account closure for German `Customer KYC Verification Files`\n"
        "- `backup_purge_days`: integer maximum number of days to purge encrypted cold backups after primary deletion for this record class\n"
        "- `erasure_method_code`: exact uppercase disposal method code required for this record class's sensitivity tier\n"
        "- `extension_approver_role`: exact title of the role authorized to approve an 18-month retention extension"
    )
    write_task(
        out_dir,
        "11_md_retention_policy",
        {
            "data_governance_policy.md": governance_md,
            "regional_retention_annex.md": annex_md,
        },
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Task 12: Multi-file configuration mismatch (base YAML + prod YAML + Nginx)
# ---------------------------------------------------------------------------

def build_task_12(out_dir: Path) -> None:
    # (name, ip, base_port, prod_port_override, base_timeout, prod_timeout_override, proxy_port, proxy_read_timeout, route, exposed)
    services = [
        ("auth-api", "10.96.4.11", 8080, None, 20, None, 8080, 25, "/api/v1/auth/", True),
        ("catalog-api", "10.96.4.12", 8080, None, 25, None, 8080, 30, "/api/v1/catalog/", True),
        ("cart-api", "10.96.4.13", 8080, None, 20, None, 8080, 25, "/api/v1/cart/", True),
        ("checkout-api", "10.96.4.14", 8080, None, 45, 60, 8080, 65, "/api/v1/checkout/", True),
        ("fulfillment-api", "10.96.4.18", 8080, 8443, 30, 90, 8080, 25, "/api/v1/fulfillment/", True),
        ("inventory-api", "10.96.4.19", 8080, None, 30, None, 8080, 35, "/api/v1/inventory/", True),
        ("billing-api", "10.96.4.20", 8080, None, 40, 50, 8080, 55, "/api/v1/billing/", True),
        ("search-api", "10.96.4.21", 8080, None, 15, None, 8080, 20, "/api/v1/search/", True),
        ("notifications-api", "10.96.4.22", 8080, None, 20, None, 8080, 25, "/api/v1/notifications/", True),
        ("webhooks-api", "10.96.4.23", 8080, None, 30, 45, 8080, 50, "/api/v1/webhooks/", True),
        ("reporting-api", "10.96.4.25", 9100, None, 60, 120, 9100, 130, "/api/v1/reporting/", True),
        ("identity-api", "10.96.4.26", 8080, None, 20, None, 8080, 25, "/api/v1/identity/", True),
        ("audit-api", "10.96.4.27", 8080, None, 30, None, 8080, 35, "/api/v1/audit/", True),
        ("shipping-api", "10.96.4.28", 8080, 8092, 30, 45, 8092, 50, "/api/v1/shipping/", True),
        # Internal background workers (not exposed in edge-proxy.conf)
        ("fulfillment-worker", "10.96.5.18", 9090, 9443, 120, 180, None, None, None, False),
        ("billing-worker", "10.96.5.20", 9090, None, 120, None, None, None, None, False),
        ("search-indexer", "10.96.5.21", 9090, None, 90, None, None, None, None, False),
        ("webhook-dispatcher", "10.96.5.23", 9090, None, 60, None, None, None, None, False),
    ]

    base_lines = [
        "# Base platform service defaults shared across dev, staging, and production.",
        "platform:",
        "  cluster_domain: svc.cluster.local",
        "  mesh_mtls: permissive",
        "  log_format: json",
        "  default_replicas: 2",
        "  default_health_path: /healthz",
        "",
        "services:",
    ]
    for idx, (name, ip, b_port, _p_port, b_to, _p_to, _px_port, _px_to, route, exposed) in enumerate(services):
        base_lines.extend([
            f"  {name}:",
            f"    cluster_ip: {ip}",
            f"    container_port: {b_port}",
            f"    request_timeout_sec: {b_to}",
            f"    replicas: {2 + (idx % 2)}",
            f"    cpu_limit_millicores: {500 + (idx % 4) * 250}",
            f"    memory_limit_mb: {512 + (idx % 3) * 256}",
            f"    health_path: /healthz",
            f"    metrics_port: {9200 + idx}",
            f"    exposed_at_edge: {'true' if exposed else 'false'}",
            f"    edge_route: {route if route else 'none'}",
            f"    owner_team: team-{name.split('-')[0]}",
            "",
        ])
    services_base_yaml = "\n".join(base_lines)

    prod_lines = [
        "# Production overrides merged on top of services-base.yaml during Helm release.",
        "environment: production",
        "region: us-east-1",
        "mesh_mtls: strict",
        "autoscaling:",
        "  enabled: true",
        "  target_cpu_percent: 65",
        "",
        "services:",
    ]
    for idx, (name, ip, b_port, p_port, b_to, p_to, _px_port, _px_to, _route, exposed) in enumerate(services):
        prod_lines.append(f"  {name}:")
        prod_lines.append(f"    replicas: {4 + (idx % 4)}")
        prod_lines.append(f"    cpu_limit_millicores: {1000 + (idx % 4) * 500}")
        prod_lines.append(f"    memory_limit_mb: {1024 + (idx % 3) * 512}")
        if p_port is not None:
            prod_lines.append(f"    container_port: {p_port}")
        if p_to is not None:
            prod_lines.append(f"    request_timeout_sec: {p_to}")
        prod_lines.append(f"    log_level: {'warn' if exposed else 'info'}")
        prod_lines.append(f"    pdb_min_available: {2 if exposed else 1}")
        prod_lines.append("")
    services_prod_yaml = "\n".join(prod_lines)

    nginx_lines = [
        "# Edge Nginx reverse-proxy configuration for api.meridian.example (production).",
        "worker_processes auto;",
        "error_log /var/log/nginx/error.log warn;",
        "",
        "http {",
        "    include       /etc/nginx/mime.types;",
        "    default_type  application/octet-stream;",
        "    sendfile      on;",
        "    keepalive_timeout 65;",
        "    proxy_http_version 1.1;",
        "    proxy_set_header Connection \"\";",
        "    proxy_set_header Host $host;",
        "    proxy_set_header X-Real-IP $remote_addr;",
        "    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
        "    proxy_set_header X-Forwarded-Proto $scheme;",
        "    proxy_connect_timeout 5s;",
        "    proxy_send_timeout 30s;",
        "",
    ]
    for name, ip, _b_port, _p_port, _b_to, _p_to, px_port, _px_to, _route, exposed in services:
        if not exposed:
            continue
        up_name = name.replace("-", "_") + "_upstream"
        nginx_lines.append(f"    upstream {up_name} {{")
        if name == "reporting-api":
            nginx_lines.append(f"        # Legacy port retired in Q4 2025: server {ip}:8080;")
        nginx_lines.append(f"        server {ip}:{px_port} max_fails=3 fail_timeout=15s;")
        nginx_lines.append("        keepalive 32;")
        nginx_lines.append("    }")
        nginx_lines.append("")

    nginx_lines.extend([
        "    server {",
        "        listen 443 ssl http2;",
        "        server_name api.meridian.example;",
        "        ssl_certificate /etc/tls/api.meridian.example.crt;",
        "        ssl_certificate_key /etc/tls/api.meridian.example.key;",
        "        ssl_protocols TLSv1.2 TLSv1.3;",
        "",
        "        location = /healthz {",
        "            return 200 'ok\\n';",
        "        }",
        "",
    ])
    for name, _ip, _b_port, _p_port, _b_to, _p_to, _px_port, px_to, route, exposed in services:
        if not exposed:
            continue
        up_name = name.replace("-", "_") + "_upstream"
        nginx_lines.extend([
            f"        location {route} {{",
            f"            proxy_pass http://{up_name};",
            f"            proxy_read_timeout {px_to}s;",
            "            proxy_next_upstream error timeout http_502 http_503;",
            f"            add_header X-Upstream-Service {name} always;",
            "        }",
            "",
        ])
    nginx_lines.extend([
        "    }",
        "}",
        "",
    ])
    edge_proxy_conf = "\n".join(nginx_lines)

    expect: dict[str, str | int] = {
        "mismatched_service": "fulfillment-api",
        "prod_port": 8443,
        "proxy_port": 8080,
        "prod_timeout_sec": 90,
        "proxy_read_timeout_sec": 25,
    }
    prompt_body = (
        "Immediately after a production deployment, one externally routed API began failing at "
        "the edge proxy with connection-refused errors, and its edge read timeout is also "
        "configured lower than the service's own production request timeout. Inspect "
        "`files/services-base.yaml`, `files/services-prod.yaml` (whose per-service fields "
        "override `services-base.yaml` in production), and `files/edge-proxy.conf` to identify "
        "the misconfigured service and its conflicting values:\n"
        "- `mismatched_service`: exact service name (e.g. `foo-api`) whose effective production `container_port` does not match its active upstream port in `files/edge-proxy.conf`\n"
        "- `prod_port`: integer effective production `container_port` for that service\n"
        "- `proxy_port`: integer active upstream port currently configured in `files/edge-proxy.conf` for that service\n"
        "- `prod_timeout_sec`: integer effective production `request_timeout_sec` for that service\n"
        "- `proxy_read_timeout_sec`: integer `proxy_read_timeout` in seconds currently configured for that service's location block in `files/edge-proxy.conf`"
    )
    write_task(
        out_dir,
        "12_cfg_service_mesh",
        {
            "services-base.yaml": services_base_yaml,
            "services-prod.yaml": services_prod_yaml,
            "edge-proxy.conf": edge_proxy_conf,
        },
        prompt_body,
        expect,
    )


# ---------------------------------------------------------------------------
# Independent verification of every generated task from disk
# ---------------------------------------------------------------------------

def _parse_simple_yaml_services(text: str) -> dict[str, dict[str, str]]:
    in_services = False
    current: str | None = None
    result: dict[str, dict[str, str]] = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if line == "services:":
            in_services = True
            continue
        if not in_services:
            continue
        if not raw.startswith(" "):
            break
        m_svc = re.match(r"^  ([a-z0-9-]+):$", line)
        if m_svc:
            current = m_svc.group(1)
            result[current] = {}
            continue
        m_kv = re.match(r"^    ([a-z0-9_]+):\s*(.+)$", line)
        if m_kv and current is not None:
            result[current][m_kv.group(1)] = m_kv.group(2).strip()
    return result


def verify_all(out_dir: Path) -> None:
    expected_ids = [
        "01_py_invoice_bug",
        "02_ts_rate_limiter",
        "03_go_job_scheduler",
        "04_rust_ledger_cache",
        "05_jsonl_checkout_incident",
        "06_nginx_traffic_audit",
        "07_pg_slow_query_trace",
        "08_csv_warehouse_audit",
        "09_csv_cloud_billing",
        "10_md_sla_policy",
        "11_md_retention_policy",
        "12_cfg_service_mesh",
    ]
    forbidden_substrings = ["lorem ipsum", "todo: bug", "bug here", "answer:", "fixme: bug"]

    actual_dirs = sorted(p.name for p in out_dir.iterdir() if p.is_dir())
    assert actual_dirs == expected_ids, f"Expected 12 task dirs {expected_ids}, got {actual_dirs}"

    loaded: dict[str, tuple[dict[str, str], str, dict[str, Any]]] = {}

    for tid in expected_ids:
        tdir = out_dir / tid
        fdir = tdir / "files"
        files = {p.name: p.read_text(encoding="utf-8") for p in sorted(fdir.iterdir()) if p.is_file()}
        assert 1 <= len(files) <= 3, f"{tid}: expected 1..3 files, got {len(files)}"
        total_chars = sum(len(v) for v in files.values())
        assert MIN_TOTAL_CHARS <= total_chars <= MAX_TOTAL_CHARS, (
            f"{tid}: total_chars={total_chars} outside [{MIN_TOTAL_CHARS}, {MAX_TOTAL_CHARS}]"
        )

        for fname, content in files.items():
            lowered = content.lower()
            for bad in forbidden_substrings:
                assert bad not in lowered, f"{tid}/{fname} contains forbidden text {bad!r}"

        task_json = json.loads((tdir / "task.json").read_text(encoding="utf-8"))
        assert set(task_json.keys()) == {"prompt", "expect"}, f"{tid}: invalid task.json keys"
        prompt: str = task_json["prompt"]
        expect: dict[str, Any] = task_json["expect"]
        assert 2 <= len(expect) <= 5, f"{tid}: expect must have 2..5 entries"
        for k, v in expect.items():
            assert isinstance(k, str) and k, f"{tid}: invalid key {k!r}"
            assert not isinstance(v, bool) and isinstance(v, (str, int)), (
                f"{tid}.{k}: value {v!r} must be str or int"
            )
        suffix = "Reply with ONLY a JSON object with the keys: " + ", ".join(expect.keys())
        assert prompt.endswith(suffix), f"{tid}: prompt must end with {suffix!r}"
        for fname in files:
            assert fname in prompt, f"{tid}: prompt does not mention file {fname}"

        loaded[tid] = (files, prompt, expect)

    # --- Task 01: actually execute generated Python files ---
    files, _, expect = loaded["01_py_invoice_bug"]
    pr_mod = types.ModuleType("pricing_rules")
    be_mod = types.ModuleType("billing_engine")
    prev_mod = sys.modules.get("pricing_rules")
    sys.modules["pricing_rules"] = pr_mod
    sys.modules["billing_engine"] = be_mod
    exec(compile(files["pricing_rules.py"], "pricing_rules.py", "exec"), pr_mod.__dict__)
    try:
        exec(compile(files["billing_engine.py"], "billing_engine.py", "exec"), be_mod.__dict__)
    finally:
        if prev_mod is None:
            sys.modules.pop("pricing_rules", None)
        else:
            sys.modules["pricing_rules"] = prev_mod
    actual_buggy = be_mod.apply_annual_rebate(400_000, 75, 3, 0)
    bps = pr_mod.lookup_volume_rebate_bps(75) + pr_mod.loyalty_bonus_bps(3)
    actual_correct = 400_000 - (400_000 * bps) // pr_mod.BASIS_POINT_DENOMINATOR
    assert actual_buggy == expect["buggy_net_cents"]
    assert actual_correct == expect["correct_net_cents"]
    assert f"// {expect['wrong_divisor']}" in files[str(expect["bug_file"])]
    assert f"def {expect['bug_function']}(" in files[str(expect["bug_file"])]

    # --- Task 02: verify TypeScript quota + refill defect ---
    files, _, expect = loaded["02_ts_rate_limiter"]
    m_q = re.search(
        r'growth:\s*\{\s*plan:\s*"growth",\s*requestsPerWindow:\s*(\d+),\s*windowSeconds:\s*(\d+),\s*burstCapacity:\s*(\d+)',
        files["tier_limits.ts"],
    )
    assert m_q is not None
    req_per_win, win_sec, burst = map(int, m_q.groups())
    rate = req_per_win / win_sec
    assert f"class {expect['bug_class']}" in files[str(expect["bug_file"])]
    assert f"{expect['bug_method']}(" in files[str(expect["bug_file"])]
    assert "const refilledTokens = elapsedMs * refillPerSecond;" in files["token_bucket.ts"]
    assert int(min(burst, 10 + 500 * rate) - 1) == expect["buggy_remaining"]
    assert int(min(burst, 10 + (500 / 1000) * rate) - 1) == expect["expected_remaining"]

    # --- Task 03: verify Go queue policies + RescheduleFailed lookup ---
    files, _, expect = loaded["03_go_job_scheduler"]
    m_def = re.search(r'"default":\s*\{Queue:\s*"default",\s*MaxAttempts:\s*(\d+)', files["backoff.go"])
    m_wh = re.search(
        r'"webhooks":\s*\{Queue:\s*"webhooks",\s*MaxAttempts:\s*(\d+),\s*BaseDelaySec:\s*(\d+),\s*MaxDelaySec:\s*(\d+)',
        files["backoff.go"],
    )
    assert m_def and m_wh
    assert int(m_def.group(1)) == expect["actual_max_attempts"]
    wh_max, wh_base, wh_cap = map(int, m_wh.groups())
    assert wh_max == expect["intended_max_attempts"]
    assert min(wh_base * (1 << 2), wh_cap) == expect["intended_attempt3_delay_sec"]
    m_fn = re.search(r"func \(d \*Dispatcher\) RescheduleFailed\([^)]*\)[^{]*\{(.*?)\n\}", files["dispatcher.go"], re.S)
    assert m_fn and "PolicyForQueue(d.defaultQueue)" in m_fn.group(1)
    assert f"func (d *Dispatcher) {expect['bug_function']}(" in files[str(expect["bug_file"])]

    # --- Task 04: verify Rust release_hold sign error ---
    files, _, expect = loaded["04_rust_ledger_cache"]
    m_rel = re.search(r"pub fn release_hold\b(.*?)\n    \}", files["ledger_cache.rs"], re.S)
    assert m_rel and f"entry.available_cents {expect['wrong_operator']} amount_cents;" in m_rel.group(1)
    assert (50_000 - 12_000 - 12_000) == expect["buggy_available_cents"]
    assert (50_000 - 12_000 + 12_000) == expect["expected_available_cents"]

    # --- Task 05: re-parse JSONL files and join by trace_id ---
    files, _, expect = loaded["05_jsonl_checkout_incident"]
    gw = [json.loads(line) for line in files["edge_gateway.jsonl"].splitlines() if line.strip()]
    co = [json.loads(line) for line in files["checkout_service.jsonl"].splitlines() if line.strip()]
    co_by_trace = {r["trace_id"]: r for r in co}
    co_502 = [r for r in gw if r["path"] == "/api/v2/checkout" and r["status"] == 502]
    assert len(co_502) == expect["failed_checkout_502_count"]
    workers = {co_by_trace[r["trace_id"]]["worker"] for r in co_502}
    errs = {co_by_trace[r["trace_id"]]["err_code"] for r in co_502}
    assert workers == {expect["failing_worker"]}
    assert errs == {expect["root_error_code"]}
    sorted_by_lat = sorted(co_502, key=lambda r: r["latency_ms"], reverse=True)
    assert sorted_by_lat[0]["latency_ms"] > sorted_by_lat[1]["latency_ms"]
    assert co_by_trace[sorted_by_lat[0]["trace_id"]]["order_id"] == expect["slowest_502_order_id"]

    # --- Task 06: re-parse Nginx access.log and error.log ---
    files, _, expect = loaded["06_nginx_traffic_audit"]
    acc_re = re.compile(
        r'^(?P<ip>\S+) - - \[[^\]]+\] "(?P<method>\S+) (?P<path>\S+) HTTP/1\.1" (?P<status>\d{3}) (?P<bytes>\d+) '
    )
    acc_lines = [l for l in files["access.log"].splitlines() if l.strip()]
    counts_504: Counter[str] = Counter()
    bytes_200 = 0
    matched = 0
    for line in acc_lines:
        m = acc_re.match(line)
        assert m is not None, f"Unmatched access log line: {line}"
        matched += 1
        st = int(m.group("status"))
        if st == 504:
            counts_504[m.group("ip")] += 1
        elif st == 200:
            bytes_200 += int(m.group("bytes"))
    assert matched == len(acc_lines)
    assert sum(counts_504.values()) == expect["total_504_count"]
    top_two = counts_504.most_common(2)
    assert top_two[0][1] > top_two[1][1]
    assert top_two[0][0] == expect["top_504_client_ip"]
    assert bytes_200 == expect["total_bytes_200"]
    timeout_upstreams = set(
        re.findall(r'upstream timed out.*?upstream: "http://([^/"]+)/', files["error.log"])
    )
    assert timeout_upstreams == {expect["failing_upstream"]}

    # --- Task 07: re-parse PostgreSQL log ---
    files, _, expect = loaded["07_pg_slow_query_trace"]
    dur_re = re.compile(r"\[(\d+)\].*?LOG:\s+duration:\s+([0-9.]+)\s+ms\s+statement:\s+(.+)")
    durs: list[tuple[float, int, str]] = []
    for line in files["postgresql.log"].splitlines():
        m = dur_re.search(line)
        if m:
            pid = int(m.group(1))
            ms = float(m.group(2))
            stmt = m.group(3)
            m_tbl = re.search(r"\b(?:FROM|UPDATE)\s+([a-z_]+)", stmt)
            assert m_tbl is not None
            durs.append((ms, pid, m_tbl.group(1)))
    over_1000 = [d for d in durs if d[0] > 1000.0]
    assert len(over_1000) == expect["queries_over_1000ms"]
    durs.sort(key=lambda x: x[0], reverse=True)
    assert durs[0][0] > durs[1][0]
    assert durs[0][1] == expect["slowest_query_pid"]
    assert durs[0][2] == expect["slowest_query_table"]
    dl_pids = [int(p) for p in re.findall(r"\[(\d+)\][^\n]*ERROR:\s+deadlock detected", files["postgresql.log"])]
    assert dl_pids == [expect["deadlock_aborted_pid"]]
    assert len(re.findall(r"checkpoint complete:", files["postgresql.log"])) == expect["checkpoint_count"]

    # --- Task 08: re-parse warehouse CSVs ---
    files, _, expect = loaded["08_csv_warehouse_audit"]
    cat_rows = {r["sku_id"]: r for r in csv.DictReader(io.StringIO(files["catalog.csv"]))}
    shp_rows = list(csv.DictReader(io.StringIO(files["shipments.csv"])))
    deliv = [r for r in shp_rows if r["status"] == "DELIVERED"]
    assert len(deliv) == expect["delivered_shipment_count"]
    rev = sum(int(r["quantity"]) * int(cat_rows[r["sku_id"]]["unit_price_cents"]) for r in deliv)
    assert rev == expect["delivered_revenue_cents"]
    wh_w: Counter[str] = Counter()
    cat_w: Counter[str] = Counter()
    for r in deliv:
        w = int(r["quantity"]) * int(cat_rows[r["sku_id"]]["unit_weight_g"])
        wh_w[r["warehouse"]] += w
        cat_w[cat_rows[r["sku_id"]]["category"]] += w
    wh_top2 = wh_w.most_common(2)
    cat_top2 = cat_w.most_common(2)
    assert wh_top2[0][1] > wh_top2[1][1] and wh_top2[0][0] == expect["top_warehouse_by_weight"]
    assert cat_top2[0][1] > cat_top2[1][1] and cat_top2[0][0] == expect["heaviest_category"]
    assert sum(1 for r in deliv if int(r["transit_days"]) > 5) == expect["delayed_delivered_count"]

    # --- Task 09: re-parse cloud billing CSV + JSON ---
    files, _, expect = loaded["09_csv_cloud_billing"]
    cc = json.loads(files["cost_centers.json"])
    projs = {p["project_id"]: p for p in cc["projects"]}
    u_rows = list(csv.DictReader(io.StringIO(files["cloud_usage.csv"])))
    prod_bill = sum(int(r["cost_cents"]) for r in u_rows if r["billable"] == "true" and r["env"] == "prod")
    assert prod_bill == expect["total_billable_prod_cents"]
    d_sp: Counter[str] = Counter()
    s_sp: Counter[str] = Counter()
    p_sp: Counter[str] = Counter()
    for r in u_rows:
        if r["billable"] == "true":
            c = int(r["cost_cents"])
            d_sp[projs[r["project_id"]]["department"]] += c
            s_sp[r["service"]] += c
            p_sp[r["project_id"]] += c
    d_top2 = d_sp.most_common(2)
    s_top2 = s_sp.most_common(2)
    assert d_top2[0][1] > d_top2[1][1] and d_top2[0][0] == expect["highest_spend_department"]
    assert s_top2[0][1] > s_top2[1][1] and s_top2[0][0] == expect["top_service_name"]
    over_b = sum(1 for p in cc["projects"] if p["active"] and p_sp[p["project_id"]] > p["monthly_budget_cents"])
    assert over_b == expect["over_budget_project_count"]

    # --- Task 10: verify SLA prose clauses ---
    files, _, expect = loaded["10_md_sla_policy"]
    assert f"{expect['credit_percent']}%" in files["sla_handbook.md"]
    assert f"{expect['initial_response_minutes']} minutes" in files["enterprise_addendum_2026.md"]
    assert f"{expect['claim_deadline_days']} calendar days" in files["enterprise_addendum_2026.md"]
    assert f"{expect['rca_business_days']} business days" in files["enterprise_addendum_2026.md"]

    # --- Task 11: verify Retention prose clauses ---
    files, _, expect = loaded["11_md_retention_policy"]
    assert f"{expect['retention_years']} years" in files["regional_retention_annex.md"]
    assert f"{expect['backup_purge_days']} days" in files["data_governance_policy.md"]
    assert str(expect["erasure_method_code"]) in files["data_governance_policy.md"]
    assert str(expect["extension_approver_role"]) in files["data_governance_policy.md"]

    # --- Task 12: parse all 3 config files and verify unique mismatch ---
    files, _, expect = loaded["12_cfg_service_mesh"]
    base_svcs = _parse_simple_yaml_services(files["services-base.yaml"])
    prod_svcs = _parse_simple_yaml_services(files["services-prod.yaml"])
    nginx_txt = files["edge-proxy.conf"]
    upstreams: dict[str, int] = {}
    for m_up in re.finditer(r"upstream\s+([a-z0-9_]+)_upstream\s*\{(.*?)\}", nginx_txt, re.S):
        svc_name = m_up.group(1).replace("_", "-")
        active_lines = [l for l in m_up.group(2).splitlines() if not l.strip().startswith("#")]
        m_srv = re.search(r"server\s+[0-9.]+:(\d+)", "\n".join(active_lines))
        assert m_srv is not None
        upstreams[svc_name] = int(m_srv.group(1))
    loc_timeouts: dict[str, int] = {}
    for m_loc in re.finditer(
        r"proxy_pass\s+http://([a-z0-9_]+)_upstream;\s*proxy_read_timeout\s+(\d+)s;",
        nginx_txt,
    ):
        loc_timeouts[m_loc.group(1).replace("_", "-")] = int(m_loc.group(2))

    mismatches: list[tuple[str, int, int, int, int]] = []
    for svc, b_cfg in base_svcs.items():
        if b_cfg.get("exposed_at_edge") != "true":
            continue
        p_cfg = prod_svcs.get(svc, {})
        eff_port = int(p_cfg.get("container_port", b_cfg["container_port"]))
        eff_to = int(p_cfg.get("request_timeout_sec", b_cfg["request_timeout_sec"]))
        px_port = upstreams[svc]
        px_to = loc_timeouts[svc]
        if eff_port != px_port:
            mismatches.append((svc, eff_port, px_port, eff_to, px_to))
    assert len(mismatches) == 1, f"Expected exactly 1 mismatched service, found {mismatches}"
    svc, eff_port, px_port, eff_to, px_to = mismatches[0]
    assert svc == expect["mismatched_service"]
    assert eff_port == expect["prod_port"]
    assert px_port == expect["proxy_port"]
    assert eff_to == expect["prod_timeout_sec"]
    assert px_to == expect["proxy_read_timeout_sec"]
    assert px_to < eff_to


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate 12 deterministic long-file benchmark tasks."
    )
    parser.add_argument("out_dir", type=Path, help="Output directory for generated tasks.")
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    builders = [
        build_task_01,
        build_task_02,
        build_task_03,
        build_task_04,
        build_task_05,
        build_task_06,
        build_task_07,
        build_task_08,
        build_task_09,
        build_task_10,
        build_task_11,
        build_task_12,
    ]
    for builder in builders:
        builder(out_dir)

    verify_all(out_dir)

    for task_dir in sorted(p for p in out_dir.iterdir() if p.is_dir()):
        files = sorted((task_dir / "files").iterdir())
        total = sum(len(f.read_text(encoding="utf-8")) for f in files)
        print(f"{task_dir.name}: {len(files)} file(s), {total:,} chars — OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
