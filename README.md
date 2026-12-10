# car-deals

## Authors

- Alicia Shi
- Edwin Yue

## Project Description

Buying a car can be daunting and require a lot of research beforehand, but Car Deals can help with that. It provides helpful insights for consumers looking to purchase a vehicle. It pulls details of car listings from [Auto.dev API](https://docs.auto.dev/v2), including price, make, model, year and location.
There will be two main interface windows. The first is a general browsing area to allow users to view and filter for cars. The second will provide analytical information such as value depreciation for certain models or price differences based on mileage.

## Project Outline/Plan

**Interface Plan**

- Main Browsing Page: The first interface will be the browsing area, it will be pretty simple with a few filters and a list of cars that show up.
  ![Main Browsing Area Mock](images/BrowseCarsMock.png)
- Detailed Car View: The second area will show insights on the car. More specifically, it will show two graphs. One that shows value depreciation of this car based on the years, and one that shows value depreciation of this car based on the price. It also has a list of similar cars.
  ![Detailed Car View](images/DetailedCarMock.png)

**Data Collection and Storage Plan** - Alicia Shi

- [Auto.dev API](https://docs.auto.dev/v2/products/vehicle-listings) only allows 1000 API calls a month, each with a maximum of 20 cars per call. To work with this, we will only call APIs with multiple cars in it instead of individual cars. This sacrfices details like photos, but increases the use we get out of the API.
- Main Browsing Page: will call GET based on the user inputs, and will parse the output and put it into a JSON format for the frontend.
- Detailed Car View: will call GET based on the current car to get other cars to compare to. For depreciation by years, it will try to find cars that have different years to use as comparsion, otherwise, it will run a calcuation to estimate those years. For depreciation by miles, it does the same as years but for miles.
- Storage Plan: All GET requests will be parsed and stored temporarily as a JSON. Only to immdiately be sent to the frontend to be consumed. It will not be stored long term.

**Data Analysis and Visualization Plan** - Edwin Yue

- To display the retrieved data, we plan on using the TKinter to create the GUI, with matplotlib as our library for graphing the metric we want to show to the user. Additionally, we can create more widets such as ttk.Treeview to create tables which showcase similar listings of the car you're working with.
- Estimated depreciation will be shown through a bar graph, and Price vs Mileage will be shown through a scatter plot. Both of these graphs are chosen as they are relatively simple, and clearly reveal existing trends.
- At the top, the header will consist of the name of the model, year, area, millege, and asking price.
- Outside of the visualization for certain cars, there will be a search bar with filters, and a gallery view of posted listings.


# How to run

These steps assume you already have the repository and Python 3.10 or newer.

1. Install the dependencies:

```bash
pip install -r requirements.txt
```

2. Create a `.env` file in the project root. The app loads it on startup. It is gitignored, so keys stay on your machine.

   - **Auto.dev:** set `API_KEY` to an API key from [Auto.dev](https://docs.auto.dev/v2).
   - **Groq:** set `AI_KEY` to a key from [console.groq.com/keys](https://console.groq.com/keys). 

```env
API_KEY=your_auto_dev_key
AI_KEY=your_groq_key
```

3. Start the application:

```bash
uvicorn main:app --reload
```

The app is then available at [http://localhost:8000](http://localhost:8000).

4. Debugging
You can run the following endpoint to test if the backend reaches the groq api. 

```bash
curl -X POST "http://localhost:8000/api/cars/WP1AB2A52FLB58253/seller-message" \
  -H "Content-Type: application/json" \
  -d '{"notes":"Keep it polite but firm."}'
```
