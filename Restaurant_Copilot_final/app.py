"""
Restaurant Demand Copilot: Streamlit dashboard (Track 3).

Run from the Restaurant_Copilot folder:
    pip install -r requirements.txt
    python track1/generate_data.py      # only if data/*.csv are missing
    python track1/forecasting.py        # trains models/demand_model.joblib
    streamlit run app.py

All data is SYNTHETIC. The dashboard only wires together the Track 1 and Track 2 modules and adds
KPIs, charts, a student-deals view, a business-impact model and an optional live Swiggy MCP panel.
"""
import math
import os
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "track1"))
sys.path.insert(0, str(ROOT / "track2"))

from forecasting import load_orders                      # noqa: E402
from inventory import stock_check, load_inventory, load_recipes   # noqa: E402
from waste_prediction import predict_waste                # noqa: E402
from promotions import recommend_promotion                # noqa: E402
import chatbot                                            # noqa: E402
from forecasting import MODEL_PATH, train                 # noqa: E402

if not MODEL_PATH.exists():
    with st.spinner("First launch: training the demand model (about 10 seconds)..."):
        train(save=True, verbose=False)

def _stretch():
    """Newer Streamlit uses width='stretch'; older versions use use_container_width=True."""
    try:
        major, minor = (int(x) for x in st.__version__.split(".")[:2])
    except Exception:
        return {"use_container_width": True}
    return {"width": "stretch"} if (major, minor) >= (1, 50) else {"use_container_width": True}


STRETCH = _stretch()
ACCENT, TEAL, GREY, RED, INK = "#FF5200", "#1BA672", "#93959F", "#D43D3D", "#282C3F"
BRIDGE_URL = os.environ.get("SWIGGY_BRIDGE", "http://localhost:3000")

st.set_page_config(page_title="Restaurant Demand Copilot", page_icon="🍽️", layout="wide")
st.markdown(
    f"""
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap');
      html, body, .stApp {{font-family: 'Gilroy', 'Proxima Nova', 'Inter', system-ui, sans-serif; color: {INK};}}
      .block-container {{padding-top: 1.2rem; max-width: 1280px;}}
      [data-testid="stSidebar"] {{background: #FDF5EE; border-right: 1px solid #E9E9EB;}}
      .hero {{background: #fff; border: 1px solid #E9E9EB; border-left: 8px solid {ACCENT}; border-radius: 16px;
              padding: 18px 22px; margin-bottom: 14px; box-shadow: 0 2px 10px rgba(40,44,63,.06);}}
      .hero .tag {{display: inline-block; background: #FFEDE3; color: #C23E00; font-weight: 800; font-size: .72rem;
                   letter-spacing: .06em; padding: 3px 10px; border-radius: 999px; margin-bottom: 8px;}}
      .hero h1 {{margin: 0; font-size: 1.8rem; font-weight: 800; letter-spacing: -.5px; color: {INK};}}
      .hero p {{margin: 4px 0 0; color: #686B78; font-size: 1rem;}}
      [data-testid="stMetric"] {{background: #fff; border: 1px solid #E9E9EB; border-radius: 16px; padding: 14px 16px;
                                box-shadow: 0 2px 8px rgba(40,44,63,.05);}}
      [data-testid="stMetricLabel"] {{color: #686B78;}}
      .stTabs [data-baseweb="tab-list"] {{gap: 6px; border-bottom: 1px solid #E9E9EB;}}
      .stTabs [data-baseweb="tab"] {{font-weight: 700; color: #686B78;}}
      .stTabs [aria-selected="true"] {{color: #C23E00;}}
      .stTabs [data-baseweb="tab-highlight"] {{background-color: {ACCENT};}}
      .stButton > button, .stDownloadButton > button {{border-radius: 12px; font-weight: 700; border: 1px solid {ACCENT};
                                                       color: #C23E00; background: #fff;}}
      .stButton > button:hover, .stDownloadButton > button:hover {{background: {ACCENT}; color: #fff;}}
      .pill {{display: inline-block; border-radius: 999px; padding: 2px 10px; font-size: .78rem; font-weight: 700;}}
      .deal {{border: 1px solid #E9E9EB; border-radius: 16px; padding: 14px 16px; margin-bottom: 10px; background: #fff;
              box-shadow: 0 2px 8px rgba(40,44,63,.05);}}
      .deal b {{font-size: 1.02rem;}}
      .muted {{color: #686B78; font-size: .85rem;}}
    </style>
    <div class="hero">
      <span class="tag">FOR RESTAURANT PARTNERS</span>
      <h1>Restaurant Demand Copilot</h1>
      <p>For restaurants near campuses: know what students will order, prep the right quantity,
         restock in time, and turn surplus into student deals.</p>
    </div>
    """,
    unsafe_allow_html=True,
)


