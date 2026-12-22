# BrainBytes: Restaurant Demand Copilot (Swiggy Food for Thought 2.0)

Keep this folder private. Swiggy must approve before anything is shared or published.

## Folder
- `Restaurant_Copilot_final/`  the working prototype (Streamlit dashboard, forecasting model, stock, waste, promos, chatbot, optional Swiggy MCP bridge)
- `docs/BrainBytes_pitch_deck_DRAFT.pdf`  the 5-slide deck. Empty [brackets] must be filled with your campus survey results. The live, editable deck is the Claude artifact.
- `docs/validation_kit_and_video_script.md`  Google Form questions, interview questions, submit checklist, video script

## Run in VS Code
1. Open the `BrainBytes_Final` folder in VS Code, then open a terminal (Ctrl+`).
2. `cd Restaurant_Copilot_final`
3. `python -m venv .venv` then activate it (Windows: `.venv\Scripts\activate`, Mac/Linux: `source .venv/bin/activate`)
4. `pip install -r requirements.txt`
5. `streamlit run app.py` (the first launch trains the model, about 10 seconds)

Optional Swiggy MCP tab: see `Restaurant_Copilot_final/README_DASHBOARD.md` (needs Node.js; the tab works without it).

## Honest notes for the pitch
- Order data is synthetic. Forecast accuracy and business impact numbers are assumptions until the pilot.
- The student deals feature is our proposal, not Swiggy policy.
- Ordering, checkout and booking are blocked in the MCP bridge.
