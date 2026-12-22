"""
RESTaurant Demand Copilot - Track 1
Dish-wise, hour-wise demand forecasting.

Functions:
    train()
    forecast_demand(restaurant_id, date, weather)
    daily_summary(forecast_df)
    feature_importance()

Data:
    data/orders.csv
    models/demand_model.joblib
"""

import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.inspection import permutation_importance

from generate_data import is_holiday

# Use LightGBM if installed; otherwise use scikit-learn.
try:
    import lightgbm as lgb
    HAS_LGB = True
except ImportError:
    from sklearn.ensemble import HistGradientBoostingRegressor
    HAS_LGB = False


# --------------------------------------------------
# PATHS AND SETTINGS
# --------------------------------------------------

ROOT = Path(__file__).resolve().parent

ORDERS_CSV = ROOT / "data" / "orders.csv"
MODEL_PATH = ROOT / "models" / "demand_model.joblib"

TEST_DAYS = 30

KEY = ["restaurant_id", "dish", "hour"]

FEATURES = [
    "hour",
    "dow",
    "is_weekend",
    "is_holiday",
    "temp_c",
    "rain_mm",
    "lag_1d",
    "lag_7d",
    "roll_7d",
    "dish_id",
    "restaurant_code"
]


# --------------------------------------------------
# 1. LOAD DATA
# --------------------------------------------------
def load_orders():

    if not ORDERS_CSV.exists():
        raise FileNotFoundError(
            f"Orders file not found: {ORDERS_CSV}\n"
            "Run generate_data.py first."
        )

    df = pd.read_csv(ORDERS_CSV, parse_dates=["timestamp"])

    df["date"] = df["timestamp"].dt.normalize()
    df["hour"] = df["timestamp"].dt.hour

    return df

# --------------------------------------------------
# 2. CREATE HISTORICAL FEATURES
# --------------------------------------------------

def add_history_features(df):

    df = df.sort_values(
        KEY + ["date"]
    ).copy()

    grouped = df.groupby(KEY)["quantity"]

    # Previous day's demand.
    df["lag_1d"] = grouped.shift(1)

    # Demand seven days ago.
    df["lag_7d"] = grouped.shift(7)

    # Average demand of previous seven days.
    df["roll_7d"] = grouped.transform(
        lambda x: x.shift(1).rolling(7).mean()
    )

    # Average demand over the previous four weeks,
    # excluding holiday observations.
    holiday_group = df.groupby(KEY)["is_holiday"]

    previous_weeks = []

    for week in range(1, 5):

        old_quantity = grouped.shift(7 * week)

        old_holiday = holiday_group.shift(7 * week)

        normal_quantity = old_quantity.where(
            old_holiday == 0
        )

        previous_weeks.append(normal_quantity)

    history = pd.concat(previous_weeks, axis=1)

    df["baseline_qty"] = history.mean(axis=1)

    return df


# --------------------------------------------------
# 3. CREATE STATIC FEATURES
# --------------------------------------------------

def add_static_features(df, dish_map, rest_map):

    df = df.copy()

    df["dow"] = df["date"].dt.dayofweek

    df["is_weekend"] = (
        df["dow"] >= 5
    ).astype(int)

    df["dish_id"] = df["dish"].map(dish_map)

    df["restaurant_code"] = (
        df["restaurant_id"].map(rest_map)
    )

    return df


# --------------------------------------------------
# 4. CREATE MACHINE LEARNING MODEL
# --------------------------------------------------

def _make_model():

    if HAS_LGB:

        return lgb.LGBMRegressor(
            objective="poisson",
            n_estimators=400,
            learning_rate=0.05,
            num_leaves=31,
            min_child_samples=20,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.9,
            random_state=42,
            verbose=-1
        )

    return HistGradientBoostingRegressor(
        loss="poisson",
        max_iter=400,
        learning_rate=0.05,
        max_leaf_nodes=31,
        random_state=42
    )


# --------------------------------------------------
# 5. MODEL EVALUATION
# --------------------------------------------------

