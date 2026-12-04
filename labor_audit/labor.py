from config import THRESHOLD
import pandas as pd

# fields are common in labor and cost
def percent_of_quantity(estimated_quantity, jtd_quantity, unposted_quantity_excluded):
    """(JTD Qty (excluded) + Unposted) / Estimated Qty * 100"""
    if not estimated_quantity or estimated_quantity == 0:
        return 0
    return (jtd_quantity + unposted_quantity_excluded) / estimated_quantity * 100

# Common fields in labor and cost : estimated_hours, labor_percent_complete
def earned_hours(estimated_hours, labor_percent_complete):
    """Estimated Hours * Labor % Complete / 100"""
    if estimated_hours is None or labor_percent_complete is None:
        return 0
    return estimated_hours * labor_percent_complete / 100

# LABOR Only, uses local_earned_hours.
def actual_over_earned(jtd_hours, tc_hours_excluded, local_earned_hours):
    """JTD Hours (excluded) / Earned Hours"""
    if not local_earned_hours or local_earned_hours == 0:
        return 0
    return (jtd_hours + tc_hours_excluded) / local_earned_hours

# Common Fields: labor_percent_complete, estimated_hours, jtd_hours
def projected_hours_at_complete(labor_percent_complete, estimated_hours, jtd_hours, tc_hours_excluded, threshold=THRESHOLD):
    """Calculate Projected Hours At Complete for labor types.
    Uses total JTD hours = jtd_hours + tc_hours_excluded."""
    total_jtd_hours = jtd_hours + tc_hours_excluded
    if labor_percent_complete < threshold:
        return max(estimated_hours, total_jtd_hours)
    if labor_percent_complete == 0:
        return 0
    return total_jtd_hours / (labor_percent_complete / 100)

# Common Fields: local_earned_hours, estimated_hours, jtd_hours
def earned_hours_over_under(jtd_hours, tc_hours_excluded, earned_hours):
    """JTD Hours (excluded) - Earned Hours"""
    if jtd_hours is None or tc_hours_excluded is None or earned_hours is None:
        return 0
    return (jtd_hours + tc_hours_excluded) - earned_hours


# LABOR Only: local_projected_hours_at_complete, estimated_hours
def projected_hours_over_under(local_projected_hours_at_complete, estimated_hours):
    """Projected At Complete - Estimated Hours"""
    if local_projected_hours_at_complete is None or estimated_hours is None:
        return 0
    return local_projected_hours_at_complete - estimated_hours

# Common Fields : estimated_hours, jtd_hours, tc_hours_excluded
def percent_of_estimate(estimated_hours, jtd_hours, tc_hours_excluded):
    """(JTD Hours (excluded) + TC Hours) / Estimated Hours * 100"""
    if not estimated_hours or estimated_hours == 0:
        return 0
    return (jtd_hours + tc_hours_excluded) / estimated_hours * 100

# Common Fields
def jtd_production(estimated_quantity, estimated_hours, jtd_quantity, unposted_quantity_excluded, jtd_hours, tc_hours_excluded):
    """
    If Est Qty > Est Hours:
        (JTD Qty (excluded) + Unposted) / (JTD Hours (excluded) + TC Hours)
    Else:
        (JTD Hours (excluded) + TC Hours) / (JTD Qty (excluded) + Unposted)
    """
    if estimated_quantity > estimated_hours:
        denom = jtd_hours + tc_hours_excluded
        if denom == 0:
            return 0
        return (jtd_quantity + unposted_quantity_excluded) / denom
    else:
        numer = jtd_hours + tc_hours_excluded
        denom = jtd_quantity + unposted_quantity_excluded
        if denom == 0:
            return 0
        return numer / denom

# Common Fields
def estimated_hours_remaining(estimated_hours, tc_hours_excluded, jtd_hours):
    """Estimated Hours - TC Hours - JTD Hours (excluded)"""
    if estimated_hours is None or tc_hours_excluded is None or jtd_hours is None:
        return 0
    return estimated_hours - tc_hours_excluded - jtd_hours

# Common Fields
def estimated_production(estimated_quantity, estimated_hours):
    """
    If Est Qty > Est Hours: Est Qty / Est Hours (guard 0)
    Else: Est Hours / Est Qty (guard 0)
    """
    if estimated_quantity > estimated_hours:
        if not estimated_hours or estimated_hours == 0:
            return 0
        return estimated_quantity / estimated_hours
    else:
        if not estimated_quantity or estimated_quantity == 0:
            return 0
        return estimated_hours / estimated_quantity

