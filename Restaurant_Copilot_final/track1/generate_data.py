"""
generate_data.py  -  Track 1
Creates SYNTHETIC data for the Restaurant Demand Copilot:
    data/orders.csv     hourly dish-level orders (180 days, 3 restaurants, 8 dishes)
    data/recipes.csv    dish -> ingredient mapping
    data/inventory.csv  current stock per restaurant per ingredient

Patterns baked in (so the model has real signal to learn):
    * lunch (12-14) and dinner (19-22) peaks, tea-time snack peak
    * weekend uplift (+25%), festival / match-day spike (+50%, biryani +100%)
    * rain  -> up: biryani, chai, pakoda, soup | down: ice cream, cold drink, lassi
    * heat  -> up: ice cream, cold drink, lassi | slightly down: chai, soup
    * per-day random shocks + Poisson noise, so the data is never "perfect"

Run:  python generate_data.py
NOTE: This is synthetic data. Say so in the pitch; real Swiggy data would replace it.
"""
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).parent / "data"
SEED = 42
END_DATE = pd.Timestamp("2026-12-19")   # last day of history
N_DAYS = 180                            # ~6 months
OPEN_HOURS = list(range(10, 23))        # 10:00 .. 22:00 (13 trading hours)

RESTAURANTS = {"R001": 1.0, "R002": 1.4, "R003": 0.7}   # id -> size multiplier

# Festival / big-match days (approximate, illustrative). Also used by forecasting.py.
HOLIDAYS = {
    "2026-08-15", "2026-08-26", "2026-09-04", "2026-09-14", "2026-10-02",
    "2026-10-20", "2026-11-01", "2026-11-08", "2026-10-25", "2026-11-14",
    "2026-12-06", "2026-12-25", "2026-12-31",
}


def is_holiday(date) -> int:
    return int(pd.Timestamp(date).strftime("%Y-%m-%d") in HOLIDAYS)


# Hourly shape of demand for hours 10..22
PROFILES = {
    "meal":  [0.4, 0.7, 1.6, 1.8, 1.2, 0.5, 0.6, 0.8, 1.0, 1.7, 2.0, 1.8, 0.9],
    "snack": [0.8, 0.7, 0.9, 1.0, 0.9, 1.3, 2.0, 2.2, 1.5, 1.0, 0.8, 0.6, 0.4],
    "cold":  [0.5, 0.8, 1.2, 1.5, 1.5, 1.4, 1.3, 1.3, 1.2, 1.4, 1.3, 1.1, 0.8],
}

# base = avg orders per open hour (before shape/weather); rain = factor at heavy rain;
# heat = % change per degC above 28; fest = festival multiplier
DISHES = {
    "Chicken Biryani":      dict(category="Main",     price=280, base=3.5, profile="meal",  rain=1.35, heat=0.00,  fest=2.0),
    "Masala Chai":          dict(category="Beverage", price=30,  base=5.0, profile="snack", rain=1.70, heat=-0.02, fest=1.3),
    "Onion Pakoda":         dict(category="Snack",    price=90,  base=3.0, profile="snack", rain=1.80, heat=0.00,  fest=1.4),
    "Tomato Soup":          dict(category="Starter",  price=120, base=2.0, profile="meal",  rain=1.50, heat=-0.03, fest=1.3),
    "Ice Cream":            dict(category="Dessert",  price=110, base=2.5, profile="cold",  rain=0.60, heat=0.06,  fest=1.5),
    "Cold Drink":           dict(category="Beverage", price=60,  base=3.0, profile="cold",  rain=0.65, heat=0.06,  fest=1.5),
    "Sweet Lassi":          dict(category="Beverage", price=80,  base=2.0, profile="cold",  rain=0.75, heat=0.05,  fest=1.4),
    "Paneer Butter Masala": dict(category="Main",     price=240, base=2.5, profile="meal",  rain=1.10, heat=0.00,  fest=1.8),
}

# dish -> list of (ingredient, qty_per_portion)   (units: kg, litre, pcs)
RECIPES = {
    "Chicken Biryani":      [("basmati_rice", 0.15), ("chicken", 0.25), ("onion", 0.08), ("cooking_oil", 0.03), ("curd", 0.05)],
    "Masala Chai":          [("tea_leaves", 0.004), ("milk", 0.12), ("sugar", 0.01)],
    "Onion Pakoda":         [("onion", 0.10), ("gram_flour", 0.05), ("cooking_oil", 0.06)],
    "Tomato Soup":          [("tomato", 0.20), ("butter", 0.01), ("cream", 0.02)],
    "Ice Cream":            [("ice_cream_mix", 0.12)],
    "Cold Drink":           [("cold_drink_bottle", 1.0)],
    "Sweet Lassi":          [("curd", 0.20), ("sugar", 0.02)],
    "Paneer Butter Masala": [("paneer", 0.12), ("tomato", 0.15), ("butter", 0.02), ("cream", 0.03), ("onion", 0.05)],
}

# ingredient -> (unit, shelf_life_days, cost_per_unit in INR)
INGREDIENTS = {
    "basmati_rice": ("kg", 365, 120), "chicken": ("kg", 2, 220), "onion": ("kg", 14, 35),
    "cooking_oil": ("litre", 180, 140), "curd": ("kg", 4, 60), "tea_leaves": ("kg", 180, 450),
    "milk": ("litre", 2, 56), "sugar": ("kg", 365, 45), "gram_flour": ("kg", 120, 80),
    "tomato": ("kg", 5, 40), "butter": ("kg", 30, 520), "cream": ("litre", 5, 220),
    "ice_cream_mix": ("litre", 20, 180), "cold_drink_bottle": ("pcs", 120, 20),
    "paneer": ("kg", 4, 340),
}

