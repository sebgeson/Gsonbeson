import unittest
from unittest.mock import Mock, patch
from providers.oauth import RefreshTokenProvider
from providers.http_clients import APIError
from src.live import run_live

class OAuthTests(unittest.TestCase):
    def test_refresh_and_cache(self):
        clock=Mock(return_value=100)
        exchange=Mock(side_effect=[{"access_token":"a","expires_in":3600},
                                   {"access_token":"b","expires_in":3600}])
        provider=RefreshTokenProvider("id","refresh",exchange_token=exchange,clock=clock)
        self.assertEqual(provider(),"a")
        self.assertEqual(provider(),"a")
        self.assertEqual(exchange.call_count,1)
        clock.return_value=3640
        self.assertEqual(provider(),"b")
        self.assertEqual(exchange.call_count,2)
    def test_invalid_response(self):
        provider=RefreshTokenProvider("id","refresh",exchange_token=lambda f:{})
        with self.assertRaises(APIError):
            provider()
    def test_missing_credentials(self):
        with self.assertRaises(ValueError):
            RefreshTokenProvider(None,None)
    def test_refresh_failure(self):
        exchange=Mock(side_effect=APIError(401))
        provider=RefreshTokenProvider("id","refresh",exchange_token=exchange)
        with self.assertRaises(APIError):
            provider()

class LiveTests(unittest.TestCase):
    @patch("src.live.run_pipeline")
    def test_wiring(self,pipeline):
        fish=Mock()
        fish.fetch.return_value={"results":[{"text":"example"}],"errors":[]}
        sheets=Mock()
        extract=Mock(return_value=[{"product_id":"x"}])
        run_live(Mock(),["https://example.com"],"x",extract,tinyfish=fish,sheets=sheets)
        args=pipeline.call_args.args
        self.assertEqual(args[0](),[{"product_id":"x"}])
        self.assertEqual(args[2],sheets.read_rows)
        self.assertEqual(args[3],sheets.append_raw)
    @patch("src.live.run_pipeline")
    def test_partial_failure(self,pipeline):
        fish=Mock()
        fish.fetch.return_value={"results":[],"errors":[{"error":"timeout"}]}
        run_live(Mock(),["https://example.com"],"x",Mock(),tinyfish=fish,sheets=Mock())
        with self.assertRaises(RuntimeError):
            pipeline.call_args.args[0]()
