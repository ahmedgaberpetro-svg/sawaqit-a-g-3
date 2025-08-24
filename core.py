# -*- coding: utf-8 -*-
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple, Dict
import pandas as pd, math, random

STEP_UNITS = 10
BOUNDS_MIN_FACTOR = 0.5
BOUNDS_MAX_FACTOR = 1.7

@dataclass
class Inputs:
    start_date: pd.Timestamp
    end_date: pd.Timestamp
    B2_STOT: float
    C2_SPREV: float
    D2_SCUR: float
    E2_START_BAL: float

    B3_ETOT: float
    C3_EPREV: float
    D3_ECUR: float
    E3_END_BAL: float

    topup1_net: float
    topup2_net: float

    p1: float
    p2: float
    p3: float
    stamp: float
    monthly_fee: float
    zero_tail: int

def tiers_from_p1(p1: float) -> Tuple[float, float]:
    p1r = round(p1, 2)
    mapping = {
        2.35: (3.1, 3.6),
        2.50: (3.25, 3.75),
        2.60: (3.35, 4.00),
        3.00: (4.00, 5.00),
        4.00: (5.00, 7.00),
    }
    if p1r in mapping:
        return mapping[p1r]
    return (p1 + 0.75, p1 + 1.25)

def price_no_fee(q: float, p1: float, p2: float, p3: float, stamp: float) -> float:
    t1, t2, t3 = p1 + stamp, p2 + stamp, p3 + stamp
    if q <= 30:
        return q * t1
    elif q <= 60:
        return 30 * t1 + (q - 30) * t2
    else:
        return 30 * t1 + 30 * t2 + (q - 60) * t3

def months_between(start_date: pd.Timestamp, end_date: pd.Timestamp) -> List[pd.Timestamp]:
    sMon = pd.Timestamp(year=start_date.year, month=start_date.month, day=1)
    eMon = pd.Timestamp(year=end_date.year, month=end_date.month, day=1)
    ePrev = eMon - pd.offsets.MonthBegin(1)
    total = (ePrev.year - sMon.year) * 12 + (ePrev.month - sMon.month) + 1
    total = max(1, total)
    out = []
    cur = sMon
    for _ in range(total):
        out.append(cur)
        cur = cur + pd.offsets.MonthBegin(1)
    return out

def to_units(q: float) -> int: return int(round(q * STEP_UNITS))
def from_units(u: int) -> float: return u / STEP_UNITS

@dataclass
class DistributionResult:
    df: pd.DataFrame
    q_target: float
    v_target: float
    sums: Dict[str, float]

