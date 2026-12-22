# Restaurant Demand Copilot: dashboard (Track 3)

## Run
```
pip install -r requirements.txt
python track1/forecasting.py          # trains the model (about 10 seconds). Run once.
streamlit run app.py
```
If `track1/data/*.csv` are missing, run `python track1/generate_data.py` first.

## One fix included
`track1/forecasting.py` had `def load_orders():` pasted twice, which is a syntax error, so the file would not import.
It is fixed here (one clean `load_orders()` that reads `data/orders.csv`). Tell the Track 1 owner to use this version.

## Tabs
Overview (KPIs, hourly demand, weather effect) | Demand | Stock and reorder | Waste and promos (editable prep) |
Student deals (proposed feature built from surplus and slow dishes) | Ask Copilot | Business impact (editable calculator) | Swiggy MCP

## Swiggy MCP tab (optional, live, read-only)
```
cd swiggy-bridge
npm install
npm start                      # then open http://localhost:3000 and click Connect Swiggy (phone and OTP)
```
Keep it running, reload the dashboard, open the Swiggy MCP tab, press Fetch live Instamart prices.
Tokens are saved in `swiggy-bridge/.swiggy-session.json`: do not share it. Ordering, checkout and booking tools are blocked.

## Be upfront in the pitch
Data is synthetic. Business-impact numbers come from an editable calculator, not from Swiggy data.
Do not post the dashboard, video or code publicly without Swiggy's approval.

## Final fixes
- Chatbot answers now come from the forecast (no hardcoded "Pizza"); promotions put demand before weather.
- `main.py` validates inputs and accepts dish names in any case.
- Ingredient names show without underscores.
- The dashboard trains the model on first launch if `track1/models/demand_model.joblib` is missing (about 10 seconds).
- Look follows Swiggy's public brand palette (orange #FF5200, Salt #FDF5EE, charcoal text). No Swiggy logo or fonts are used.
