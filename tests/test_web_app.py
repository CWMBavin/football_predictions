from __future__ import annotations

import unittest
from unittest.mock import patch

import pandas as pd

import app as web_app
from football_predictions.data import FootballData


class WebAppTests(unittest.TestCase):
    def setUp(self) -> None:
        rows = []
        for index in range(12):
            rows.append(
                {
                    "Date": f"2026-01-{index + 1:02d}",
                    "HomeTeam": "Arsenal" if index % 2 == 0 else "Chelsea",
                    "AwayTeam": "Chelsea" if index % 2 == 0 else "Arsenal",
                    "FTHG": 2 if index % 2 == 0 else 1,
                    "FTAG": 1 if index % 2 == 0 else 2,
                    "HY": 1,
                    "AY": 1,
                    "HR": 0,
                    "AR": 0,
                    "HS": 12,
                    "AS": 9,
                    "HST": 5,
                    "AST": 4,
                    "HC": 6,
                    "AC": 5,
                }
            )
        self.source = FootballData(pd.DataFrame(rows))
        web_app.load_competition.cache_clear()
        web_app.load_competition.cache_info()

    def test_index_renders_competition_selector(self) -> None:
        with patch.object(web_app, "current_season_code", return_value="2627"):
            with web_app.app.test_client() as client:
                response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Competition", response.data)
        self.assertIn(b"Current season", response.data)
        self.assertIn(b"26/27", response.data)
        self.assertNotIn(b'name="season"', response.data)

    def test_prediction_rejects_same_team(self) -> None:
        with self.assertRaisesRegex(ValueError, "must be different"):
            web_app.predict_match(self.source, "Arsenal", "Arsenal")

    def test_prediction_returns_normalized_probabilities(self) -> None:
        prediction = web_app.predict_match(self.source, "Arsenal", "Chelsea")
        total = (
            prediction.home_win_probability
            + prediction.draw_probability
            + prediction.away_win_probability
        )
        self.assertAlmostEqual(total, 100.0, places=1)

    def test_team_visualisation_endpoint(self) -> None:
        with patch.object(web_app, "load_competition", return_value=self.source):
            with web_app.app.test_client() as client:
                response = client.get(
                    "/api/team/Arsenal?competition=E0"
                )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["team"], "Arsenal")
        self.assertIn("goals", payload["summary"])
        self.assertGreater(len(payload["matches"]), 0)


if __name__ == "__main__":
    unittest.main()
