# BrainBytes: campus validation kit and video script

Do not post any of this, or the video, publicly. Swiggy has to approve it first.

## A. Google Form (5 minutes to build, send to classmates now)

Title: Food and budget at college (2 minutes)

1. How often do you order food (delivery, pickup or eat out) in a week? (0 / 1–2 / 3–5 / 6 or more)
2. In the last week, did price stop you from ordering something you wanted? (Yes / No)
3. What is your usual budget for one meal? (Under ₹100 / ₹100–150 / ₹150–250 / Above ₹250)
4. When are you most likely to order? (Morning / Afternoon / Evening 4–7 / Night 9–12 / Late night)
5. Would you use a deal of 10–15% off on a dish near campus that is only open for the last 1–2 hours? (Yes / Maybe / No)
6. What would make you trust such a deal? (Pick one: Verified student offer / Seeing the price before I order / Pickup point close to campus / Other)
7. Optional: your college and year.

Numbers for the deck: slide 1 uses Q2 (percent who said Yes) and Q5 (percent who said Yes or Maybe). Write down the total number of responses. Aim for 30 or more.

## B. Student interviews (5 to 10 students, 5 minutes each)

1. Tell me about the last time you skipped ordering because of the price.
2. What do you do instead? (Mess, snacks, skip the meal?)
3. Would you order late in the evening if the price dropped? How much of a drop?
4. Would you want to be told about deals, and where (app notification, WhatsApp, Student Rewards)?
5. What would stop you from using it?

Write down one real sentence (a quote) from a student. Use it on slide 1 or in the video.

## C. Restaurant owner interviews (2 or 3 owners near your college)

1. Which hours or days do you have food left over?
2. What do you do with it? Roughly how much is it in rupees on a slow day?
3. How do you decide how much to prepare today?
4. Would you offer 10–15% off for the last hour if it cleared stock? Who would you trust to run it?
5. What stops you from using a forecasting tool?

Fill the numbers in slide 1: how many owners, how many told you they bin food.

## D. Before you submit (checklist)

- Fill every [bracket] in the deck with your own result. If you have no result, delete the card instead of leaving a bracket.
- Slide 2: replace ₹[__] saved with the real difference between a normal price and a deal price for one dish near your college.
- Slide 4 is already labelled as assumptions. Leave that label.
- Everyone on the team registers for Swiggy Student Rewards.
- Check the official site or your registration email for the real deadline and the upload format. The site we saw said 22 Dec.
- Keep the repo, deck and video private. Upload only to the official portal.

## E. Video script (about 2:30, screen recording of the dashboard)

0:00 Slide 1. "We are BrainBytes. We asked [__] students at [college]: [__%] said price stopped them ordering last week, and [__%] would use a last-hour deal. We also spoke to [__] restaurant owners near campus: [__] bin food on slow or rainy days."

0:25 Slide 2, then open the dashboard Overview tab. "Our Copilot forecasts demand for each dish and each hour. On a rainy evening it expects 519 portions and a peak at 5 PM. On test data it is 14.1% off daily, against 16.8% for a simple average, and 26% better in rainy hours. This is synthetic data for the prototype. In the pilot we use real restaurant data."

0:55 Stock and reorder tab. "It checks stock against the forecast. Seven ingredients are short. It builds a reorder list worth ₹5,057, and flags ₹361 of tomatoes close to expiry."

1:20 Student deals tab. "Surplus and slow dishes become time-limited deals of 10–15% for verified students through Student Rewards. The restaurant sells instead of wasting, and the student pays less at the time they are hungry."

1:45 Swiggy MCP tab (only if you have tested it live, otherwise skip it and say it is planned). "The reorder list is priced on Instamart through Swiggy MCP. Ordering is switched off in the prototype."

2:00 Business impact tab, then slide 4. "For a 50-restaurant month we estimate ₹10.7 lakh of waste avoided and ₹31.9 lakh of recovered orders, which is ₹6.4 lakh of commission at 20%. These are assumptions from synthetic data, and every input can be changed."

2:20 Slide 5. "We pilot with 10 restaurants near [college] for 8 weeks, measure waste, stock-outs and deal redemptions, and scale campus by campus if it holds. Thank you."
