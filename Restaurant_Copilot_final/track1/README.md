# Restaurant Demand Copilot - Track 1 (ML & Inventory)

## Run order
    pip install -r requirements.txt
    python generate_data.py     # creates data/*.csv   (SYNTHETIC data)
    python forecasting.py       # trains, prints metrics, saves models/demand_model.joblib
    python inventory.py         # demo + writes samples/*.csv for Tracks 2 & 3

## Interface (import these)
    from forecasting import forecast_demand, daily_summary, feature_importance
    from inventory import stock_check, shortage_report, reorder_suggestions, overstock_flags

    forecast_demand(restaurant_id, date, weather) -> DataFrame
        weather = {"temp_c": 24,            # forecast HIGH of the day, degC
                   "rain_mm": 6,            # mm per hour while raining
                   "rain_hours": (15, 21)}  # optional window; omit = all day. is_holiday optional (0/1)
    stock_check(restaurant_id, date, weather) -> dict of DataFrames:
        forecast, summary, requirements, shortage, reorder, overstock

## Column reference
forecast:    dish, hour, predicted_qty, baseline_qty, pct_change_vs_normal, normal_weather_qty, weather_impact_pct
summary:     dish, predicted_total, baseline_total, normal_weather_total, pct_change_vs_normal, weather_impact_pct, peak_hour
shortage:    ingredient, unit, required, required_with_buffer, in_stock, shortage, status (OK/LOW/SHORTAGE),
             reorder_level, shelf_life_days, days_to_expiry, cost_per_unit
reorder:     ingredient, unit, in_stock, required_with_buffer, order_qty, est_cost, urgency (ORDER NOW/ORDER SOON)
overstock:   ingredient, unit, in_stock, days_to_expiry, expected_use_before_expiry, at_risk_qty, at_risk_value,
             dishes_to_push (comma-separated)   <- Track 2: feed into waste predictor + "push this dish" promos

Meaning of the fields
- baseline_qty = avg of same dish / weekday / hour over the previous 4 normal (non-festival) weeks
- pct_change_vs_normal = (predicted - baseline) / baseline
- weather_impact_pct = predicted vs the model's own prediction under normal dry weather ("why": rain/heat effect)
- Units: kg / litre / pcs everywhere. recipes.csv and inventory.csv use the same units.

## Data (synthetic)
orders.csv: timestamp, restaurant_id, dish, category, quantity, price, temp_c, rain_mm, is_weekend, is_holiday
recipes.csv: dish, ingredient, qty_per_portion
inventory.csv: restaurant_id, ingredient, unit, current_stock, reorder_level, shelf_life_days, days_to_expiry, cost_per_unit
Festival / match days live in generate_data.HOLIDAYS. Add real dates there before the demo.