def evaluate(actual, predicted):

    actual = np.asarray(actual, dtype=float)

    predicted = np.asarray(predicted, dtype=float)

    error = np.abs(actual - predicted)

    total = actual.sum()

    nonzero = actual > 0

    return {
        "MAE": float(error.mean()),

        "WAPE_%": (
            float(error.sum() / total * 100)
            if total > 0 else 0.0
        ),

        "MAPE_%": (
            float((error[nonzero] / actual[nonzero]).mean() * 100)
            if nonzero.any() else 0.0
        )
    }


# --------------------------------------------------
# 6. TRAIN MODEL
# --------------------------------------------------

def train(save=True, verbose=True):

    print("\nLoading restaurant order data...")

    orders = load_orders()

    # Create unique numerical IDs.
    dish_map = {
        dish: i
        for i, dish in enumerate(
            sorted(orders["dish"].unique())
        )
    }

    rest_map = {
        restaurant: i
        for i, restaurant in enumerate(
            sorted(orders["restaurant_id"].unique())
        )
    }

    # Create features.
    df = add_history_features(orders)

    df = add_static_features(
        df,
        dish_map,
        rest_map
    )

    # Remove rows without enough historical information.
    df = df.dropna(
        subset=[
            "lag_1d",
            "lag_7d",
            "roll_7d",
            "baseline_qty"
        ]
    ).copy()

    if len(df) == 0:
        raise ValueError(
            "Not enough historical data to train the model."
        )

    # Time-based validation.
    cutoff = (
        df["date"].max()
        - pd.Timedelta(days=TEST_DAYS)
    )

    train_data = df[
        df["date"] <= cutoff
    ].copy()

    test_data = df[
        df["date"] > cutoff
    ].copy()

    if train_data.empty or test_data.empty:
        raise ValueError(
            "Not enough data for the time-based train/test split."
        )

    print("Training demand forecasting model...")

    model = _make_model()

    model.fit(
        train_data[FEATURES],
        train_data["quantity"]
    )

    # Predict test data.
    predictions = np.clip(
        model.predict(test_data[FEATURES]),
        0,
        None
    )

    # Model evaluation.
    model_metrics = evaluate(
        test_data["quantity"],
        predictions
    )

    baseline_metrics = evaluate(
        test_data["quantity"],
        test_data["baseline_qty"]
    )

    improvement = (
        1 - model_metrics["MAE"] /
        max(baseline_metrics["MAE"], 1e-9)
    ) * 100

    # Daily evaluation.
    daily_test = test_data[
        ["restaurant_id", "dish", "date",
         "quantity", "baseline_qty"]
    ].copy()

    daily_test["predicted"] = predictions

    daily_totals = daily_test.groupby(
        ["restaurant_id", "dish", "date"]
    )[["quantity", "baseline_qty", "predicted"]].sum()

    daily_metrics = {
        "model": evaluate(
            daily_totals["quantity"],
            daily_totals["predicted"]
        ),

        "baseline": evaluate(
            daily_totals["quantity"],
            daily_totals["baseline_qty"]
        )
    }

    # Per-dish evaluation.
    evaluation_df = test_data[
        ["dish", "quantity", "baseline_qty"]
    ].copy()

    evaluation_df["predicted"] = predictions

    per_dish = evaluation_df.groupby("dish").apply(
        lambda x: pd.Series({
            "model_MAE": np.abs(
                x["quantity"] - x["predicted"]
            ).mean(),

            "baseline_MAE": np.abs(
                x["quantity"] - x["baseline_qty"]
            ).mean()
        }),
        include_groups=False
    )

    per_dish["improvement_%"] = (
        1 - per_dish["model_MAE"] /
        per_dish["baseline_MAE"].replace(0, np.nan)
    ) * 100

    # Rainy-hour evaluation.
    rainy = test_data["rain_mm"] > 1

    rainy_metrics = {
        "model": (
            float(np.abs(
                test_data.loc[rainy, "quantity"]
                - predictions[rainy.to_numpy()]
            ).mean())
            if rainy.any() else 0.0
        ),

        "baseline": (
            float(np.abs(
                test_data.loc[rainy, "quantity"]
                - test_data.loc[rainy, "baseline_qty"]
            ).mean())
            if rainy.any() else 0.0
        )
    }

    # Feature importance.
    sample = test_data.sample(
        n=min(5000, len(test_data)),
        random_state=42
    )

    with warnings.catch_warnings():

        warnings.simplefilter("ignore")

        importance_result = permutation_importance(
            model,
            sample[FEATURES],
            sample["quantity"],
            n_repeats=3,
            random_state=42,
            scoring="neg_mean_absolute_error"
        )

    importance = pd.DataFrame({
        "feature": FEATURES,
        "importance": importance_result.importances_mean
    })

    importance["importance"] = (
        importance["importance"].clip(lower=0)
    )

    total_importance = importance["importance"].sum()

    if total_importance > 0:
        importance["importance_%"] = (
            importance["importance"]
            / total_importance * 100
        )
    else:
        importance["importance_%"] = 0.0

    importance = importance.sort_values(
        "importance",
        ascending=False
    ).reset_index(drop=True)

    # Typical dry-weather temperature for each hour.
    dry = orders[orders["rain_mm"] == 0]

    typical_temp = (
        dry.groupby("hour")["temp_c"]
        .median()
        .to_dict()
    )

    metrics = {
        "model": model_metrics,
        "baseline": baseline_metrics,
        "improvement_MAE_%": float(improvement),
        "daily": daily_metrics,
        "rainy_hours_MAE": rainy_metrics
    }

    # Train final model using ALL available data.
    print("\nTraining final model on all historical data...")

    final_model = _make_model()

    final_model.fit(
        df[FEATURES],
        df["quantity"]
    )

    # Save everything required for future predictions.
    bundle = {
        "model": final_model,
        "features": FEATURES,
        "dish_map": dish_map,
        "rest_map": rest_map,

        "dish_category": (
            orders.drop_duplicates("dish")
            .set_index("dish")["category"]
            .to_dict()
        ),

        "hours": sorted(
            orders["hour"].unique().tolist()
        ),

        "typical_temp": typical_temp,

        "metrics": metrics,
        "per_dish": per_dish,
        "importance": importance,

        "trained_until": str(
            orders["date"].max().date()
        ),

        "algorithm": (
            "LightGBM Poisson"
            if HAS_LGB
            else "HistGradientBoosting Poisson"
        )
    }

    if save:

        MODEL_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        joblib.dump(
            bundle,
            MODEL_PATH
        )

        print(f"\nModel saved successfully: {MODEL_PATH}")

    if verbose:
        print_report(bundle)

    return bundle