# ------------------------------------------------------------------ data helpers
@st.cache_data(show_spinner=False)
def get_orders() -> pd.DataFrame:
    return load_orders()


@st.cache_data(show_spinner=False)
def dish_economics(rid: str) -> pd.DataFrame:
    """Average selling price (last 30 days) and ingredient cost per portion for each dish."""
    orders = get_orders()
    last = orders[orders["date"] > orders["date"].max() - pd.Timedelta(days=30)]
    price = last[last["restaurant_id"] == rid].groupby("dish")["price"].mean().rename("price")
    inv = load_inventory(rid)[["ingredient", "cost_per_unit"]]
    cost = (load_recipes().merge(inv, on="ingredient", how="left")
            .assign(c=lambda d: d["qty_per_portion"] * d["cost_per_unit"].fillna(0))
            .groupby("dish")["c"].sum().rename("food_cost"))
    return pd.concat([price, cost], axis=1).reset_index()


@st.cache_data(show_spinner="Forecasting demand...")
def run_stock_check(rid, date_str, temp, rain, rain_from, rain_to, fest):
    weather = {"temp_c": float(temp), "rain_mm": float(rain)}
    if rain > 0:
        weather["rain_hours"] = (int(rain_from), int(rain_to))
    if fest:
        weather["is_holiday"] = 1
    return stock_check(rid, date_str, weather)


def demand_label(predicted, baseline):
    if predicted < baseline * 0.9:
        return "Low"
    if predicted > baseline * 1.1:
        return "High"
    return "Medium"


def inr(x):
    return "₹{:,.0f}".format(x)


# ------------------------------------------------------------------ sidebar
orders = get_orders()
default_date = (orders["date"].max() + pd.Timedelta(days=1)).date()

with st.sidebar:
    st.header("Scenario")
    rid = st.selectbox("Restaurant (sample)", sorted(orders["restaurant_id"].unique()))
    date = st.date_input("Forecast date", value=default_date)
    preset = st.radio("Weather", ["Normal day", "Rainy evening", "Heatwave", "Custom"], index=1)
    presets = {"Normal day": (28.0, 0.0, 15, 21), "Rainy evening": (24.0, 6.0, 15, 21), "Heatwave": (38.0, 0.0, 15, 21)}
    temp, rain, rain_from, rain_to = presets.get(preset, (28.0, 0.0, 15, 21))
    if preset == "Custom":
        temp = st.slider("High temperature (°C)", 10, 45, 28)
        rain = st.slider("Rain (mm per hour)", 0.0, 30.0, 0.0, 0.5)
        if rain > 0:
            rain_from, rain_to = st.slider("Rain window (hour of day)", 10, 22, (15, 21))
    fest = st.checkbox("Festival, match day or campus fest", value=False)
    st.caption(f"Temperature {temp:.0f} °C, rain {rain:.1f} mm/h"
               + (f" from {rain_from}:00 to {rain_to}:00" if rain > 0 else ""))
    st.divider()
    st.caption("Data is synthetic. Real Swiggy partner data would replace it in a pilot.")

model_hint = ("The demand model is missing. From the Restaurant_Copilot folder run:\n\n"
              "`python track1/generate_data.py` (if data is missing) then `python track1/forecasting.py`")
try:
    res = run_stock_check(rid, str(date), temp, rain, rain_from, rain_to, fest)
except FileNotFoundError:
    st.error(model_hint)
    st.stop()

