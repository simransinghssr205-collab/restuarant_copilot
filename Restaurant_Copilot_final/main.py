import math
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "track1"))
sys.path.insert(0, str(ROOT / "track2"))

from forecasting import forecast_demand, daily_summary
from waste_prediction import predict_waste
from promotions import recommend_promotion
import chatbot


def ask_number(prompt, low, high):
    while True:
        try:
            value = float(input(prompt))
        except ValueError:
            print("Please enter a number.")
            continue
        if low <= value <= high:
            return value
        print(f"Please enter a value from {low:g} to {high:g}.")


def ask_date(prompt):
    while True:
        text = input(prompt).strip()
        try:
            datetime.strptime(text, "%Y-%m-%d")
            return text
        except ValueError:
            print("Use the format YYYY-MM-DD, for example 2026-12-22.")


def main():
    print("\n====================================")
    print("       RESTAURANT DEMAND COPILOT")
    print("====================================")

    while True:
        restaurant_id = input("\nEnter restaurant ID (R001/R002/R003): ").strip().upper()
        if restaurant_id in ("R001", "R002", "R003"):
            break
        print("Unknown restaurant ID.")
    date = ask_date("Enter forecast date (YYYY-MM-DD): ")
    temp = ask_number("Enter temperature in Celsius: ", -10, 50)
    rain = ask_number("Enter rain intensity in mm/hour (0 if no rain): ", 0, 50)
    weather = {"temp_c": temp, "rain_mm": rain}

    print("\n===== DEMAND FORECASTING =====")
    forecast = forecast_demand(restaurant_id, date, weather)
    summary = daily_summary(forecast)
    print(summary.to_string(index=False))

    chatbot_data = {}
    for _, row in summary.iterrows():
        predicted = math.ceil(row["predicted_total"])
        baseline = row["baseline_total"]
        if predicted < baseline * 0.9:
            demand = "Low"
        elif predicted > baseline * 1.1:
            demand = "High"
        else:
            demand = "Medium"
        chatbot_data[row["dish"]] = {"prepared": predicted, "sold": predicted, "waste": 0, "demand": demand}

    print("\n===== FOOD WASTE PREDICTION =====")
    lookup = {d.lower(): d for d in chatbot_data}
    while True:
        typed = input("\nEnter dish name: ").strip().lower()
        if typed in lookup:
            dish = lookup[typed]
            break
        print("Dish not found. Choose from: " + ", ".join(chatbot_data))
    prepared = int(ask_number("Enter prepared quantity: ", 0, 100000))

    waste_result = predict_waste(dish, prepared, chatbot_data[dish]["sold"])
    for key, value in waste_result.items():
        print(f"{key}: {value}")
    chatbot_data[dish]["prepared"] = prepared
    chatbot_data[dish]["waste"] = waste_result["expected_waste"]

    print("\n===== PROMOTION RECOMMENDATIONS =====")
    demand = chatbot_data[dish]["demand"]
    weather_condition = "rainy" if rain > 0 else "normal"
    promotion_result = recommend_promotion(weather_condition, demand, dish)
    print("Dish:", dish)
    print("Demand:", demand)
    print("Recommended promotion:", promotion_result["recommended_promotion"])

    chatbot.restaurant_data = chatbot_data
    print("\n===== RESTAURANT AI CHATBOT =====")
    print("Ask about food waste, low demand, promotions or the best seller. Type 'exit' to stop.")
    while True:
        question = input("\nYou: ")
        if question.lower() == "exit":
            print("Copilot: Goodbye!")
            break
        print("Copilot:", chatbot.chatbot_response(question))


if __name__ == "__main__":
    main()