# --------------------------------------------------
# 7. DISPLAY TRAINING REPORT
# --------------------------------------------------

def print_report(bundle):

    metrics = bundle["metrics"]

    print("\n========== MODEL TRAINING REPORT ==========")

    print("\nAlgorithm:", bundle["algorithm"])

    print(
        "\nModel vs Baseline:"
    )

    print(
        pd.DataFrame({
            "Model": metrics["model"],
            "Baseline": metrics["baseline"]
        }).round(2).to_string()
    )

    print(
        "\nMAE improvement: "
        f"{metrics['improvement_MAE_%']:.2f}%"
    )

    print("\nDaily forecast evaluation:")

    print(
        pd.DataFrame(metrics["daily"]).round(2).to_string()
    )

    print("\nRainy-hour MAE:")

    print(metrics["rainy_hours_MAE"])

    print("\nPer-dish evaluation:")

    print(
        bundle["per_dish"].round(2).to_string()
    )

    print("\nFeature importance:")

    print(
        bundle["importance"].round(2).to_string(index=False)
    )

    print("\nTrained until:", bundle["trained_until"])

    print("\n============================================")


# --------------------------------------------------
# 8. LOAD TRAINED MODEL AND HISTORY
# --------------------------------------------------

_BUNDLE = None
_HIST = None


def _load():

    global _BUNDLE, _HIST

    if _BUNDLE is None:

        if MODEL_PATH.exists():

            _BUNDLE = joblib.load(MODEL_PATH)

        else:

            _BUNDLE = train(verbose=False)

        orders = load_orders()

        _HIST = {}

        for key, group in orders.groupby(KEY):

            _HIST[key] = (
                group.set_index("date")["quantity"]
                .sort_index()
            )

    return _BUNDLE, _HIST