forecast, summary = res["forecast"], res["summary"]
shortage, reorder, overstock = res["shortage"], res["reorder"], res["overstock"]
econ = dish_economics(rid)

# Waste and lost sales: "usual prep" (4-week average) versus the copilot's recommended prep.
plan = summary.merge(econ, on="dish", how="left")
plan["predicted"] = plan["predicted_total"].apply(math.ceil)
plan["usual_prep"] = plan["baseline_total"].round().astype(int)
plan["demand"] = [demand_label(p, b) for p, b in zip(plan["predicted"], plan["baseline_total"])]


plan["waste_usual"] = plan["usual_prep"] - plan["predicted"]
plan["waste_usual"] = plan["waste_usual"].clip(lower=0)
plan["lost_usual"] = (plan["predicted"] - plan["usual_prep"]).clip(lower=0)
plan["waste_cost_usual"] = plan["waste_usual"] * plan["food_cost"].fillna(0)
plan["lost_revenue_usual"] = plan["lost_usual"] * plan["price"].fillna(0)

# ------------------------------------------------------------------ KPIs
total_pred, total_base = summary["predicted_total"].sum(), summary["baseline_total"].sum()
hourly = forecast.groupby("hour")[["predicted_qty", "baseline_qty"]].sum().reset_index()
peak_hour = int(hourly.loc[hourly["predicted_qty"].idxmax(), "hour"])
n_short = int((shortage["status"] == "SHORTAGE").sum())
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Portions forecast", f"{total_pred:,.0f}", f"{(total_pred / total_base - 1) * 100:+.1f}% vs usual")
k2.metric("Peak hour", f"{peak_hour}:00")
k3.metric("Ingredients short", n_short, "order now" if n_short else "all covered", delta_color="inverse" if n_short else "off")
k4.metric("Reorder cost", inr(reorder["est_cost"].sum()) if len(reorder) else "₹0")
k5.metric("Surplus at risk", inr(overstock["at_risk_value"].sum()) if len(overstock) else "₹0")

tab_over, tab_dem, tab_stock, tab_waste, tab_deals, tab_chat, tab_impact, tab_mcp = st.tabs(
    ["Overview", "Demand", "Stock and reorder", "Waste and promos", "Student deals", "Ask Copilot",
     "Business impact", "Swiggy MCP"])

# ------------------------------------------------------------------ Overview
with tab_over:
    c1, c2 = st.columns([3, 2])
    with c1:
        st.subheader("Demand by hour")
        long = hourly.melt("hour", var_name="series", value_name="portions")
        long["series"] = long["series"].map({"predicted_qty": "Forecast", "baseline_qty": "Usual (4-week average)"})
        line = (alt.Chart(long).mark_line(point=True, strokeWidth=3)
                .encode(x=alt.X("hour:O", title="Hour of day"), y=alt.Y("portions:Q", title="Portions"),
                        color=alt.Color("series:N", scale=alt.Scale(range=[ACCENT, GREY]), legend=alt.Legend(title=None, orient="top")),
                        strokeDash=alt.condition(alt.datum.series == "Forecast", alt.value([1, 0]), alt.value([5, 4])),
                        tooltip=["series", "hour", alt.Tooltip("portions:Q", format=".1f")]))
        st.altair_chart(line, **STRETCH)
    with c2:
        st.subheader("Why: weather effect by dish")
        wi = summary.sort_values("weather_impact_pct")
        bars = (alt.Chart(wi).mark_bar()
                .encode(x=alt.X("weather_impact_pct:Q", title="Weather impact on demand (%)"),
                        y=alt.Y("dish:N", sort=None, title=None),
                        color=alt.condition(alt.datum.weather_impact_pct > 0, alt.value(TEAL), alt.value(RED)),
                        tooltip=["dish", alt.Tooltip("weather_impact_pct:Q", format="+.1f")]))
        st.altair_chart(bars, **STRETCH)
    st.subheader("Forecast by dish and hour")
    stack = (alt.Chart(forecast).mark_bar()
             .encode(x=alt.X("hour:O", title="Hour of day"), y=alt.Y("sum(predicted_qty):Q", title="Portions"),
                     color=alt.Color("dish:N", legend=alt.Legend(title=None, orient="right")),
                     tooltip=["dish", "hour", alt.Tooltip("predicted_qty:Q", format=".1f")]))
    st.altair_chart(stack, **STRETCH)