def distribute(inp: Inputs, seed: float | None = None) -> DistributionResult:
    if seed is not None:
        random.seed(seed)

    p2_calc, p3_calc = tiers_from_p1(inp.p1)
    p2 = inp.p2 if inp.p2 > 0 else p2_calc
    p3 = inp.p3 if inp.p3 > 0 else p3_calc

    F6 = round(inp.E2_START_BAL + inp.topup1_net + inp.topup2_net, 3)
    F10 = price_no_fee(inp.D2_SCUR, inp.p1, p2, p3, inp.stamp)
    F11 = price_no_fee(inp.D3_ECUR, inp.p1, p2, p3, inp.stamp)

    q_target = max(0.0, round(inp.B3_ETOT - inp.D3_ECUR - inp.B2_STOT + inp.D2_SCUR, 1))
    v_target = max(0.0, round((F6 + F10) - (inp.E3_END_BAL + F11), 3))

    months = months_between(inp.start_date, inp.end_date)
    m = len(months)

    d2, c3 = inp.D2_SCUR, inp.C3_EPREV
    minU, maxU, fixed, qU = [0]*m, [0]*m, [False]*m, [0]*m
    for i in range(m):
        if i == 0:
            mn = max(d2, c3*BOUNDS_MIN_FACTOR); mx = max(mn, c3*BOUNDS_MAX_FACTOR)
        elif i == m-1:
            mn = c3; mx = c3; fixed[i] = True; qU[i] = to_units(c3)
        else:
            mn = c3*BOUNDS_MIN_FACTOR; mx = max(mn, c3*BOUNDS_MAX_FACTOR)
        mn = max(0.0, mn)
        minU[i] = to_units(mn); maxU[i] = to_units(mx)

    zero_tail = max(0, min(inp.zero_tail, m-1))
    if zero_tail > 0:
        for i in range(m - zero_tail - 1, m - 1):
            minU[i] = maxU[i] = qU[i] = 0
            fixed[i] = True

    totalU = to_units(q_target)
    smin = sum(minU)
    if smin > totalU and smin > 0:
        scale = totalU / smin
        for i in range(m):
            if not fixed[i]:
                minU[i] = int(math.floor(minU[i]*scale))
                if minU[i] > maxU[i]: minU[i] = maxU[i]

    # start at mins then distribute by capacity weights with randomness
    qU = minU[:]
    caps = [max(0, maxU[i]-qU[i]) for i in range(m)]
    left = totalU - sum(qU)
    if left > 0:
        weights = [c*(1.0 + 0.1*math.cos(i*math.pi/3.0))*(0.9 + 0.2*random.random()) for i,c in enumerate(caps)]
        s = sum(weights)
        if s > 0:
            alloc = [int(math.floor(left*(w/s))) for w in weights]
            for i in range(m):
                qU[i] = min(maxU[i], qU[i] + alloc[i])
            rem = totalU - sum(qU); j = 0
            while rem > 0 and j < 200000:
                idx = random.randrange(m)
                if not fixed[idx] and qU[idx] < maxU[idx]:
                    qU[idx] += 1; rem -= 1
                j += 1

    def price_tbl(u: int) -> int:
        return int(round(price_no_fee(from_units(u), inp.p1, p2, p3, inp.stamp)*1000))

    v_no_fee_m = [price_tbl(u) for u in qU]

    fee_m = int(round(inp.monthly_fee*1000))
    target_total_m = int(round(v_target*1000))
    target_no_fee_m = max(0, target_total_m - fee_m*m)

    # Simple random hill-climb
    for _ in range(4000):
        cur = sum(v_no_fee_m)
        need = target_no_fee_m - cur
        if need == 0: break
        i, j = random.randrange(m), random.randrange(m)
        if i != j and qU[i]+1 <= maxU[i] and qU[j]-1 >= minU[j]:
            before = v_no_fee_m[i] + v_no_fee_m[j]
            after = price_tbl(qU[i]+1) + price_tbl(qU[j]-1)
            if abs(need-(after-before)) < abs(need):
                qU[i]+=1; qU[j]-=1
                v_no_fee_m[i]=price_tbl(qU[i]); v_no_fee_m[j]=price_tbl(qU[j])

    v_disp_m = [v_no_fee_m[i] + fee_m for i in range(m)]
    sM = sum(v_disp_m); diff = target_total_m - sM
    k = m-1
    while diff != 0 and m>0:
        v_disp_m[k] += 1 if diff>0 else -1
        diff += -1 if diff>0 else 1
        k = (k-1) % m

    quantities = [from_units(u) for u in qU]
    value_no_fee = [round(v/1000.0, 3) for v in v_no_fee_m]
    monthly_fees = [round(inp.monthly_fee, 3) for _ in range(m)]
    values = [round(v/1000.0, 3) for v in v_disp_m]

    df = pd.DataFrame({
        "مسلسل": list(range(1, m+1)),
        "الشهر": [pd.Timestamp(x).strftime("%m/%Y") for x in months],
        "(م3) الكمية": [round(q, 1) for q in quantities],
        "(ج) قيمة+دمغة بدون رسوم": value_no_fee,
        "(ج) الرسوم الشهرية": monthly_fees,
        "(ج) القيمة النهائية": values,
    })

    sums = {
        "q_target": q_target, "q_sum": round(sum(quantities), 1),
        "v_target": v_target, "v_sum": round(sum(values), 3),
        "v_sum_no_fee": round(sum(value_no_fee), 3),
        "v_sum_fees": round(sum(monthly_fees), 3),
    }
    return DistributionResult(df, q_target, v_target, sums)
