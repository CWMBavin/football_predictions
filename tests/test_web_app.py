from __future__ import annotations

import unittest
from unittest.mock import patch

import pandas as pd

import app as web_app
from football_predictions.backtest import (
    BacktestReport,
    MatchBacktestResult,
    WeeklyBacktestSummary,
)
from football_predictions.data import FootballData
from football_predictions.model import ModelParameters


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
        web_app.load_model_backtest.cache_clear()
        web_app.load_model_parameters.cache_clear()

    def test_model_performance_endpoint_returns_weekly_metrics_and_matches(self) -> None:
        parameters = ModelParameters(
            lookback_matches=6,
            recency_half_life=4,
            prior_strength=4,
            home_edge=0.95,
        )
        result = MatchBacktestResult(
            week_start="2026-09-07",
            match_date="2026-09-12",
            home_team="Arsenal",
            away_team="Chelsea",
            predicted_home_goals=1.8,
            predicted_away_goals=0.9,
            home_win_probability=60,
            draw_probability=25,
            away_win_probability=15,
            actual_home_goals=2,
            actual_away_goals=0,
            actual_outcome="H",
            log_loss=0.51,
            goal_mae=0.55,
            correct_outcome=True,
            parameters=parameters,
            tuning_matches=24,
        )
        week = WeeklyBacktestSummary(
            week_start="2026-09-07",
            matches=1,
            log_loss=0.51,
            accuracy=1,
            goal_mae=0.55,
            parameters=parameters,
            tuning_matches=24,
        )
        report = BacktestReport(
            matches=(result,),
            weeks=(week,),
            final_parameters=parameters,
            tuning_matches=24,
            season="2627",
        )
        with (
            patch.object(web_app, "load_model_backtest", return_value=report),
            web_app.app.test_client() as client,
        ):
            response = client.get("/api/model-performance?competition=E0")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["metrics"]["matches"], 1)
        self.assertEqual(payload["metrics"]["accuracy"], 1)
        self.assertEqual(payload["minimum_tuning_matches"], 20)
        self.assertEqual(
            payload["weeks"][0]["match_details"][0]["actual_outcome"],
            "H",
        )

    def test_prediction_endpoint_returns_selected_model_parameters(self) -> None:
        parameters = ModelParameters(
            lookback_matches=4,
            recency_half_life=3,
            prior_strength=4,
            home_edge=1.05,
        )
        with (
            patch.object(web_app, "load_competition", return_value=self.source),
            patch.object(web_app, "load_model_parameters", return_value=parameters),
            web_app.app.test_client() as client,
        ):
            response = client.post(
                "/api/predict",
                json={
                    "competition": "E0",
                    "home_team": "Arsenal",
                    "away_team": "Chelsea",
                },
            )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["model_parameters"]["lookback_matches"], 4)
        self.assertEqual(payload["tuning_objective"], "outcome_log_loss")

    def test_index_renders_competition_selector(self) -> None:
        with patch.object(web_app, "current_season_code", return_value="2627"):
            with web_app.app.test_client() as client:
                response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Competition", response.data)
        self.assertIn(b"Current season", response.data)
        self.assertIn(b"26/27", response.data)
        self.assertIn(b"Model performance", response.data)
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

    def test_fixtures_endpoint_returns_match_names_and_logos(self) -> None:
        schedule = (
            {
                "id": "fixture-1",
                "kickoff": "2027-01-03T15:00:00+00:00",
                "home_name": "Arsenal",
                "home_short_name": "Arsenal",
                "home_logo": "https://a.espncdn.com/i/teamlogos/soccer/500/359.png",
                "away_name": "Chelsea",
                "away_short_name": "Chelsea",
                "away_logo": "https://a.espncdn.com/i/teamlogos/soccer/500/363.png",
            },
        )
        with (
            patch.object(web_app, "current_season_code", return_value="2627"),
            patch.object(web_app, "load_competition", return_value=self.source),
            patch.object(web_app, "load_fixtures", return_value=schedule),
        ):
            with web_app.app.test_client() as client:
                response = client.get("/api/fixtures?competition=E0")

        self.assertEqual(response.status_code, 200)
        fixture = response.get_json()["fixtures"][0]
        self.assertEqual(fixture["home_team"], "Arsenal")
        self.assertEqual(fixture["away_team"], "Chelsea")
        self.assertTrue(fixture["prediction_available"])
        self.assertTrue(fixture["home_logo"].startswith("https://a.espncdn.com/"))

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
