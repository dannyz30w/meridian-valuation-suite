"""Pure correlated Monte Carlo DCF simulation engine (stdlib only, deterministic seed)."""

from __future__ import annotations

import math
import random
import statistics

from valuation.domain.valuation import (
    DCFOutput,
    DriverContribution,
    EVBridge,
    HistogramBin,
    MonteCarloAssumptions,
    MonteCarloOutput,
)


def _clamp(val: float, low: float, high: float) -> float:
    return min(max(val, low), high)


def _percentile_sorted(sorted_vals: list[float], p: float) -> float:
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_vals[0]
    pos = (n - 1) * p
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    vx = sum((xs[i] - mx) ** 2 for i in range(n))
    vy = sum((ys[i] - my) ** 2 for i in range(n))
    denom = math.sqrt(vx * vy)
    if denom <= 1e-12:
        return 0.0
    return num / denom


def calibrate_default_mc_assumptions(dcf: DCFOutput) -> MonteCarloAssumptions:
    """Calibrate Monte Carlo defaults, scaling EBIT margin sigma proportionally for thin-margin issuers."""
    margins = [abs(m) for m in dcf.assumptions.ebit_margin]
    avg_margin = (sum(margins) / len(margins)) if margins else 0.15
    # ~12% relative EBIT margin volatility, bounded between 25 bps and 150 bps
    ebit_margin_std = round(min(0.015, max(0.0025, 0.12 * avg_margin)), 4)
    return MonteCarloAssumptions(ebit_margin_std=ebit_margin_std)


