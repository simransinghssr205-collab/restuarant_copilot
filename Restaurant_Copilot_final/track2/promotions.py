# ==========================================
# RESTAURANT DEMAND COPILOT
# Module: Promotion Recommendations
# File: promotions.py
# ==========================================


def recommend_promotion(weather, demand, dish):
    """Demand decides first; weather only adjusts the advice."""
    weather = str(weather).lower()
    demand = str(demand).lower()
    rainy = weather == "rainy"

    if demand == "high":
        if rainy:
            promotion = "No discount needed. Rain is lifting orders: keep regular pricing and keep delivery capacity ready"
        else:
            promotion = "No discount needed. Maintain regular pricing"
    elif demand == "low":
        if rainy:
            promotion = "Offer free delivery and a 10% discount"
        else:
            promotion = "Offer a 10% discount to increase orders"
    elif rainy:
        promotion = "Offer free delivery or a delivery discount"
    else:
        promotion = "Introduce combo offers to attract customers"

    return {
        "dish": dish,
        "weather": weather,
        "demand": demand,
        "recommended_promotion": promotion,
    }


if __name__ == "__main__":
    for w, d in [("rainy", "high"), ("rainy", "low"), ("normal", "low"), ("normal", "medium")]:
        print(w, d, "->", recommend_promotion(w, d, "Masala Chai")["recommended_promotion"])