RAIN_PROB = {6: 0.50, 7: 0.55, 8: 0.55, 9: 0.60, 10: 0.50, 11: 0.30, 12: 0.10}
MONTH_TEMP = {6: 27, 7: 25, 8: 25, 9: 26, 10: 26, 11: 25, 12: 24}   # mean daily temp, degC


def make_weather(rng: np.random.Generator) -> dict:
    """City-wide hourly weather: {(date, hour): (temp_c, rain_mm)}."""
    days = pd.date_range(END_DATE - pd.Timedelta(days=N_DAYS - 1), END_DATE)
    weather = {}
    for d in days:
        mean_t = MONTH_TEMP[d.month] + rng.normal(0, 2)
        rainy = rng.random() < RAIN_PROB[d.month]
        if rainy:
            start = int(rng.integers(8, 20))
            dur = int(rng.integers(2, 7))
            intensity = float(rng.gamma(2.0, 2.0))      # mm per hour while raining
        for h in OPEN_HOURS:
            temp = mean_t + 4 * np.sin(np.pi * (h - 9) / 12)
            rain = 0.0
            if rainy and start <= h < start + dur:
                rain = round(intensity * rng.uniform(0.7, 1.3), 1)
                temp -= 3
            weather[(d, h)] = (round(float(temp), 1), rain)
    return weather


def make_orders(rng: np.random.Generator) -> pd.DataFrame:
    weather = make_weather(rng)
    days = pd.date_range(END_DATE - pd.Timedelta(days=N_DAYS - 1), END_DATE)
    rows = []
    for di, d in enumerate(days):
        weekend = int(d.dayofweek >= 5)
        holiday = is_holiday(d)
        growth = 1 + 0.0008 * di                          # slight business growth
        for rid, scale in RESTAURANTS.items():
            for dish, p in DISHES.items():
                shock = rng.lognormal(0, 0.10)            # day-level randomness
                for hi, h in enumerate(OPEN_HOURS):
                    temp, rain = weather[(d, h)]
                    lam = p["base"] * scale * PROFILES[p["profile"]][hi] * growth * shock
                    if weekend:
                        lam *= 1.25
                    if holiday:
                        lam *= p["fest"]
                    lam *= 1 + (p["rain"] - 1) * min(rain / 4.0, 1.0)
                    lam *= max(0.5, 1 + p["heat"] * max(temp - 28, 0))
                    qty = int(rng.poisson(lam))
                    rows.append((d + pd.Timedelta(hours=h), rid, dish, p["category"],
                                 qty, p["price"], temp, rain, weekend, holiday))
    cols = ["timestamp", "restaurant_id", "dish", "category", "quantity", "price",
            "temp_c", "rain_mm", "is_weekend", "is_holiday"]
    return pd.DataFrame(rows, columns=cols)


def make_recipes() -> pd.DataFrame:
    return pd.DataFrame(
        [(dish, ing, q) for dish, items in RECIPES.items() for ing, q in items],
        columns=["dish", "ingredient", "qty_per_portion"],
    )


def make_inventory(orders: pd.DataFrame, recipes: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Stock levels anchored on each restaurant's real recent daily need,
    so some ingredients are short and some overstocked (good for demos)."""
    recent = orders[orders["timestamp"] > orders["timestamp"].max() - pd.Timedelta(days=28)]
    daily = (recent.groupby(["restaurant_id", "dish"])["quantity"].sum() / 28).rename("daily_qty").reset_index()
    m = daily.merge(recipes, on="dish")
    m["need"] = m["daily_qty"] * m["qty_per_portion"]
    need = m.groupby(["restaurant_id", "ingredient"], as_index=False)["need"].sum()

    rows = []
    for _, r in need.iterrows():
        unit, shelf, cost = INGREDIENTS[r["ingredient"]]
        stock = r["need"] * rng.uniform(0.5, 2.2)
        reorder = r["need"] * 0.3
        days_left = shelf if shelf > 30 else int(rng.integers(1, shelf + 1))
        nd = 0 if unit == "pcs" else 1
        rows.append((r["restaurant_id"], r["ingredient"], unit, round(stock, nd), round(reorder, nd),
                     shelf, days_left, cost))
    return pd.DataFrame(rows, columns=["restaurant_id", "ingredient", "unit", "current_stock",
                                       "reorder_level", "shelf_life_days", "days_to_expiry", "cost_per_unit"])


def main():
    DATA_DIR.mkdir(exist_ok=True)
    rng = np.random.default_rng(SEED)
    orders = make_orders(rng)
    recipes = make_recipes()
    inventory = make_inventory(orders, recipes, rng)
    orders.to_csv(DATA_DIR / "orders.csv", index=False)
    recipes.to_csv(DATA_DIR / "recipes.csv", index=False)
    inventory.to_csv(DATA_DIR / "inventory.csv", index=False)
    print(f"orders.csv    {len(orders):>6} rows  ({orders.timestamp.min().date()} -> {orders.timestamp.max().date()})")
    print(f"recipes.csv   {len(recipes):>6} rows")
    print(f"inventory.csv {len(inventory):>6} rows")


if __name__ == "__main__":
    main()