# ------------------------------------------------------------------ Demand
with tab_dem:
    st.subheader("Daily forecast by dish")
    show = summary[["dish", "predicted_total", "baseline_total", "pct_change_vs_normal", "weather_impact_pct", "peak_hour"]]
    st.dataframe(show, hide_index=True, **STRETCH, column_config={
        "dish": "Dish", "predicted_total": st.column_config.NumberColumn("Forecast", format="%.0f"),
        "baseline_total": st.column_config.NumberColumn("Usual", format="%.0f"),
        "pct_change_vs_normal": st.column_config.NumberColumn("Change vs usual %", format="%+.1f"),
        "weather_impact_pct": st.column_config.NumberColumn("Weather effect %", format="%+.1f"),
        "peak_hour": st.column_config.NumberColumn("Peak hour", format="%d:00")})
    dish = st.selectbox("Dish detail", summary["dish"])
    d = forecast[forecast["dish"] == dish][["hour", "predicted_qty", "baseline_qty", "normal_weather_qty"]]
    dl = d.melt("hour", var_name="series", value_name="portions")
    dl["series"] = dl["series"].map({"predicted_qty": "Forecast", "baseline_qty": "Usual", "normal_weather_qty": "Forecast if weather were normal"})
    st.altair_chart(alt.Chart(dl).mark_line(point=True, strokeWidth=2.5)
                    .encode(x=alt.X("hour:O", title="Hour of day"), y=alt.Y("portions:Q", title="Portions"),
                            color=alt.Color("series:N", scale=alt.Scale(range=[ACCENT, GREY, TEAL]), legend=alt.Legend(title=None, orient="top")),
                            tooltip=["series", "hour", alt.Tooltip("portions:Q", format=".1f")]),
                    **STRETCH)

# ------------------------------------------------------------------ Stock and reorder
with tab_stock:
    a, b = st.columns([3, 2])
    with a:
        st.subheader("Ingredient check against forecast")
        cols = ["ingredient", "unit", "required_with_buffer", "in_stock", "shortage", "status", "days_to_expiry"]
        shown = shortage[cols].copy()
        shown["ingredient"] = shown["ingredient"].str.replace("_", " ")
        order_key = {"SHORTAGE": 0, "LOW": 1, "OK": 2}
        shown = shown.sort_values("status", key=lambda s: s.map(order_key).fillna(3))

        def paint(row):
            colour = {"SHORTAGE": "#fde4df", "LOW": "#fff3d6"}.get(row["status"], "")
            return [f"background-color: {colour}" if colour else ""] * len(row)
        st.dataframe(shown.style.apply(paint, axis=1).format({"required_with_buffer": "{:.1f}", "in_stock": "{:.1f}", "shortage": "{:.1f}"}),
                     hide_index=True, **STRETCH)
    with b:
        st.subheader("Reorder list")
        if len(reorder):
            st.metric("Estimated reorder cost", inr(reorder["est_cost"].sum()))
            st.dataframe(reorder[["ingredient", "unit", "order_qty", "est_cost", "urgency"]].assign(
                ingredient=reorder["ingredient"].str.replace("_", " ")), hide_index=True, **STRETCH)
            st.download_button("Download reorder list (CSV)", reorder.to_csv(index=False), file_name=f"reorder_{rid}_{date}.csv", mime="text/csv")
        else:
            st.success("Nothing to reorder for this scenario.")
    st.subheader("Surplus at risk of expiring")
    if len(overstock):
        st.dataframe(overstock[["ingredient", "unit", "in_stock", "days_to_expiry", "at_risk_qty", "at_risk_value", "dishes_to_push"]].assign(
                         ingredient=overstock["ingredient"].str.replace("_", " ")),
                     hide_index=True, **STRETCH)
    else:
        st.info("No ingredient is likely to expire unused.")

