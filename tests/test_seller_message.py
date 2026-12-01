import json
from datetime import datetime, timezone
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from client.ai import InvalidAIResponse, compact_context, generate_seller_message
from client.api import format_car_details
from main import app


class SellerMessageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.key = patch.dict('os.environ', {'AI_KEY': 'test-secret'})
        self.key.start()
        self.addCleanup(self.key.stop)
        self.car = {'vin': 'test-vin', 'price': 20000, 'year': 2020,
                    'make': 'Toyota', 'model': 'Corolla', 'mileage': 80000,
                    'listed_at': '2026-01-01T00:00:00Z',
                    'similar_listings_url': 'https://api.auto.dev/listings'}

    async def request(self, body=None):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url='http://test') as client:
            return await client.post('/api/cars/test-vin/seller-message', json=body)

    async def test_context_and_draft(self):
        comparable = {'vin': 'other', 'price': 18000}
        with patch('main.get_car', AsyncMock(return_value=self.car)), \
             patch('main.get_similar_listings', AsyncMock(return_value=[self.car, comparable])), \
             patch('main.generate_seller_message', AsyncMock(return_value={
                 'message': 'Would you consider $16,000?', 'sources': []})) as generate:
            response = await self.request({'use_web_search': True})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertTrue(result['draft'])
        self.assertEqual(result['context']['comparable_listings'], [comparable])
        context = generate.call_args.args[0]
        self.assertNotIn('offer_price', context)
        self.assertGreaterEqual(context['days_since_listing_first_seen'], 0)
        self.assertFalse(context["web_search_enabled"])
        self.assertEqual(result['sources'], [])
        self.assertFalse(any('web sources' in warning for warning in result['warnings']))
        self.assertNotIn('test-secret', response.text)

    async def test_body_optional_and_comparables_failure(self):
        with patch('main.get_car', AsyncMock(return_value=self.car)), \
             patch('main.get_similar_listings', AsyncMock(side_effect=httpx.ReadTimeout('failed'))), \
             patch('main.generate_seller_message', AsyncMock(return_value={'message': 'Offer', 'sources': []})):
            response = await self.request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['context']['comparable_listings'], [])
        self.assertIn('Comparable listings are temporarily unavailable.', response.json()['warnings'])

    async def test_bad_input_before_api_calls(self):
        with patch('main.get_car', AsyncMock()) as get_car:
            for body in ({'notes': 'x' * 2001},):
                response = await self.request(body)
                self.assertEqual(response.status_code, 422)
            get_car.assert_not_called()

    async def test_missing_key(self):
        with patch.dict('os.environ', {'AI_KEY': ''}), patch('main.get_car', AsyncMock()) as get_car:
            response = await self.request()
        self.assertEqual(response.status_code, 503)
        get_car.assert_not_called()

    async def test_days_listed_automatically_from_date(self):
        now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
        for listed_at, expected in (
            ('2026-11-17T12:00:00Z', 10),
            ('2026-11-27T12:00:00Z', 0),
            ('2026-11-17T04:00:00-08:00', 10),
            ('2026-11-17', 10),
            (None, None), ('invalid', None), ('2027-01-01', None),
        ):
            with self.subTest(listed_at=listed_at), \
                 patch('main.datetime', wraps=datetime) as clock, \
                 patch('main.get_car', AsyncMock(return_value=dict(self.car, listed_at=listed_at))), \
                 patch('main.get_similar_listings', AsyncMock(return_value=[])), \
                 patch('main.generate_seller_message', AsyncMock(return_value={'message': 'Offer', 'sources': []})) as generate:
                clock.now.return_value = now
                # Legacy extra input must not override the automatically derived date.
                response = await self.request({'days_on_lot': 999})
                self.assertEqual(response.status_code, 200)
                context = generate.call_args.args[0]
                self.assertEqual(context['days_since_listing_first_seen'], expected)
                self.assertNotIn('user_reported_days_on_lot', context)
                self.assertNotIn('days_on_lot', compact_context(context))
                self.assertEqual(any('Days listed' in w for w in response.json()['warnings']),
                                 expected is None)

    def test_days_on_lot_removed_from_request_schema(self):
        schema = app.openapi()['components']['schemas']['SellerMessageRequest']
        self.assertNotIn('days_on_lot', schema['properties'])
        self.assertNotIn('offer_price', schema['properties'])
        self.assertNotIn('use_web_search', schema['properties'])

    async def test_missing_car_and_price(self):
        for car, body, status in (({}, {}, 404), ({'vin': 'test-vin'}, {}, 422)):
            with patch('main.get_car', AsyncMock(return_value=car)), \
                 patch('main.generate_seller_message', AsyncMock()) as generate:
                response = await self.request(body)
                self.assertEqual(response.status_code, status)
                generate.assert_not_called()

    async def test_ai_failure_statuses(self):
        for error, status in ((httpx.ReadTimeout('secret upstream info'), 504),
                              (InvalidAIResponse('secret upstream info'), 502)):
            with patch('main.get_car', AsyncMock(return_value=self.car)), \
                 patch('main.get_similar_listings', AsyncMock(return_value=[])), \
                 patch('main.generate_seller_message', AsyncMock(side_effect=error)):
                response = await self.request()
                self.assertEqual(response.status_code, status)
                self.assertNotIn('secret upstream info', response.text)

    async def test_provider_errors_are_actionable_without_leaking_details(self):
        for upstream, expected, phrase in (
            (402, 503, 'billing reasons'),
            (401, 503, 'Check the server'),
            (403, 503, 'account permissions'),
            (429, 503, 'rate-limiting'),
            (500, 502, 'Unable to generate'),
        ):
            response = httpx.Response(upstream, request=httpx.Request('POST', 'https://api.groq.com/openai/v1/chat/completions'))
            error = httpx.HTTPStatusError('private provider details test-secret',
                                          request=response.request, response=response)
            with self.subTest(status=upstream), \
                 patch('main.get_car', AsyncMock(return_value=self.car)), \
                 patch('main.get_similar_listings', AsyncMock(return_value=[])), \
                 patch('main.generate_seller_message', AsyncMock(side_effect=error)):
                result = await self.request()
                self.assertEqual(result.status_code, expected)
                self.assertIn(phrase, result.json()['detail'])
                self.assertNotIn('test-secret', result.text)
                self.assertNotIn('private provider details', result.text)

    async def test_groq_request_without_search(self):
        captured = []
        def handler(request):
            captured.append(request)
            return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {
                'content': ' Would you consider $16,000? ',
                'annotations': [{'type': 'url_citation', 'url_citation': {
                    'title': 'Pricing', 'url': 'https://example.com/pricing'}}]}}]})
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch('client.ai.httpx.AsyncClient', return_value=client):
            result = await generate_seller_message({'listing': self.car})
        self.assertEqual(result['sources'], [])
        self.assertEqual(result['message'], 'Would you consider $16,000?')
        payload = json.loads(captured[0].content)
        self.assertNotIn('tools', payload)
        self.assertNotIn('thinking', payload)
        self.assertEqual(payload['model'], 'openai/gpt-oss-20b')
        self.assertFalse(payload['include_reasoning'])
        self.assertEqual(str(captured[0].url), 'https://api.groq.com/openai/v1/chat/completions')
        self.assertEqual(captured[0].headers['Authorization'], 'Bearer test-secret')
        self.assertNotIn('test-secret', captured[0].content.decode())
        self.assertEqual(payload['max_completion_tokens'], 1200)
        self.assertEqual(json.loads(payload['messages'][1]['content'])['listing']['price'], 20000)

    def test_compact_context_preserves_evidence(self):
        comparables = [dict(self.car, price=18000 + i, link='https://example.com/' + 'x' * 100)
                       for i in range(20)]
        context = {
            'listing': dict(self.car, used=False), 'comparable_listings': comparables,
            'days_since_listing_first_seen': 0,
            'offer_price': 16000, 'buyer_notes': '', 'web_search_enabled': False,
        }
        compact = compact_context(context)
        self.assertNotIn('offer_price', compact)
        self.assertEqual(compact['days_first_seen'], 0)
        self.assertFalse(compact['listing']['used'])
        self.assertNotIn('search', compact)
        self.assertNotIn('notes', compact)
        self.assertNotIn('vin', compact['listing'])
        rows = compact['comparables']['rows']
        columns = compact['comparables']['columns']
        self.assertEqual(len(rows), 20)
        self.assertEqual([dict(zip(columns, row))['price'] for row in rows],
                         [item['price'] for item in comparables])
        self.assertLess(len(json.dumps(compact)), len(json.dumps(context)) / 2)

    def test_missing_context_is_not_invented(self):
        compact = compact_context({'listing': {'year': None}, 'offer_price': None})
        self.assertEqual(compact, {'listing': {}})

    async def test_invalid_provider_responses_and_search_off(self):
        for result in ({}, {'choices': []}, {'choices': [{'finish_reason': 'length', 'message': {'content': 'cut off'}}]},
                       {'choices': [{'finish_reason': 'stop', 'message': {'content': ''}}]}):
            def handler(request):
                self.assertNotIn('tools', json.loads(request.content))
                return httpx.Response(200, json=result)
            client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            with patch('client.ai.httpx.AsyncClient', return_value=client):
                with self.assertRaises(InvalidAIResponse):
                    await generate_seller_message({})

    def test_listing_fields(self):
        car = format_car_details({'data': {'vin': 'test-vin', 'createdAt': '2026-01-01',
            'vehicle': {'make': 'Toyota', 'model': 'Corolla'},
            'retailListing': {'vdp': 'https://example.com/car'}}})
        self.assertEqual(car['model'], 'Corolla')
        self.assertEqual(car['listed_at'], '2026-01-01')
        self.assertEqual(car['link'], 'https://example.com/car')