# Common Fields
def projected_hours_to_complete(local_projected_hours_at_complete,jtd_hours,tc_hours_excluded):
    """
    create logic for Projected_Hours_To_Complete = Projected_Hours_At_Complete - JTD_Total_Hours, and
    jtd_total_hours = jtd_hours_eff + tc_hours_eff
    """
    # jtd_total_hours = jtd_hours_eff + tc_hours_eff
    if local_projected_hours_at_complete is None or jtd_hours is None:
        return 0
    return local_projected_hours_at_complete - (jtd_hours + tc_hours_excluded)

# COST Only: estimated_hours, current_estimated_cost
def estimated_cost_per_hour(estimated_hours, current_estimated_cost):
    if not estimated_hours or estimated_hours == 0:
        return 0
    return current_estimated_cost / estimated_hours

# COST Only
def variance_cost_per_hour(projected_cost_jsf, current_estimated_cost):
    return projected_cost_jsf - current_estimated_cost

# COST Only
def local_percent_of_cost(jtd_actual_cost, current_estimated_cost):
    if pd.isna(current_estimated_cost) or current_estimated_cost == 0:
        return 0
    if pd.isna(jtd_actual_cost):
        return 0
    return (jtd_actual_cost / current_estimated_cost) * 100

# COST Only, JSON Mapping is happening
def actual_cost_per_hour(jtd_hours, jtd_actual_dollars, estimated_hours):
    """
    Calculate actual cost per hour:
    1. If jtd_hours == 0 OR jtd_actual_dollars == 0:
        - If estimated_hours != 0: use (jtd_actual_dollars / estimated_hours)
    2. Else (both non-zero):
        - If jtd_hours != 0: use (jtd_actual_dollars / jtd_hours)
    """
    if (jtd_hours == 0 or jtd_actual_dollars == 0):
        if estimated_hours != 0:
            return jtd_actual_dollars / estimated_hours
        else:
            return 0
    else:
        if jtd_hours != 0:
            return jtd_actual_dollars / jtd_hours
        else:
            return 0

# ___________New Changes [29 May 2026]_________________
def projected_to_complete(
    projected_hours_at_complete,
    jtd_hours,
    tc_hours_excluded
):
    """
    Projected_Hours_To_Complete =
        Projected_Hours_At_Complete - (JTD_Hours + TC_Hours_Excluded)
    """
    jtd_total_hours = jtd_hours + tc_hours_excluded
    return projected_hours_at_complete - jtd_total_hours

def jtd_production_new(
    estimated_quantity,
    estimated_hours,
    jtd_quantity_eff,
    unposted_quantity_eff,
    jtd_hours_eff,
    tc_hours_eff
):
    """
    Total_JTD_Hours = JTD_Hours + TC_Hours_Excluded
    Total_JTD_Quantity = JTD_Quantity + Unposted_Quantity_Excluded

    If Estimated_Quantity = 0:
        If Total_JTD_Quantity > Total_JTD_Hours:
            JTD_Production = Total_JTD_Quantity / Total_JTD_Hours
        Else:
            JTD_Production = Total_JTD_Hours / Total_JTD_Quantity

    Else If Estimated_Quantity > Estimated_Hours:
        JTD_Production = Total_JTD_Quantity / Total_JTD_Hours

    Else:
        JTD_Production = Total_JTD_Hours / Total_JTD_Quantity
    """

    total_jtd_hours = jtd_hours_eff + tc_hours_eff
    total_jtd_quantity = jtd_quantity_eff + unposted_quantity_eff

    # Estimated Quantity = 0
    if estimated_quantity == 0:

        if total_jtd_quantity > total_jtd_hours:
            if total_jtd_hours == 0:
                return 0
            return total_jtd_quantity / total_jtd_hours

        else:
            if total_jtd_quantity == 0:
                return 0
            return total_jtd_hours / total_jtd_quantity

    # Estimated Quantity > Estimated Hours
    elif estimated_quantity > estimated_hours:

        if total_jtd_hours == 0:
            return 0

        return total_jtd_quantity / total_jtd_hours

    # Estimated Quantity <= Estimated Hours
    else:

        if total_jtd_quantity == 0:
            return 0

        return total_jtd_hours / total_jtd_quantity