# ------------------------------------------------------------------ Waste and promos
with tab_waste:
    st.subheader("Prep quantity: usual versus copilot")
    st.caption("Usual prep is the 4-week average for the same weekday. Edit the prepared quantity to test your own plan.")
    editor_key = f"prep_{rid}_{date}_{preset}_{temp}_{rain}_{fest}"
    prep_df = plan[["dish", "usual_prep", "predicted", "demand"]].rename(columns={"usual_prep": "prepared", "predicted": "copilot_prep"})
    edited = st.data_editor(prep_df, key=editor_key, hide_index=True, **STRETCH,
                            disabled=["dish", "copilot_prep", "demand"],
                            column_config={"dish": "Dish", "prepared": st.column_config.NumberColumn("Your prep", min_value=0, step=1),
                                           "copilot_prep": st.column_config.NumberColumn("Copilot prep"), "demand": "Demand"})
    rows, promo_rows = [], []
    rainy = "rainy" if rain > 0 else "normal"
    for _, r in edited.iterrows():
        w = predict_waste(r["dish"], int(r["prepared"]), int(r["copilot_prep"]))
        e = plan.loc[plan["dish"] == r["dish"]].iloc[0]
        rows.append({"Dish": r["dish"], "Your prep": int(r["prepared"]), "Forecast sales": int(r["copilot_prep"]),
                     "Expected waste": w["expected_waste"], "Waste %": w["waste_percentage"], "Advice": w["recommendation"],
                     "Waste cost": w["expected_waste"] * (e["food_cost"] if pd.notna(e["food_cost"]) else 0),
                     "Short by": max(0, int(r["copilot_prep"]) - int(r["prepared"]))})
        promo = recommend_promotion(rainy, r["demand"], r["dish"])
        promo_rows.append({"Dish": r["dish"], "Demand": r["demand"], "Promotion": promo["recommended_promotion"]})
    wdf = pd.DataFrame(rows)
    m1, m2, m3 = st.columns(3)
    m1.metric("Expected waste (portions)", int(wdf["Expected waste"].sum()))
    m2.metric("Waste cost at ingredient cost", inr(wdf["Waste cost"].sum()))
    m3.metric("Portions short (lost sales)", int(wdf["Short by"].sum()))
    st.dataframe(wdf, hide_index=True, **STRETCH, column_config={
        "Waste %": st.column_config.NumberColumn(format="%.1f"), "Waste cost": st.column_config.NumberColumn(format="₹%.0f")})
    st.subheader("Promotion suggestions")
    st.dataframe(pd.DataFrame(promo_rows), hide_index=True, **STRETCH)

