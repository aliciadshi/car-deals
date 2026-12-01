# car-deals

## Authors
* Alicia Shi
* Edwin Yue

## Project Description
Buying a car can be daunting and require a lot of research beforehand, but Car Deals can help with that. It provides helpful insights for consumers looking to purchase a vehicle. It pulls details of car listings from [Auto.dev API](https://docs.auto.dev/v2), including price, make, model, year and location. 
There will be two main interface windows. The first is a general browsing area to allow users to view and filter for cars. The second will provide analytical information such as value depreciation for certain models or price differences based on mileage.

## Project Outline/Plan
### AI seller-message API

Set `AI_KEY=your_groq_api_key` in your local `.env` (alongside the existing
Auto.dev `API_KEY`), then restart the server. The key stays on the backend.

`POST /api/cars/{car_id}/seller-message` generates a draft; it does not send it.
The JSON request body is optional. Example:

```json
{
  "notes": "Keep the message brief and polite."
}
```

- `notes`: optional buyer context, limited to 2,000 characters.
Web search is disabled. Legacy `use_web_search` inputs are ignored.

Groq automatically chooses an opening offer below the asking price and includes
the dollar amount in the message. There is no offer-price input; this is a proposed
negotiating offer, not a valuation.
The message explains that offer using the selected car's year, mileage, days listed,
and 1–2 relevant comparable asking prices when available. It acknowledges differences
between cars and omits missing facts rather than inventing supporting evidence.

The JSON response includes `vin`, `currency`, `draft: true`, `message` (the text
to display), `sources` (an empty list, retained for response compatibility), `context` (the listing,
comparables, and inputs used to prepare the prompt), and `warnings` (missing evidence).
The frontend can display `message` in an editable text area. No frontend integration is included here.

The backend fetches the car and up to 20 same-make/model listings, excluding the
selected VIN. It supplies model year, mileage, asking price, location, and available
listing dates. Auto.dev's `createdAt` is used only as time since the listing was
first seen, not confirmed time on the dealer's lot. Days listed is calculated
automatically; there is no days-on-lot input. Missing, invalid or future listing
dates leave days listed unknown. Missing evidence is omitted
from claims, and a comparables outage does not prevent drafting.

Generation uses Groq's `openai/gpt-oss-20b` with low reasoning effort and no search
or other tools. It uses Auto.dev data and the buyer's notes only. AI still selects
the opening offer. The existing endpoint and response shape are preserved.
Restart the backend after changing `AI_KEY` so the process loads the new key.

To reduce tokens, the prompt omits VINs, URLs and missing listing fields, sends
comparables as a compact table, and removes JSON whitespace. All fetched comparables
(up to 20) retain their year, make/model, mileage, price and location. The draft is
requested in at most 120 words with a 1,200 completion-token limit (including reasoning).

Errors: `404` missing car; `422` invalid inputs or missing asking price; `503`
missing service credentials, rejected Groq access, Groq billing errors, or provider rate limiting (see the error detail); `502` upstream failure or invalid/incomplete AI
output; `504` AI timeout. Provider error bodies and credentials are not returned.

Provider references: [Groq API compatibility](https://console.groq.com/docs/openai),
[Groq reasoning configuration](https://console.groq.com/docs/reasoning), and
[Auto.dev listings](https://docs.auto.dev/v2/products/vehicle-listings).

### Depreciation by age API

`GET /api/cars/{car_id}/depreciation` returns median comparable asking prices
by vehicle age. It fetches one page of up to 20 same-make/model listings, excludes
the selected VIN and duplicate VINs, and matches trim when the selected trim is known.
Only positive finite prices and valid model years through the current UTC year count.
No MSRP is required and no flat annual depreciation rate is used.

Example response (abbreviated points):

```json
{
  "vin": "example-vin",
  "currency": "USD",
  "estimated": true,
  "method": "median_comparable_asking_price",
  "as_of_year": 2026,
  "sample_size": 3,
  "points": [
    {"age": 0, "value": null, "sample_size": 0},
    {"age": 1, "value": 24000, "sample_size": 3}
  ],
  "warnings": ["Based on sampled asking prices, not completed sales or a resale forecast; mileage, condition and model-generation differences are not adjusted."]
}
```

`age` is current UTC year minus model year. Points cover ages 0–5 and extend to
older ages present in the sample. `value` is the median asking price in USD;
missing ages have `null` values and zero samples, with no interpolation or
extrapolation. An empty sample returns all-null points and a warning. Prices may
increase between age groups: this is a cross-sectional market snapshot, not a
forecast of the selected car's future value. The small, single-page sample may
not represent the broader market.

Responses use status 404 for a missing car, 422 for missing make/model, and 502
when the listing service fails. The backend-generated PNG also uses these estimates;
frontend files are unchanged.

Run backend tests with `python -m unittest discover -s tests`.

**Interface Plan**
* Main Browsing Page: The first interface will be the browsing area, it will be pretty simple with a few filters and a list of cars that show up.
![Main Browsing Area Mock](images/BrowseCarsMock.png)
* Detailed Car View: The second area will show insights on the car. More specifically, it will show two graphs. One that shows value depreciation of this car based on the years, and one that shows value depreciation of this car based on the price. It also has a list of similar cars.
![Detailed Car View](images/DetailedCarMock.png)


**Data Collection and Storage Plan** - Alicia Shi

* [Auto.dev API](https://docs.auto.dev/v2/products/vehicle-listings) only allows 1000 API calls a month, each with a maximum of 20 cars per call. To work with this, we will only call APIs with multiple cars in it instead of individual cars. This sacrfices details like photos, but increases the use we get out of the API.
* Main Browsing Page: will call GET based on the user inputs, and will parse the output and put it into a JSON format for the frontend.
* Detailed Car View: will call GET based on the current car to get other cars to compare to. For depreciation by years, it will try to find cars that have different years to use as comparsion, otherwise, it will run a calcuation to estimate those years. For depreciation by miles, it does the same as years but for miles. 
* Storage Plan: All GET requests will be parsed and stored temporarily as a JSON. Only to immdiately be sent to the frontend to be consumed. It will not be stored long term.

**Data Analysis and Visualization Plan** - Edwin Yue

* To display the retrieved data, we plan on using the TKinter to create the GUI, with matplotlib as our library for graphing the metric we want to show to the user. Additionally, we can create more widets such as ttk.Treeview to create tables which showcase similar listings of the car you're working with.
* Estimated depreciation will be shown through a bar graph, and Price vs Mileage will be shown through a scatter plot. Both of these graphs are chosen as they are relatively simple, and clearly reveal existing trends.
* At the top, the header will consist of the name of the model, year, area, millege, and asking price.
* Outside of the visualization for certain cars, there will be a search bar with filters, and a gallery view of posted listings.