# --------------------------------------------------
# 9. FEATURE IMPORTANCE
# --------------------------------------------------

def feature_importance():

    bundle, _ = _load()

    return bundle["importance"].copy()


# --------------------------------------------------
# 10. HISTORICAL FEATURES FOR FUTURE PREDICTION
# --------------------------------------------------

def _weekday_mean(series, date, n_weeks=4):

    past = series[
        series.index < date
    ].tail(7 * n_weeks)

    same_weekday = past[
        past.index.dayofweek == date.dayofweek
    ]

    if len(same_weekday):
        return float(same_weekday.mean())

    if len(past):
        return float(past.mean())

    return 0.0


def _history_features(series, date):

    one_day = pd.Timedelta(days=1)

    tail = (
        float(series.tail(7).mean())
        if len(series) else 0.0
    )

    lag1 = series.get(
        date - one_day,
        np.nan
    )

    lag7 = series.get(
        date - 7 * one_day,
        np.nan
    )

    window = series.reindex(
        pd.date_range(
            date - 7 * one_day,
            date - one_day
        )
    ).dropna()

    roll = (
        float(window.mean())
        if len(window) else tail
    )

    base_values = []

    for week in range(1, 5):

        old_date = date - 7 * week * one_day

        if not is_holiday(old_date):

            value = series.get(
                old_date,
                np.nan
            )

            base_values.append(value)

    valid = [
        value for value in base_values
        if not pd.isna(value)
    ]

    if valid:

        baseline = float(np.mean(valid))

    else:

        baseline = _weekday_mean(series, date)

    if pd.isna(lag1):
        lag1 = tail

    if pd.isna(lag7):
        lag7 = _weekday_mean(series, date, 1)

    return lag1, lag7, roll, baseline


# --------------------------------------------------
# 11. WEATHER DATA
# --------------------------------------------------

def _hourly_weather(weather, hours, typical_temp):

    typical = pd.Series({
        h: typical_temp[h]
        for h in hours
    })

    temp_high = weather.get("temp_c")

    if temp_high is None:

        temperature = typical

    else:

        temperature = (
            typical + float(temp_high) - typical.max()
        )

    rain = float(weather.get("rain_mm", 0) or 0)

    rain_window = weather.get("rain_hours")

    rain_values = []

    for hour in hours:

        if rain_window is None:

            rain_values.append(rain)

        elif rain_window[0] <= hour < rain_window[1]:

            rain_values.append(rain)

        else:

            rain_values.append(0.0)

    return pd.DataFrame({
        "hour": hours,
        "temp_c": temperature.values,
        "rain_mm": rain_values
    })


# --------------------------------------------------
# 12. FORECAST DEMAND
# --------------------------------------------------