# ------------------------------------------------------------------ Student deals
with tab_deals:
    st.subheader("Turn surplus into student deals")
    st.caption("Proposed feature: dishes that use soon-to-expire stock, or that are forecast to be slow, become time-boxed offers "
               "for students verified through Swiggy Student Rewards. Rules below are editable proposals, not Swiggy policy.")
    c1, c2 = st.columns(2)
    disc_expiry = c1.slider("Discount on dishes using expiring stock (%)", 5, 40, 15, 5)
    disc_slow = c2.slider("Discount on slow dishes (%)", 5, 40, 10, 5)
    deals = {}
    for _, o in overstock.iterrows():
        for dish_name in [x.strip() for x in str(o["dishes_to_push"]).split(",") if x.strip()]:
            deals.setdefault(dish_name, {"reason": f"{o['ingredient']} expires in {int(o['days_to_expiry'])} day(s)", "pct": disc_expiry})
    for _, p in plan[plan["demand"] == "Low"].iterrows():
        deals.setdefault(p["dish"], {"reason": f"forecast {abs((p['predicted'] / p['baseline_total'] - 1) * 100):.0f}% below usual", "pct": disc_slow})
    if not deals:
        st.info("No deals needed in this scenario. Demand is healthy and nothing is about to expire.")
    out_rows = []
    for dish_name, info in deals.items():
        dd = forecast[(forecast["dish"] == dish_name) & (forecast["hour"].between(12, 21))].sort_values("hour")
        if len(dd) >= 2:
            win = dd.assign(s=dd["predicted_qty"].rolling(2).sum()).dropna().sort_values("s").iloc[0]["hour"]
            window = f"{int(win) - 1}:00 to {int(win) + 1}:00"
        else:
            window = "evening"
        price = econ.loc[econ["dish"] == dish_name, "price"]
        price = float(price.iloc[0]) if len(price) else 0
        st.markdown(f"<div class='deal'><b>{dish_name}</b> "
                    f"<span class='pill' style='background:#fff0e6;color:{ACCENT}'>{info['pct']}% off for verified students</span><br>"
                    f"<span class='muted'>Why: {info['reason']}. Best window: {window}. List price about {inr(price)}.</span></div>",
                    unsafe_allow_html=True)
        out_rows.append({"dish": dish_name, "reason": info["reason"], "discount_pct": info["pct"], "window": window,
                         "list_price": round(price), "deal_price": round(price * (1 - info["pct"] / 100))})
    if out_rows:
        st.download_button("Download deals (CSV)", pd.DataFrame(out_rows).to_csv(index=False), file_name=f"student_deals_{rid}_{date}.csv", mime="text/csv")
    st.markdown("**What the student sees (prototype screen)**")
    _, phone, _ = st.columns([1, 1.2, 1])
    with phone:
        cards = ""
        for r_ in out_rows:
            end = r_["window"].split(" to ")[-1]
            cards += (f"<div style='border:1px solid #ececec;border-radius:14px;padding:12px 14px;margin-bottom:10px;background:#fff'>"
                      f"<b>{r_['dish']}</b><br><span class='muted'>Restaurant {rid} · near campus</span><br>"
                      f"<span style='font-size:1.25rem;font-weight:800;color:{ACCENT}'>{inr(r_['deal_price'])}</span> "
                      f"<span class='muted'><s>{inr(r_['list_price'])}</s></span> "
                      f"<span class='pill' style='background:#fff0e6;color:{ACCENT}'>{r_['discount_pct']}% off</span><br>"
                      f"<span class='muted'>Ends at {end} · verified students only</span></div>")
        if not cards:
            cards = "<div class='muted'>No deals right now. Check back later.</div>"
        st.markdown(f"<div style='border:2px solid #282C3F;border-radius:28px;padding:16px;background:#f7f7f7'>"
                    f"<div style='font-weight:800;margin-bottom:10px'>Surplus deals near campus</div>{cards}</div>",
                    unsafe_allow_html=True)
    st.caption("Concept screen for the demo. In production this row would sit inside the Swiggy app for Student Rewards members.")

# ------------------------------------------------------------------ Ask Copilot
chat_data = {}
for _, r in plan.iterrows():
    prepared = int(r["usual_prep"])
    chat_data[r["dish"]] = {"prepared": prepared, "sold": int(r["predicted"]), "waste": max(0, prepared - int(r["predicted"])), "demand": r["demand"]}
chatbot.restaurant_data = chat_data


def copilot_answer(q: str) -> str:
    low = q.lower()
    if any(w in low for w in ("stock", "short", "reorder", "order now", "ingredient", "buy")):
        if len(reorder):
            top = reorder.sort_values("est_cost", ascending=False).head(3)
            items = ", ".join(f"{r.ingredient.replace('_', ' ')} ({r.order_qty:g} {r.unit})" for r in top.itertuples())
            return f"{len(reorder)} ingredients need ordering, about {inr(reorder['est_cost'].sum())} in total. Biggest: {items}."
        return "Stock covers the forecast. Nothing to reorder."
    if any(w in low for w in ("rain", "weather", "heat", "why")):
        up, down = summary.sort_values("weather_impact_pct").iloc[-1], summary.sort_values("weather_impact_pct").iloc[0]
        return (f"Weather lifts {up['dish']} by {up['weather_impact_pct']:+.0f}% and pulls {down['dish']} to "
                f"{down['weather_impact_pct']:+.0f}% compared with a normal dry day.")
    if "waste" in low or "leftover" in low:
        worst = max(chat_data, key=lambda d: chat_data[d]["waste"])
        if chat_data[worst]["waste"] <= 0:
            short = [d for d, v in chat_data.items() if v["sold"] > v["prepared"]]
            return ("No dish is expected to have leftovers if you prep as usual. The risk is the other way: "
                    + (", ".join(short[:3]) + " may run out." if short else "none either."))
        return (f"{worst} has the highest expected waste: {chat_data[worst]['waste']} unsold portions "
                f"if you prep as usual. Prepare about {chat_data[worst]['sold']} instead.")
    if "deal" in low or "student" in low:
        return "See the Student deals tab: expiring stock and slow dishes become time-boxed offers for verified students."
    if any(w in low for w in ("forecast", "busy", "peak", "how many")):
        return f"About {total_pred:,.0f} portions expected, {(total_pred / total_base - 1) * 100:+.0f}% versus usual. Peak at {peak_hour}:00."
    return chatbot.chatbot_response(q)


