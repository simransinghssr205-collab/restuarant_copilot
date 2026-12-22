# ==========================================
# RESTAURANT DEMAND COPILOT
# Module: Food Waste Prediction
# File: waste_prediction.py
# ==========================================


# Function to predict food waste
def predict_waste(dish, prepared_quantity, predicted_sales):

    # Step 1: Validate input
    if prepared_quantity < 0 or predicted_sales < 0:
        raise ValueError("Quantities cannot be negative")

    # Step 2: Calculate expected waste
    waste = max(0, prepared_quantity - predicted_sales)

    # Step 3: Calculate waste percentage
    if prepared_quantity > 0:
        waste_percentage = (waste / prepared_quantity) * 100
    else:
        waste_percentage = 0

    # Step 4: Generate recommendation
    if waste_percentage >= 30:
        recommendation = "Reduce preparation quantity"

    elif waste_percentage >= 15:
        recommendation = "Monitor demand carefully"

    else:
        recommendation = "Preparation quantity is appropriate"

    # Step 5: Return prediction results
    return {
        "dish": dish,
        "prepared_quantity": prepared_quantity,
        "predicted_sales": predicted_sales,
        "expected_waste": waste,
        "waste_percentage": round(waste_percentage, 2),
        "recommendation": recommendation
    }


# ==========================================
# TESTING THE WASTE PREDICTION MODULE
# ==========================================

if __name__ == "__main__":

    # Sample restaurant data
    dishes = [
        ("Biryani", 50, 35),
        ("Pizza", 30, 25),
        ("Burger", 40, 38)
    ]

    print("\n===== FOOD WASTE PREDICTION =====\n")

    # Predict waste for each dish
    for dish, prepared, sales in dishes:

        result = predict_waste(dish, prepared, sales)

        print("Dish:", result["dish"])
        print("Prepared Quantity:", result["prepared_quantity"])
        print("Predicted Sales:", result["predicted_sales"])
        print("Expected Waste:", result["expected_waste"])
        print("Waste Percentage:", result["waste_percentage"], "%")
        print("Recommendation:", result["recommendation"])

        print("--------------------------------")