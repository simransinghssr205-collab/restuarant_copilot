# ==========================================
# RESTAURANT DEMAND COPILOT
# Module: AI Restaurant Chatbot
# File: chatbot.py
# ==========================================
from promotions import recommend_promotion

# Replaced with the real forecast by main.py / app.py. Sample values use real menu dishes.
restaurant_data = {
    "Chicken Biryani": {"prepared": 50, "sold": 35, "waste": 15, "demand": "Medium"},
    "Masala Chai": {"prepared": 30, "sold": 25, "waste": 5, "demand": "Low"},
    "Ice Cream": {"prepared": 40, "sold": 38, "waste": 2, "demand": "High"},
}


def _names(dishes):
    return ", ".join(dishes)


def chatbot_response(question):
    q = question.lower()
    data = restaurant_data
    if not data:
        return "No forecast is loaded yet."

    # Lowest demand
    if any(w in q for w in ("low demand", "lowest demand", "slow", "least", "worst")):
        low = [d for d, v in data.items() if str(v["demand"]).lower() == "low"]
        if low:
            return (f"Low demand: {_names(low)}. Consider a combo offer or a 10% discount.")
        slowest = min(data, key=lambda d: data[d]["sold"])
        return (f"No dish is marked low demand. The slowest is {slowest} with "
                f"{data[slowest]['sold']} portions expected.")

    # Waste
    if "waste" in q or "leftover" in q or "reduce" in q:
        worst = max(data, key=lambda d: data[d]["waste"])
        if data[worst]["waste"] <= 0:
            short = [d for d, v in data.items() if v["sold"] > v["prepared"]]
            tail = f" {_names(short[:3])} may run out." if short else ""
            return "No dish is expected to have leftovers at the planned quantities." + tail
        return (f"{worst} has the highest expected waste: {data[worst]['waste']} unsold portions. "
                f"Prepare about {data[worst]['sold']} instead of {data[worst]['prepared']}.")

    # Promotions
    if any(w in q for w in ("promotion", "promo", "offer", "discount", "deal")):
        low = [d for d, v in data.items() if str(v["demand"]).lower() == "low"]
        if not low:
            return "No dish needs a discount today. Keep regular pricing; combos work for medium-demand dishes."
        return " ".join(
            f"{d}: {recommend_promotion('normal', 'low', d)['recommended_promotion']}." for d in low[:3])

    # Best seller / busiest
    if any(w in q for w in ("best", "most sold", "popular", "top", "high demand", "busiest")):
        best = max(data, key=lambda d: data[d]["sold"])
        return f"{best} is expected to sell the most: {data[best]['sold']} portions."

    return ("Sorry, I couldn't understand that question. "
            "Try asking about food waste, low demand, promotions or the best seller.")


if __name__ == "__main__":
    print("\n===== RESTAURANT AI COPILOT =====\nType 'exit' to stop.")
    while True:
        text = input("\nYou: ")
        if text.lower() == "exit":
            break
        print("Copilot:", chatbot_response(text))
