import unittest
from unittest.mock import AsyncMock, patch

import httpx

from main import app
from depreciation import depreciation_data
from charts import depreciation_chart


class DepreciationTests(unittest.IsolatedAsyncioTestCase):
    async def request_chart(self, car=None, error=None, listings=None, comparable_error=None):
        with patch("main.get_car", new_callable=AsyncMock) as get_car, \
             patch("main.get_similar_listings", AsyncMock(return_value=listings or [], side_effect=comparable_error)):
            get_car.return_value = car
            get_car.side_effect = error
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.get("/api/cars/test-vin/depreciation")
            get_car.assert_awaited_once_with("test-vin")
            return response

    def car(self, **extra):
        return {"vin": "test-vin", "make": "Toyota", "model": "Camry",
                "similar_listings_url": "https://api.auto.dev/listings", **extra}

    def listing(self, vin, age, price, **extra):
        return {"vin": vin, "make": "Toyota", "model": "Camry", "year": 2026-age,
                "price": price, **extra}

    def test_medians_gaps_and_older_ages(self):
        data = depreciation_data(self.car(), [
            self.listing("a", 2, 20000), self.listing("b", 2, 24000),
            self.listing("c", 2, 99000), self.listing("d", 8, 12000),
            self.listing("e", 8, 16000),
        ], 2026)
        self.assertEqual(data["points"][2], {"age": 2, "value": 24000, "sample_size": 3})
        self.assertEqual(data["points"][8]["value"], 14000)
        self.assertIsNone(data["points"][1]["value"])
        self.assertEqual(data["sample_size"], 5)
        self.assertNotIn("annual_drop", data)

    def test_relevance_duplicates_and_invalid_data(self):
        rows = [self.listing("a", 1, 20000, trim="LE"),
                self.listing("a", 1, 90000, trim="LE"),
                self.listing("test-vin", 1, 80000, trim="LE"),
                self.listing("b", 1, 50000, trim="XLE"),
                self.listing("c", 1, 60000, trim="LE", model="Corolla")]
        for i, price in enumerate((None, 0, -1, "bad", float("nan"), float("inf"))):
            rows.append(self.listing(f"bad-{i}", 1, price, trim="LE"))
        rows += [self.listing("future", -1, 30000, trim="LE"),
                 self.listing("fraction", 1.5, 30000, trim="LE")]
        data = depreciation_data(self.car(trim="LE"), rows, 2026)
        self.assertEqual(data["sample_size"], 1)
        self.assertEqual(data["points"][1]["value"], 20000)

    async def test_no_msrp_required(self):
        response = await self.request_chart(self.car())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["sample_size"], 0)
        self.assertTrue(all(point["value"] is None for point in data["points"]))
        self.assertTrue(data["warnings"])

    async def test_comparable_failure(self):
        response = await self.request_chart(self.car(), comparable_error=httpx.ReadTimeout("Timed out"))
        self.assertEqual(response.status_code, 502)

    async def test_missing_make_model(self):
        response = await self.request_chart({"vin": "test-vin"})
        self.assertEqual(response.status_code, 422)

    async def test_endpoint_uses_listings(self):
        response = await self.request_chart(self.car(), listings=[self.listing("a", 1, 23000)])
        self.assertEqual(response.status_code, 200)
        point = next(point for point in response.json()["points"] if point["value"] is not None)
        self.assertEqual(point["value"], 23000)
        self.assertEqual(point["sample_size"], 1)

    def test_chart_handles_missing_data(self):
        for rows in ([], [self.listing("a", 1, 23000)]):
            chart = depreciation_chart(depreciation_data(self.car(), rows, 2026))
            self.assertTrue(chart.startswith("data:image/png;base64,"))

    async def test_missing_car(self):
        response = await self.request_chart({})
        self.assertEqual(response.status_code, 404)

    async def test_upstream_errors(self):
        for upstream_status, expected in ((404, 404), (429, 502), (500, 502)):
            with self.subTest(status=upstream_status):
                upstream = httpx.Response(upstream_status, request=httpx.Request(
                    "GET", "https://api.auto.dev/listings/test-vin"))
                error = httpx.HTTPStatusError("Upstream error", request=upstream.request,
                                              response=upstream)
                response = await self.request_chart(error=error)
                self.assertEqual(response.status_code, expected)

    async def test_upstream_timeout(self):
        response = await self.request_chart(error=httpx.ReadTimeout("Timed out"))
        self.assertEqual(response.status_code, 502)
