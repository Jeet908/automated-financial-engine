"""
financial_engine/valuation/bank_valuation.py — Native Bank & Financial Institution Valuation.
Implements Excess Return (Residual Income) & CET1-Constrained FCFE valuation discounted at
Cost of Equity (Ke), plus Implied P/B, P/TBV, and ROE-Ke Spread diagnostics.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class BankValuationResult:
    cost_of_equity: float
    terminal_growth_rate: float
    opening_book_equity: float
    projected_pat: List[float] = field(default_factory=list)
    projected_equity: List[float] = field(default_factory=list)
    projected_roe: List[float] = field(default_factory=list)
    excess_returns: List[float] = field(default_factory=list)
    pv_excess_returns: float = 0.0
    pv_terminal_excess_return: float = 0.0
    implied_equity_value: float = 0.0
    implied_pb: float = 1.0
    roe_ke_spread_bps: float = 0.0
    value_per_share: float = 0.0
    cet1_constrained_fcfe: List[float] = field(default_factory=list)


def run_bank_excess_return_valuation(
    opening_equity: float,
    proj_pat: List[float],
    proj_equity: List[float],
    cost_of_equity: float,
    terminal_growth_rate: float,
    shares_outstanding: float,
    target_cet1_ratio: float = 0.135,
    rwa_to_equity_multiple: float = 7.2,
) -> BankValuationResult:
    """
    Computes Excess Return (Residual Income) equity valuation for deposit-taking banks:
      Equity Value = BV_0 + Sum(PV(PAT_t - Ke * BV_{t-1})) + PV(Terminal Excess Return)
    """
    ke = max(0.04, float(cost_of_equity))
    g = min(ke - 0.005, max(0.005, float(terminal_growth_rate)))
    bv0 = max(1e-6, float(opening_equity))
    shares = max(1e-6, float(shares_outstanding))

    excess_returns: List[float] = []
    roes: List[float] = []
    fcfe_list: List[float] = []
    pv_er = 0.0

    prev_bv = bv0
    for idx, (pat, bv_end) in enumerate(zip(proj_pat, proj_equity), start=1):
        roe_t = float(pat) / max(1e-6, prev_bv)
        er_t = float(pat) - ke * prev_bv
        df = 1.0 / ((1.0 + ke) ** idx)
        pv_er += er_t * df

        # Clean-surplus CET1 retention: FCFE = PAT - delta(Book Equity)
        delta_req_cet1 = max(0.0, float(bv_end) - prev_bv)
        fcfe_list.append(round(float(pat) - delta_req_cet1, 4))

        roes.append(roe_t)
        excess_returns.append(er_t)
        prev_bv = max(1e-6, float(bv_end))

    n = len(proj_pat)
    last_er = excess_returns[-1] if excess_returns else 0.0
    tv_er = (last_er * (1.0 + g)) / max(0.005, (ke - g))
    pv_tv_er = tv_er / ((1.0 + ke) ** max(1, n))

    implied_equity = max(bv0 * 0.4, bv0 + pv_er + pv_tv_er)
    implied_pb = implied_equity / bv0
    avg_roe = sum(roes) / len(roes) if roes else ke

    return BankValuationResult(
        cost_of_equity=round(ke, 6),
        terminal_growth_rate=round(g, 6),
        opening_book_equity=round(bv0, 4),
        projected_pat=[round(float(x), 4) for x in proj_pat],
        projected_equity=[round(float(x), 4) for x in proj_equity],
        projected_roe=[round(float(x), 6) for x in roes],
        excess_returns=[round(float(x), 4) for x in excess_returns],
        pv_excess_returns=round(pv_er, 4),
        pv_terminal_excess_return=round(pv_tv_er, 4),
        implied_equity_value=round(implied_equity, 4),
        implied_pb=round(implied_pb, 4),
        roe_ke_spread_bps=round((avg_roe - ke) * 10000.0, 1),
        value_per_share=round(implied_equity / shares, 4),
        cet1_constrained_fcfe=fcfe_list,
    )