# COST Only
def erp_variance(projected_cost_erp, current_estimated_cost):
    """Projected Cost ERP - Current Estimated Cost (blank values count as 0)"""
    if pd.isna(projected_cost_erp):
        projected_cost_erp = 0
    if pd.isna(current_estimated_cost):
        current_estimated_cost = 0
    return projected_cost_erp - current_estimated_cost

# COST Only: Projected Cost JSF
LABOR_COST_TYPES = ("L",)


def _num(value):
    """Blank / NaN / non-numeric values count as 0."""
    number = pd.to_numeric(value, errors="coerce")
    return 0 if pd.isna(number) else number


def over_threshold(estimated_hours, jtd_hours, threshold):
    """Y if Est Hours = 0, or JTD Hours / Est Hours * 100 > threshold; else N."""
    estimated_hours, jtd_hours = _num(estimated_hours), _num(jtd_hours)
    if estimated_hours == 0:
        return "Y"
    return "Y" if jtd_hours / estimated_hours * 100 > threshold else "N"


def effective_rate(over, estimated_hours, jtd_hours, jtd_actual_cost, current_estimated_cost, default_rate):
    """
    Y and JTD Hours <> 0  -> JTD Cost / JTD Hours
    N and Est Hours <> 0  -> Est Cost / Est Hours
    otherwise (or if the result is 0) -> default rate
    """
    estimated_hours, jtd_hours = _num(estimated_hours), _num(jtd_hours)
    rate = default_rate
    if over == "Y" and jtd_hours != 0:
        rate = _num(jtd_actual_cost) / jtd_hours
    elif over == "N" and estimated_hours != 0:
        rate = _num(current_estimated_cost) / estimated_hours
    return default_rate if rate == 0 else rate


def projected_cost_jsf(cost_type, current_estimated_cost, jtd_actual_cost, committed_cost_excluded,
                       local_projected_hours_at_complete, local_effective_rate):
    """
    Labor cost type: Projected Hours At Complete * Effective Rate
    Other types: Est Cost >= 0 -> MAX(Est Cost, JTD Actual + Committed)
                 Est Cost <  0 -> MIN(Est Cost, JTD Actual + Committed)
    """
    if str(cost_type).strip().upper() in LABOR_COST_TYPES:
        return _num(local_projected_hours_at_complete) * _num(local_effective_rate)
    estimated = _num(current_estimated_cost)
    actual_plus_committed = _num(jtd_actual_cost) + _num(committed_cost_excluded)
    if estimated >= 0:
        return max(estimated, actual_plus_committed)
    return min(estimated, actual_plus_committed)


# COST Only
def percent_of_estimated_cost(jtd_actual_cost, committed_cost_excluded, tc_cost_excluded, current_estimated_cost):
    """
    If Estimated Cost = 0 -> 0
    Else (JTD Actual Cost + Committed Cost + TC Cost) / Estimated Cost   (a ratio, not x100)
    """
    estimated = _num(current_estimated_cost)
    if estimated == 0:
        return 0
    return (_num(jtd_actual_cost) + _num(committed_cost_excluded) + _num(tc_cost_excluded)) / estimated


# COST Only
def project_cost_over_under(local_projected_cost_jsf, current_estimated_cost):
    """Calculated Projected Cost JSF - Current Estimated Cost (blank values count as 0)"""
    return _num(local_projected_cost_jsf) - _num(current_estimated_cost)


# COST Only
def local_tc_cost_excluded(tc_hours_excluded, jtd_hours, jtd_actual_cost,
                           estimated_hours, current_estimated_cost, default_rate):
    """
    JTD Hours <> 0       -> TC Hours * (JTD Actual Cost / JTD Hours)
    Else Est Hours <> 0  -> TC Hours * (Est Cost / Est Hours)
    Else                 -> TC Hours * Default Hourly Cost
    """
    tc_hours, jtd_hours, estimated_hours = _num(tc_hours_excluded), _num(jtd_hours), _num(estimated_hours)
    if jtd_hours != 0:
        return tc_hours * (_num(jtd_actual_cost) / jtd_hours)
    if estimated_hours != 0:
        return tc_hours * (_num(current_estimated_cost) / estimated_hours)
    return tc_hours * default_rate