with tab_chat:
    st.subheader("Ask the Copilot")
    st.caption("Try: What is the waste risk? Which ingredients should I order? Why is demand up? Which promotion should I run?")
    if "chat" not in st.session_state:
        st.session_state.chat = []
    for who, text in st.session_state.chat:
        st.chat_message(who).write(text)
    q = st.chat_input("Ask about demand, stock, waste or promotions")
    if q:
        st.session_state.chat.append(("user", q))
        st.session_state.chat.append(("assistant", copilot_answer(q)))
        st.rerun()

# ------------------------------------------------------------------ Business impact
def effect(summary_df, restaurant):
    """Daily ingredient waste cost and lost sales if the restaurant preps its usual (4-week average) quantity."""
    e = summary_df.merge(dish_economics(restaurant), on="dish", how="left")
    pred = e["predicted_total"].apply(math.ceil)
    usual = e["baseline_total"].round()
    waste = ((usual - pred).clip(lower=0) * e["food_cost"].fillna(0)).sum()
    lost = ((pred - usual).clip(lower=0) * e["price"].fillna(0)).sum()
    return float(waste), float(lost)


with tab_impact:
    st.subheader("What a pilot could be worth")
    st.caption("A transparent calculator on synthetic data. The daily effect is averaged over a mix of normal, rainy, hot and festival days. Change any assumption.")
    m1, m2, m3 = st.columns(3)
    rain_share = m1.slider("Rainy days (%)", 0, 60, 20, 5)
    hot_share = m2.slider("Hot days (%)", 0, 60, 15, 5)
    fest_share = m3.slider("Festival or match days (%)", 0, 30, 10, 5)
    normal_share = max(0, 100 - rain_share - hot_share - fest_share)
    mix = [("Normal day", normal_share, (28.0, 0.0, 15, 21, False)),
           ("Rainy evening", rain_share, (24.0, 6.0, 15, 21, False)),
           ("Heatwave", hot_share, (38.0, 0.0, 15, 21, False)),
           ("Festival or match day", fest_share, (28.0, 0.0, 15, 21, True))]
    table, avg_waste, avg_lost = [], 0.0, 0.0
    for name, share, (t_, r_, rf_, rt_, f_) in mix:
        r_res = run_stock_check(rid, str(date), t_, r_, rf_, rt_, f_)
        w_, l_ = effect(r_res["summary"], rid)
        avg_waste += w_ * share / 100
        avg_lost += l_ * share / 100
        table.append({"Scenario": name, "Share of days %": share, "Waste if prep is usual (₹/day)": round(w_), "Sales missed if prep is usual (₹/day)": round(l_)})
    st.dataframe(pd.DataFrame(table), hide_index=True, **STRETCH)
    a1, a2, a3, a4 = st.columns(4)
    pilot_restaurants = a1.number_input("Pilot restaurants", 5, 2000, 50, 5)
    days = a2.number_input("Days per month", 20, 31, 30)
    capture = a3.slider("Share of the effect captured (%)", 10, 100, 50, 10)
    commission = a4.slider("Swiggy commission on recovered orders (%)", 10, 30, 20)
    f = capture / 100
    waste_month = avg_waste * f * days * pilot_restaurants
    sales_month = avg_lost * f * days * pilot_restaurants
    swiggy_month = sales_month * commission / 100
    st.caption(f"Averaged over the mix, one restaurant wastes about {inr(avg_waste)} of ingredients and misses about {inr(avg_lost)} of sales per day when it preps as usual.")
    i1, i2, i3 = st.columns(3)
    i1.metric("Ingredient waste avoided per month", inr(waste_month))
    i2.metric("Extra order value (GOV) per month", inr(sales_month))
    i3.metric("Swiggy commission on that", inr(swiggy_month))
    st.markdown("**How the copilot helps each side**")
    st.markdown("- **Restaurants:** less waste, fewer stock-outs, one reorder list instead of guesswork.\n"
                "- **Students:** cheaper food through surplus deals, and dishes they want are actually available.\n"
                "- **Swiggy:** more fulfilled orders, stickier restaurant partners, and a new student-deals channel.")
    st.warning("Synthetic data: these numbers show the method. Validate with real partner data and owner interviews before quoting them.")