def run_monte_carlo(
    dcf: DCFOutput,
    ev_bridge: EVBridge,
    assumptions: MonteCarloAssumptions | None = None,
) -> MonteCarloOutput:
    """Run correlated Monte Carlo simulation over key DCF drivers."""
    mc = assumptions or MonteCarloAssumptions()
    rng = random.Random(mc.seed)

    base_a = dcf.assumptions
    base_rev = dcf.base_ltm_revenue
    base_nwc = dcf.base_ltm_nwc
    base_wacc = dcf.wacc.wacc
    base_g = base_a.terminal_growth_rate
    base_exit_mult = base_a.exit_ebitda_multiple
    mid_year = base_a.mid_year_convention
    net_debt = ev_bridge.net_debt
    shares = ev_bridge.diluted_shares_m
    mkt_price = ev_bridge.share_price

    periods = [(yr - 0.5) if mid_year else float(yr) for yr in range(1, 6)]
    rho_gm = mc.growth_margin_corr
    sqrt_gm = math.sqrt(max(0.0, 1.0 - rho_gm * rho_gm))
    rho_wg = mc.wacc_g_corr
    sqrt_wg = math.sqrt(max(0.0, 1.0 - rho_wg * rho_wg))

    prices: list[float] = []
    d_growth: list[float] = []
    d_margin: list[float] = []
    d_wacc: list[float] = []
    d_tg: list[float] = []
    d_em: list[float] = []

    for _ in range(mc.iterations):
        z_g = rng.gauss(0.0, 1.0)
        z_m_ind = rng.gauss(0.0, 1.0)
        z_m = rho_gm * z_g + sqrt_gm * z_m_ind

        z_w = rng.gauss(0.0, 1.0)
        z_tg_ind = rng.gauss(0.0, 1.0)
        z_tg = rho_wg * z_w + sqrt_wg * z_tg_ind

        z_em = rng.gauss(0.0, 1.0)

        g_shock = z_g * mc.revenue_growth_std
        m_shock = z_m * mc.ebit_margin_std
        wacc_i = _clamp(base_wacc + z_w * mc.wacc_std, 0.04, 0.22)
        tg_i = _clamp(base_g + z_tg * mc.terminal_g_std, -0.01, wacc_i - 0.0075)
        em_i = max(3.0, base_exit_mult + z_em * mc.exit_multiple_std)

        rev = base_rev
        prev_nwc = base_nwc
        pv_ufcf_sum = 0.0
        ufcf_5 = 0.0
        ebitda_5 = 0.0

        for idx in range(5):
            rg_t = _clamp(base_a.revenue_growth[idx] + g_shock, -0.35, 0.60)
            marg_t = _clamp(base_a.ebit_margin[idx] + m_shock, -0.20, 0.75)
            rev = rev * (1.0 + rg_t)
            ebit = rev * marg_t
            taxes = max(0.0, ebit * base_a.tax_rate)
            nopat = ebit - taxes
            da = rev * base_a.da_pct_rev
            capex = rev * base_a.capex_pct_rev
            nwc = rev * base_a.nwc_pct_rev
            d_nwc = nwc - prev_nwc
            ufcf = nopat + da - capex - d_nwc
            pv_ufcf_sum += ufcf / ((1.0 + wacc_i) ** periods[idx])
            prev_nwc = nwc
            if idx == 4:
                ufcf_5 = ufcf
                ebitda_5 = ebit + da

        df_pgm_tv = (1.0 + wacc_i) ** (4.5 if mid_year else 5.0)
        df_exit_tv = (1.0 + wacc_i) ** 5.0
        tv_pgm = (ufcf_5 * (1.0 + tg_i)) / (wacc_i - tg_i)
        ev_pgm = pv_ufcf_sum + tv_pgm / df_pgm_tv
        px_pgm = max(0.0, (ev_pgm - net_debt) / shares)

        tv_exit = ebitda_5 * em_i
        ev_exit = pv_ufcf_sum + tv_exit / df_exit_tv
        px_exit = max(0.0, (ev_exit - net_debt) / shares)

        if mc.valuation_basis == "perpetuity_growth":
            px = px_pgm
        elif mc.valuation_basis == "exit_multiple":
            px = px_exit
        else:
            px = 0.5 * (px_pgm + px_exit)
        px = max(0.0, px)

        if math.isfinite(px):
            prices.append(px)
            d_growth.append(g_shock)
            d_margin.append(m_shock)
            d_wacc.append(wacc_i)
            d_tg.append(tg_i)
            d_em.append(em_i)

    s_prices = sorted(prices)
    n = len(s_prices)
    mean_v = statistics.mean(s_prices)
    std_v = statistics.pstdev(s_prices) if n > 1 else 0.0

    p5 = _percentile_sorted(s_prices, 0.05)
    p10 = _percentile_sorted(s_prices, 0.10)
    p25 = _percentile_sorted(s_prices, 0.25)
    p50 = _percentile_sorted(s_prices, 0.50)
    p75 = _percentile_sorted(s_prices, 0.75)
    p90 = _percentile_sorted(s_prices, 0.90)
    p95 = _percentile_sorted(s_prices, 0.95)

    tail_n = max(1, int(math.floor(n * 0.05)))
    cvar_5 = sum(s_prices[:tail_n]) / tail_n

    prob_above = sum(1 for x in s_prices if x > mkt_price) / n
    prob_up20 = sum(1 for x in s_prices if x >= mkt_price * 1.20) / n
    prob_dn20 = sum(1 for x in s_prices if x <= mkt_price * 0.80) / n

    # 25-bin histogram covering P1..P99 (clamping extreme outliers into end bins so chart stays crisp)
    num_bins = 25
    lo_edge = _percentile_sorted(s_prices, 0.01)
    hi_edge = _percentile_sorted(s_prices, 0.99)
    if hi_edge - lo_edge <= 1e-6:
        lo_edge = max(0.0, s_prices[0] - 1.0)
        hi_edge = s_prices[-1] + 1.0
    width = (hi_edge - lo_edge) / num_bins
    counts = [0] * num_bins
    for x in s_prices:
        if x <= lo_edge:
            idx = 0
        elif x >= hi_edge:
            idx = num_bins - 1
        else:
            idx = min(num_bins - 1, int((x - lo_edge) / width))
        counts[idx] += 1

    histogram: list[HistogramBin] = []
    for i in range(num_bins):
        bs = lo_edge + i * width
        be = bs + width
        bm = 0.5 * (bs + be)
        histogram.append(
            HistogramBin(
                bin_start=bs,
                bin_end=be,
                bin_mid=bm,
                count=counts[i],
                frequency=counts[i] / n,
                is_above_market=bm >= mkt_price,
            )
        )

    # Driver correlation & normalized variance attribution
    raw_drivers = [
        ("Revenue Growth", _pearson(d_growth, prices)),
        ("EBIT Margin", _pearson(d_margin, prices)),
        ("WACC", _pearson(d_wacc, prices)),
        ("Terminal Growth (g)", _pearson(d_tg, prices)),
        ("Exit EV/EBITDA Multiple", _pearson(d_em, prices)),
    ]
    r2_sum = sum(r * r for _, r in raw_drivers)
    drivers = [
        DriverContribution(
            driver=name,
            correlation=r,
            variance_share=(r * r / r2_sum) if r2_sum > 1e-12 else 0.0,
        )
        for name, r in sorted(raw_drivers, key=lambda kv: abs(kv[1]), reverse=True)
    ]

    return MonteCarloOutput(
        assumptions=mc,
        current_share_price=mkt_price,
        valid_iterations=n,
        mean=mean_v,
        std_dev=std_v,
        min_val=s_prices[0],
        p5=p5,
        p10=p10,
        p25=p25,
        p50_median=p50,
        p75=p75,
        p90=p90,
        p95=p95,
        max_val=s_prices[-1],
        prob_above_market=prob_above,
        prob_upside_20pct=prob_up20,
        prob_downside_20pct=prob_dn20,
        var_5pct_price=p5,
        cvar_5pct_price=cvar_5,
        histogram=histogram,
        driver_contributions=drivers,
    )