def labor_specs(threshold=THRESHOLD, default_rate=0):
    """
    threshold: project threshold for projected_hours_at_complete (defaults to config.THRESHOLD).
    default_rate: company cost_per_hour, used when no effective labor rate can be derived.
    """
    return {
        "local_percent_of_quantity": lambda r: percent_of_quantity(
            r["estimated_quantity"], r["jtd_quantity"], r["unposted_quantity_excluded"]
        ),

        "local_earned_hours": lambda r: earned_hours(
            r["estimated_hours"], r["labor_percent_complete"]
        ),

        "local_actual_over_earned": lambda r: actual_over_earned(
            r["jtd_hours"], r["tc_hours_excluded"], r["local_earned_hours"]
        ),

        "local_projected_hours_at_complete": lambda r: projected_hours_at_complete(
            r["labor_percent_complete"], r["estimated_hours"], r["jtd_hours"], r["tc_hours_excluded"],
            threshold
        ),

        "local_earned_hours_over_under": lambda r: earned_hours_over_under(
            r["jtd_hours"], r["tc_hours_excluded"], r["earned_hours"]
        ),

        "local_projected_hours_over_under": lambda r: projected_hours_over_under(
            r["local_projected_hours_at_complete"], r["estimated_hours"]
        ),

        "local_percent_of_estimate": lambda r: percent_of_estimate(
            r["estimated_hours"], r["jtd_hours"], r["tc_hours_excluded"]
        ),

        "local_jtd_production": lambda r: jtd_production(
            r["estimated_quantity"], r["estimated_hours"],
            r["jtd_quantity"], r["unposted_quantity_excluded"],
            r["jtd_hours"], r["tc_hours_excluded"]
        ),

        "local_estimated_hours_remaining": lambda r: estimated_hours_remaining(
            r["estimated_hours"], r["tc_hours_excluded"], r["jtd_hours"]
        ),

        "local_estimated_production": lambda r: estimated_production(
            r["estimated_hours"], r["estimated_quantity"]
        ),


        "local_projected_hours_to_complete": lambda r: projected_hours_to_complete(
            r["local_projected_hours_at_complete"], r["jtd_hours"], r["tc_hours_excluded"]
        ),
        

        "local_estimated_cost_per_hour": lambda row: estimated_cost_per_hour(
            row["estimated_hours"], row["current_estimated_cost"]),

        "variance_cost_per_hour": lambda row: variance_cost_per_hour(
            row["projected_cost_jsf"], row["current_estimated_cost"]),

        "local_percent_of_cost": lambda row: local_percent_of_cost(
            row["jtd_actual_cost"], row["current_estimated_cost"]),

        "local_actual_cost_per_hour": lambda row: actual_cost_per_hour(
            row["jtd_hours"], 
            row["jtd_actual_dollars"],
            row["estimated_hours"]),


        "local_erp_variance": lambda row: erp_variance(
            row["projected_cost_erp"], row["current_estimated_cost"]),

        "local_over_threshold": lambda row: over_threshold(
            row["estimated_hours"], row["jtd_hours"], threshold),

        "local_effective_rate": lambda row: effective_rate(
            row["local_over_threshold"], row["estimated_hours"], row["jtd_hours"],
            row["jtd_actual_cost"], row["current_estimated_cost"], default_rate),

        "local_projected_cost_jsf": lambda row: projected_cost_jsf(
            row["cost_type"], row["current_estimated_cost"], row["jtd_actual_cost"],
            row["committed_cost_excluded"], row["local_projected_hours_at_complete"],
            row["local_effective_rate"]),

        "local_percent_of_estimated_cost": lambda row: percent_of_estimated_cost(
            row["jtd_actual_cost"], row["committed_cost_excluded"],
            row["tc_cost_excluded"], row["current_estimated_cost"]),

# New Fields Added [3rd Dec 2026]
        "local_project_cost_over_under": lambda row: project_cost_over_under(
            row["local_projected_cost_jsf"], row["current_estimated_cost"]),

        "local_tc_cost_excluded": lambda row: local_tc_cost_excluded(
            row["tc_hours_excluded"], row["jtd_hours"], row["jtd_actual_cost"],
            row["estimated_hours"], row["current_estimated_cost"], default_rate),

# New Fields Added [29th May 2026]
        "local_projected_h_to_complete": lambda r: projected_to_complete(
            r["projected_at_complete"],
            r["jtd_hours"],
            r["tc_hours_excluded"]
        ),

        "local_jtd_production_new": lambda r: jtd_production(
            r["estimated_quantity"],
            r["estimated_hours"],
            r["jtd_quantity"],
            r["unposted_quantity_excluded"],
            r["jtd_hours"],
            r["tc_hours_excluded"]
        ),
        
    }