# ------------------------------------------------------------------ Swiggy MCP
MCP_QUERY = {"basmati_rice": "basmati rice", "tea_leaves": "tea powder", "gram_flour": "besan", "cooking_oil": "sunflower oil",
             "ice_cream_mix": "ice cream", "cold_drink_bottle": "cold drink", "cream": "fresh cream"}
with tab_mcp:
    st.subheader("Live Swiggy MCP: price the reorder list on Instamart")
    st.caption("Uses a small local bridge that logs in to Swiggy MCP and makes read-only calls (search only). "
               "Placing orders is disabled in this prototype.")
    status = None
    try:
        import requests
        status = requests.get(f"{BRIDGE_URL}/api/status", timeout=2).json()
    except Exception:
        status = None
    if status is None:
        st.info(f"Bridge not running at {BRIDGE_URL}. Start it with `node server.mjs` in the swiggy-bridge folder, then reload this page.")
    elif not status.get("loggedIn"):
        st.warning(f"Bridge is running but not connected. Open {BRIDGE_URL}/auth/login, log in with your Swiggy phone number and OTP, then come back.")
    else:
        st.success("Connected to Swiggy MCP through the local bridge.")
    items = reorder if len(reorder) else shortage
    st.write("Ingredients to price:", ", ".join(items["ingredient"].head(10)) if len(items) else "none")
    go = st.button("Fetch live Instamart prices", disabled=not (status and status.get("loggedIn")) or not len(items))
    if go:
        payload = {"diet": "veg", "items": [{"id": ing, "query": MCP_QUERY.get(ing, ing.replace("_", " "))} for ing in items["ingredient"].head(10)]}
        try:
            import requests
            out = requests.post(f"{BRIDGE_URL}/api/kit", json=payload, timeout=90)
            data = out.json()
            if out.status_code != 200:
                st.error(data.get("error", f"Bridge error {out.status_code}"))
            else:
                cost = shortage.set_index("ingredient")[["unit", "cost_per_unit"]]
                table = []
                for ing in items["ingredient"].head(10):
                    live = data["items"].get(ing, {})
                    table.append({"Ingredient": ing, "Your cost per unit": cost.loc[ing, "cost_per_unit"] if ing in cost.index else None,
                                  "Unit": cost.loc[ing, "unit"] if ing in cost.index else None,
                                  "Live Instamart product": live.get("n") if live.get("found") else "not found",
                                  "Live pack price (₹)": live.get("p") if live.get("found") else None})
                st.dataframe(pd.DataFrame(table), hide_index=True, **STRETCH)
                st.caption("Pack sizes differ from your unit cost, so compare direction, not exact values.")
                st.markdown("**MCP calls made**")
                st.code("\n".join(f"{c['server']:10s} {c['tool']:20s} {c.get('summary') or c.get('error', '')}" for c in data.get("calls", [])))
                if data.get("restaurants"):
                    st.markdown("**Restaurants open near the connected address (Food MCP):** " + ", ".join(data["restaurants"]))
        except Exception as e:  # network or JSON problem
            st.error(f"Could not reach the bridge: {e}")
    st.button("Send reorder to Instamart (production only)", disabled=True,
              help="In production this would call update_cart and, after the owner confirms, checkout. Disabled here on purpose.")
