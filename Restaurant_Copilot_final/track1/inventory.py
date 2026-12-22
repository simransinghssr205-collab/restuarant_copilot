"""
inventory.py  -  Track 1
Turns a dish-level demand forecast into ingredient needs, shortages, reorder
quantities and overstock (waste-risk) flags.

    required[ingredient]  = sum(predicted_qty[dish] * qty_per_portion[dish, ingredient])
    required_with_buffer  = required * (1 + safety_buffer)
    shortage              = max(required_with_buffer - current_stock, 0)

Functions (all return DataFrames):
    ingredient_requirements(forecast_df)        ingredient, unit, required
    shortage_report(requirements, inventory)    ingredient, unit, required, required_with_buffer,
                                                in_stock, shortage, status, + helper columns
    reorder_suggestions(shortage_df)            what to buy, how much, est. cost, urgency
    overstock_flags(shortage_df)                perishables likely to expire unused  -> HAND TO TRACK 2
    stock_check(restaurant_id, date, weather)   one-call pipeline for the dashboard

Status rules
    SHORTAGE  stock < predicted need (you WILL run out)
    LOW       enough for the need, but below the safety buffer or reorder level afterwards
    OK        comfortable
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
STATUS_ORDER = {"SHORTAGE": 0, "LOW": 1, "OK": 2}


# --------------------------------------------------------------------------- loaders
def load_inventory(restaurant_id: str = None) -> pd.DataFrame:
    inv = pd.read_csv(DATA_DIR / "inventory.csv")
    if restaurant_id is not None:
        inv = inv[inv["restaurant_id"] == restaurant_id].reset_index(drop=True)
    return inv


def load_recipes() -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / "recipes.csv")


# --------------------------------------------------------------------------- core math
def default_buffer(shelf_life_days) -> np.ndarray:
    """Safety buffer: perishables (<=5 days) 15%, short-life (<=30 days) 10%, staples 5%."""
    s = np.asarray(shelf_life_days)
    return np.where(s <= 5, 0.15, np.where(s <= 30, 0.10, 0.05))


def ingredient_requirements(forecast_df: pd.DataFrame, recipes: pd.DataFrame = None) -> pd.DataFrame:
    """Dish demand -> ingredient demand for the forecast period (usually one day)."""
    recipes = load_recipes() if recipes is None else recipes
    dish_qty = forecast_df.groupby("dish", as_index=False)["predicted_qty"].sum()
    m = dish_qty.merge(recipes, on="dish", how="left")
    missing = m.loc[m["ingredient"].isna(), "dish"].unique().tolist()
    if missing:
        print(f"[inventory] WARNING: no recipe for {missing}; ignored in ingredient math")
    m = m.dropna(subset=["ingredient"])
    m["required"] = m["predicted_qty"] * m["qty_per_portion"]
    return m.groupby("ingredient", as_index=False)["required"].sum()


def shortage_report(requirements: pd.DataFrame, inventory: pd.DataFrame, safety_buffer: float = None) -> pd.DataFrame:
    """Compare predicted need with stock. `inventory` must be for ONE restaurant.
    safety_buffer=None -> shelf-life based default; pass e.g. 0.12 to force one value."""
    m = inventory.merge(requirements, on="ingredient", how="left")
    m["required"] = m["required"].fillna(0.0)
    buf = default_buffer(m["shelf_life_days"]) if safety_buffer is None else safety_buffer
    m["required_with_buffer"] = m["required"] * (1 + buf)
    m["in_stock"] = m["current_stock"]
    m["shortage"] = (m["required_with_buffer"] - m["in_stock"]).clip(lower=0)
    after_use = m["in_stock"] - m["required"]
    m["status"] = np.select(
        [m["in_stock"] < m["required"],
         (m["in_stock"] < m["required_with_buffer"]) | (after_use < m["reorder_level"])],
        ["SHORTAGE", "LOW"], default="OK")
    if "days_to_expiry" not in m:
        m["days_to_expiry"] = m["shelf_life_days"]
    cols = ["ingredient", "unit", "required", "required_with_buffer", "in_stock", "shortage", "status",
            "reorder_level", "shelf_life_days", "days_to_expiry", "cost_per_unit"]
    m = m[cols].copy()
    m["_o"] = m["status"].map(STATUS_ORDER)
    m = m.sort_values(["_o", "shortage"], ascending=[True, False]).drop(columns="_o")
    num = ["required", "required_with_buffer", "in_stock", "shortage"]
    m[num] = m[num].round(2)
    return m.reset_index(drop=True)


def _round_up(qty: pd.Series, unit: pd.Series) -> pd.Series:
    step = np.where(unit == "pcs", 1.0, 0.5)             # pcs in whole units, others in 0.5 steps
    return pd.Series(np.ceil(qty / step - 1e-9) * step, index=qty.index)


def reorder_suggestions(shortage_df: pd.DataFrame) -> pd.DataFrame:
    """What to buy for items that are SHORTAGE / LOW.
    Target stock = need (with buffer) + reorder_level cushion.
    Very perishable items (<=2 days) get no cushion, so we don't create tomorrow's waste."""
    d = shortage_df[shortage_df["status"] != "OK"].copy()
    cushion = np.where(d["shelf_life_days"] <= 2, 0.0, d["reorder_level"])
    target = d["required_with_buffer"] + cushion
    d["order_qty"] = _round_up((target - d["in_stock"]).clip(lower=0), d["unit"])
    d["est_cost"] = (d["order_qty"] * d["cost_per_unit"]).round(0)
    d["urgency"] = np.where(d["status"] == "SHORTAGE", "ORDER NOW", "ORDER SOON")
    d = d[d["order_qty"] > 0]
    cols = ["ingredient", "unit", "in_stock", "required_with_buffer", "order_qty", "est_cost", "urgency"]
    return d[cols].sort_values(["urgency", "est_cost"], ascending=[False, False]).reset_index(drop=True)


def overstock_flags(shortage_df: pd.DataFrame, recipes: pd.DataFrame = None) -> pd.DataFrame:
    """Perishables (<=7 days shelf life) where stock exceeds what the forecast says we can
    use before expiry. Assumes tomorrow's need repeats daily until expiry.
    `dishes_to_push` lists dishes that use the ingredient -> feeds Track 2 promos + waste predictor."""
    recipes = load_recipes() if recipes is None else recipes
    d = shortage_df.copy()
    d["expected_use_before_expiry"] = d["required_with_buffer"] * d["days_to_expiry"]
    d["at_risk_qty"] = (d["in_stock"] - d["expected_use_before_expiry"]).clip(lower=0)
    d["at_risk_value"] = (d["at_risk_qty"] * d["cost_per_unit"]).round(0)
    flag = (d["shelf_life_days"] <= 7) & (d["at_risk_qty"] > 0) & (d["at_risk_qty"] / d["in_stock"].clip(lower=1e-9) >= 0.2)
    d = d[flag]
    dishes = recipes.groupby("ingredient")["dish"].apply(lambda s: ", ".join(sorted(s)))
    d["dishes_to_push"] = d["ingredient"].map(dishes)
    d["at_risk_qty"] = d["at_risk_qty"].round(2)
    d["expected_use_before_expiry"] = d["expected_use_before_expiry"].round(2)
    cols = ["ingredient", "unit", "in_stock", "days_to_expiry", "expected_use_before_expiry",
            "at_risk_qty", "at_risk_value", "dishes_to_push"]
    return d[cols].sort_values("at_risk_value", ascending=False).reset_index(drop=True)


# --------------------------------------------------------------------------- one-call pipeline
def stock_check(restaurant_id: str, date, weather: dict = None, safety_buffer: float = None) -> dict:
    """Forecast -> ingredient needs -> shortage / reorder / overstock. Returns a dict of DataFrames."""
    from forecasting import forecast_demand, daily_summary     # lazy import keeps this file testable alone
    forecast = forecast_demand(restaurant_id, date, weather)
    req = ingredient_requirements(forecast)
    shortage = shortage_report(req, load_inventory(restaurant_id), safety_buffer)
    return {"forecast": forecast, "summary": daily_summary(forecast), "requirements": req,
            "shortage": shortage, "reorder": reorder_suggestions(shortage),
            "overstock": overstock_flags(shortage)}


if __name__ == "__main__":
    from forecasting import load_orders

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    tomorrow = load_orders()["date"].max() + pd.Timedelta(days=1)
    rainy = {"temp_c": 24, "rain_mm": 6, "rain_hours": (15, 21)}
    res = stock_check("R001", tomorrow, rainy)

    print(f"=== R001 | {tomorrow.date()} | rain 15:00-21:00 ===\n")
    print("Shortage report:")
    print(res["shortage"].drop(columns=["reorder_level", "shelf_life_days", "cost_per_unit"]).to_string(index=False))
    print("\nReorder suggestions:")
    print(res["reorder"].to_string(index=False))
    print("\nOverstock / waste risk (-> Track 2):")
    print(res["overstock"].to_string(index=False) if len(res["overstock"]) else "none")

    # sample outputs for Track 2 / Track 3 to build against
    out = ROOT / "samples"
    out.mkdir(exist_ok=True)
    res["forecast"].to_csv(out / "forecast_sample.csv", index=False)
    res["summary"].to_csv(out / "summary_sample.csv", index=False)
    res["shortage"].to_csv(out / "shortage_sample.csv", index=False)
    res["reorder"].to_csv(out / "reorder_sample.csv", index=False)
    res["overstock"].to_csv(out / "overstock_sample.csv", index=False)
    print(f"\nSaved sample outputs to {out}/")