def forecast_demand(
    restaurant_id: str,
    date: str,
    weather: dict = None
):

    bundle, history = _load()

    weather = weather or {}

    date = pd.Timestamp(date).normalize()

    if restaurant_id not in bundle["rest_map"]:

        raise ValueError(
            f"Unknown restaurant_id: {restaurant_id}. "
            f"Available: {list(bundle['rest_map'])}"
        )

    hours = bundle["hours"]

    weather_df = _hourly_weather(
        weather,
        hours,
        bundle["typical_temp"]
    )

    normal_weather = pd.DataFrame({
        "hour": hours,

        "temp_c": [
            bundle["typical_temp"][h]
            for h in hours
        ],

        "rain_mm": 0.0
    })

    holiday = (
        int(weather["is_holiday"])
        if "is_holiday" in weather
        else is_holiday(date)
    )

    rows = []

    for dish, dish_id in bundle["dish_map"].items():

        key = (restaurant_id, dish)

        for hour in hours:

            series = history.get(
                key + (hour,)
            )

            if series is None:
                raise ValueError(
                    f"No historical data for {key}, hour {hour}"
                )

            lag1, lag7, roll, baseline = (
                _history_features(series, date)
            )

            rows.append({
                "dish": dish,
                "hour": hour,
                "dish_id": dish_id,
                "lag_1d": lag1,
                "lag_7d": lag7,
                "roll_7d": roll,
                "baseline_qty": baseline
            })

    base_df = pd.DataFrame(rows)

    base_df["dow"] = date.dayofweek

    base_df["is_weekend"] = int(
        date.dayofweek >= 5
    )

    base_df["is_holiday"] = holiday

    base_df["restaurant_code"] = (
        bundle["rest_map"][restaurant_id]
    )

    # Prediction helper.
    def predict(weather_input):

        x = base_df.merge(
            weather_input,
            on="hour",
            how="left"
        )

        predictions = bundle["model"].predict(
            x[bundle["features"]]
        )

        return np.clip(
            predictions,
            0,
            None
        )

    predicted = predict(weather_df)

    normal_predicted = predict(normal_weather)

    result = base_df[
        ["dish", "hour", "baseline_qty"]
    ].copy()

    result["predicted_qty"] = predicted

    result["normal_weather_qty"] = normal_predicted

    result["pct_change_vs_normal"] = (
        (
            result["predicted_qty"]
            - result["baseline_qty"]
        )
        / result["baseline_qty"].clip(lower=0.5)
    ) * 100

    result["weather_impact_pct"] = (
        (
            result["predicted_qty"]
            - result["normal_weather_qty"]
        )
        / result["normal_weather_qty"].clip(lower=0.5)
    ) * 100

    columns = [
        "dish",
        "hour",
        "predicted_qty",
        "baseline_qty",
        "pct_change_vs_normal",
        "normal_weather_qty",
        "weather_impact_pct"
    ]

    return (
        result[columns]
        .round(2)
        .sort_values(["dish", "hour"])
        .reset_index(drop=True)
    )


# --------------------------------------------------
# 13. DAILY SUMMARY
# --------------------------------------------------

def daily_summary(forecast_df):

    grouped = forecast_df.groupby("dish")

    summary = grouped.agg(
        predicted_total=("predicted_qty", "sum"),

        baseline_total=("baseline_qty", "sum"),

        normal_weather_total=(
            "normal_weather_qty", "sum"
        )
    ).reset_index()

    summary["pct_change_vs_normal"] = (
        (
            summary["predicted_total"]
            - summary["baseline_total"]
        )
        / summary["baseline_total"].clip(lower=0.5)
    ) * 100

    summary["weather_impact_pct"] = (
        (
            summary["predicted_total"]
            - summary["normal_weather_total"]
        )
        / summary["normal_weather_total"].clip(lower=0.5)
    ) * 100

    peak_indices = grouped["predicted_qty"].idxmax()

    peak_hours = forecast_df.loc[
        peak_indices,
        ["dish", "hour"]
    ].rename(
        columns={"hour": "peak_hour"}
    )

    summary = summary.merge(
        peak_hours,
        on="dish"
    )

    return (
        summary.round(2)
        .sort_values(
            "pct_change_vs_normal",
            ascending=False
        )
        .reset_index(drop=True)
    )


# --------------------------------------------------
# 14. TEST THE COMPLETE MODULE
# --------------------------------------------------

if __name__ == "__main__":

    # Train and save model.
    train()

    # Forecast next day after the last available data.
    orders = load_orders()

    last_date = orders["date"].max()

    tomorrow = last_date + pd.Timedelta(days=1)

    print(
        f"\nForecast date: {tomorrow.date()}"
    )

    # Example rainy weather.
    rainy_weather = {
        "temp_c": 24,
        "rain_mm": 6,
        "rain_hours": (15, 21)
    }

    # Generate forecast.
    forecast = forecast_demand(
        restaurant_id="R001",
        date=str(tomorrow.date()),
        weather=rainy_weather
    )

    print("\n========== HOURLY FORECAST ==========")

    print(
        forecast.to_string(index=False)
    )

    print("\n========== DAILY SUMMARY ==========")

    print(
        daily_summary(forecast).to_string(index=False)
    )

    print("\n========== FEATURE IMPORTANCE ==========")

    print(
        feature_importance().to_string(index=False)
    )

    print("\nForecasting completed successfully!")