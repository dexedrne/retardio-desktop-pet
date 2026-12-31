"""Offline tests. No real wallet, saved settings or network calls."""
import unittest
from unittest.mock import patch
import market


class MarketTests(unittest.TestCase):
    @patch("market.request")
    def test_only_public_address_formats(self, request):
        for key in ("Wallet ETH 0x" + "a"*64, "Token SOL " + "1"*64,
                    "Wallet BTC example", "Token ETH ../test", "Wallet SOL " + "z"*44):
            with self.assertRaises(ValueError):
                market.quote(key)
        request.assert_not_called()

    @patch("market.request")
    def test_balances(self, request):
        request.return_value = {"chain_stats": {"funded_txo_sum": 150000000, "spent_txo_sum": 50000000}}
        self.assertTrue(market.quote("Wallet BTC 1" + "A"*30).endswith(" 1 BTC"))
        request.return_value = {"result": hex(10**18)}
        self.assertTrue(market.quote("Wallet ETH 0x" + "1"*40).endswith(" 1 ETH"))
        request.return_value = {"result": {"value": 1000000001}}
        self.assertTrue(market.quote("Wallet SOL " + "1"*32).endswith(" SOL"))
        request.return_value = {"error": "unavailable"}
        with self.assertRaises(KeyError):
            market.quote("Wallet SOL " + "1"*32)

    @patch("market.request")
    def test_token_uses_matching_base_and_deepest_pool(self, request):
        address = "0x" + "a"*40
        def pool(addr, price, depth):
            return {"chainId": "ethereum", "baseToken": {"address": addr, "symbol": "ABC"},
                    "priceUsd": price, "liquidity": {"usd": depth}}
        request.return_value = [pool(address, "1", 200), pool("other", "999", 5000), pool(address, "2.13", 400)]
        self.assertEqual(market.quote("Token ETH " + address), "ABC $2.13")
        request.return_value = []
        with self.assertRaises(ValueError):
            market.quote("Token ETH " + address)

    @patch("market.request")
    def test_price(self, request):
        request.return_value = {"data": {"base": "ETH", "currency": "USD", "amount": "1234.56"}}
        self.assertEqual(market.quote("ETH"), "ETH $1,234.56")
        with self.assertRaises(ValueError):
            market.quote("SOL")
        self.assertNotEqual(market.usd("0.00000012"), "$0.00")


if __name__ == "__main__":
    unittest.main()
