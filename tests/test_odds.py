from __future__ import annotations

import os
import unittest
from unittest.mock import Mock, patch

from football_predictions.odds import (
    best_match_odds,
    clear_odds_cache,
    competition_odds,
    value_bets,
)


class OddsTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_odds_cache()

    def tearDown(self) -> None:
        clear_odds_cache()

    def test_requests_only_uk_head_to_head_odds_and_caches_response(self) -> None:
        response = Mock()
        response.json.return_value = [{"home_team": "Arsenal"}]
        with (
            patch.dict(os.environ, {"ODDS_API_KEY": "test-key"}),
            patch("football_predictions.odds.requests.get", return_value=response) as get,
        ):
            first = competition_odds("E0")
            second = competition_odds("E0")

        self.assertIs(first, second)
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.kwargs["params"]["regions"], "uk")
        self.assertEqual(get.call_args.kwargs["params"]["markets"], "h2h")
        self.assertEqual(get.call_args.kwargs["params"]["oddsFormat"], "decimal")

    def test_best_prices_and_positive_expected_value_are_selected(self) -> None:
        events = (
            {
                "home_team": "Arsenal",
                "away_team": "Chelsea",
                "bookmakers": [
                    {
                        "title": "Book A",
                        "markets": [
                            {
                                "key": "h2h",
                                "outcomes": [
                                    {"name": "Arsenal", "price": 2.2},
                                    {"name": "Draw", "price": 3.1},
                                    {"name": "Chelsea", "price": 3.5},
                                ],
                            }
                        ],
                    },
                    {
                        "title": "Book B",
                        "markets": [
                            {
                                "key": "h2h",
                                "outcomes": [
                                    {"name": "Arsenal", "price": 2.4},
                                    {"name": "Draw", "price": 3.0},
                                    {"name": "Chelsea", "price": 3.2},
                                ],
                            }
                        ],
                    },
                ],
            },
        )

        odds = best_match_odds(events, "Arsenal", "Chelsea")
        bets = value_bets(
            odds,
            {"home": 50, "draw": 25, "away": 25},
        )

        self.assertEqual(odds["home"], {"price": 2.4, "bookmaker": "Book B"})
        self.assertEqual([bet["outcome"] for bet in bets], ["home"])
        self.assertEqual(bets[0]["expected_value"], 20.0)

    def test_missing_api_key_is_reported_without_request(self) -> None:
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("football_predictions.odds.requests.get") as get,
        ):
            with self.assertRaisesRegex(RuntimeError, "ODDS_API_KEY"):
                competition_odds("E0")
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
