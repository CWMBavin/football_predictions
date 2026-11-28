from __future__ import annotations

import unittest
from unittest.mock import patch

import pandas as pd

from football_predictions import FootballData, MatchPrediction, predict_match
from football_predictions.data import current_season_code, parse_match_dates


class MatchPredictionTests(unittest.TestCase):
    def setUp(self) -> None:
        rows = []
        for index in range(12):
            is_arsenal_home = index % 2 == 0
            rows.append(
                {
                    "Date": f"2026-01-{index + 1:02d}",
                    "HomeTeam": "Arsenal" if is_arsenal_home else "Chelsea",
                    "AwayTeam": "Chelsea" if is_arsenal_home else "Arsenal",
                    "FTHG": 2 if is_arsenal_home else 1,
                    "FTAG": 1 if is_arsenal_home else 2,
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

    def test_prediction_returns_probability_total_of_one_hundred(self) -> None:
        prediction = predict_match(self.source, "Arsenal", "Chelsea")
        total = (
            prediction.home_win_probability
            + prediction.draw_probability
            + prediction.away_win_probability
        )
        self.assertAlmostEqual(total, 100.0)
        self.assertIsInstance(prediction, MatchPrediction)

    def test_prediction_rejects_unknown_team(self) -> None:
        with self.assertRaisesRegex(ValueError, "both exist"):
            predict_match(self.source, "Unknown", "Chelsea")

    def test_prediction_rejects_same_team(self) -> None:
        with self.assertRaisesRegex(ValueError, "must be different"):
            predict_match(self.source, "Arsenal", "Arsenal")

    def test_current_season_code_uses_august_to_july_season(self) -> None:
        from unittest.mock import patch
        from datetime import datetime

        with patch("football_predictions.data.datetime") as date_mock:
            date_mock.now.return_value = datetime(2026, 11, 28)
            self.assertEqual(current_season_code(), "2627")

    def test_match_dates_parse_iso_and_football_data_formats(self) -> None:
        parsed = parse_match_dates(
            pd.Series(["2026-08-03", "03/08/2026", None])
        )

        self.assertEqual(parsed.iloc[0].strftime("%Y-%m-%d"), "2026-08-03")
        self.assertEqual(parsed.iloc[1].strftime("%Y-%m-%d"), "2026-08-03")
        self.assertTrue(pd.isna(parsed.iloc[2]))

    def test_data_download_uses_the_current_season(self) -> None:
        with (
            patch("football_predictions.data.requests.get") as get,
            patch(
                "football_predictions.data.pd.read_csv",
                return_value=self.source.data,
            ),
        ):
            get.return_value.content = b"match data"
            get.return_value.raise_for_status.return_value = None
            FootballData.from_url("E0")

        self.assertIn(
            f"/mmz4281/{current_season_code()}/E0.csv",
            get.call_args.args[0],
        )


if __name__ == "__main__":
    unittest.main()
