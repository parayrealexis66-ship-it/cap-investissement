import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from offer_testmode import first_month_discount

class OfferTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.coupon = dict(valid=True,livemode=False,currency="eur",amount_off=1000,duration="once",id="example")
        self.bot = SimpleNamespace(live=False,discovery_coupon="example",stripe=AsyncMock())
    async def test_first_purchase(self):
        self.bot.stripe.side_effect = [{"data":[]},self.coupon]
        self.assertEqual(await first_month_discount(self.bot,"customer"),{"discounts[0][coupon]":"example"})
        self.assertEqual(3900-self.coupon["amount_off"],2900)
    async def test_returning_customer(self):
        self.bot.stripe.return_value = {"data":[{"id":"paid"}]}
        self.assertEqual(await first_month_discount(self.bot,"customer"),{})
    async def test_unlimited_coupon(self):
        self.bot.stripe.side_effect = [{"data":[]},dict(self.coupon,duration="forever")]
        with self.assertRaises(RuntimeError): await first_month_discount(self.bot,"customer")
    async def test_live_rejected(self):
        self.bot.live=True
        with self.assertRaises(RuntimeError): await first_month_discount(self.bot,"customer")
        self.bot.stripe.assert_not_called()
