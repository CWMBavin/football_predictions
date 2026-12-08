from __future__ import annotations

import unittest

import pandas as pd

from football_predictions import FootballData, ModelParameters
from football_predictions.backtest import walk_forward_backtest


def make_season(final_week_home_goals: int | None = None) -> FootballData:
    rows = []
    teams = (("Arsenal", "Chelsea"), ("Liverpool", "Everton"))
    for week in range(5):
        date = f"2026-08-{3 + week * 7:02d}"
        for fixture_index, (home_team, away_team) in enumerate(teams):
            if week % 2:
                home_team, away_team = away_team, home_team
            home_goals = 1 + (week + fixture_index) % 3
            away_goals = (week + fixture_index) % 2
            if week == 4 and fixture_index == 0 and final_week_home_goals is not None:
                home_goals = final_week_home_goals
            rows.append(
                {
                    "Date": date,
                    "HomeTeam": home_team,
                    "AwayTeam": away_team,
                    "FTHG": home_goals,
                    "FTAG": away_goals,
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
    return FootballData(pd.DataFrame(rows))


class WalkForwardBacktestTests(unittest.TestCase):
    def test_unobserved_team_uses_only_league_scoring_baselines(self) -> None:
        frame = make_season().data
        first_target_match = frame.index[frame["Date"] == "2026-08-10"][0]
        frame.loc[first_target_match, "AwayTeam"] = "Wrexham"
        report = walk_forward_backtest(
            FootballData(frame),
            candidates=[
                ModelParameters(
                    lookback_matches=2,
                    recency_half_life=None,
                    prior_strength=0,
                    home_edge=1,
                )
            ],
            minimum_tuning_matches=100,
        )

        target_week = [
            item for item in report.matches if item.week_start == "2026-08-10"
        ]
        unobserved_fixture = next(
            item for item in target_week if item.away_team == "Wrexham"
        )
        self.assertEqual(len(target_week), 2)
        self.assertGreater(unobserved_fixture.predicted_home_goals, 0)
        self.assertGreater(unobserved_fixture.predicted_away_goals, 0)

    def test_week_predictions_are_independent_of_that_weeks_results(self) -> None:
        candidate = ModelParameters(
            lookback_matches=2,
            recency_half_life=3,
            prior_strength=4,
            home_edge=1.05,
        )
        options = [candidate]
        original = walk_forward_backtest(
            make_season(),
            candidates=options,
            minimum_tuning_matches=2,
        )
        changed_target_week = walk_forward_backtest(
            make_season(final_week_home_goals=5),
            candidates=options,
            minimum_tuning_matches=2,
        )

        original_week = [
            item for item in original.matches if item.week_start == "2026-08-24"
        ]
        changed_week = [
            item
            for item in changed_target_week.matches
            if item.week_start == "2026-08-24"
        ]
        self.assertEqual(len(original_week), 2)
        self.assertEqual(
            [
                (
                    item.predicted_home_goals,
                    item.predicted_away_goals,
                    item.home_win_probability,
                    item.draw_probability,
                    item.away_win_probability,
                    item.parameters,
                )
                for item in original_week
            ],
            [
                (
                    item.predicted_home_goals,
                    item.predicted_away_goals,
                    item.home_win_probability,
                    item.draw_probability,
                    item.away_win_probability,
                    item.parameters,
                )
                for item in changed_week
            ],
        )
        self.assertGreater(original_week[0].tuning_matches, 0)

    def test_backtest_reports_match_outcomes_and_current_parameters(self) -> None:
        report = walk_forward_backtest(
            make_season(),
            candidates=[
                ModelParameters(
                    lookback_matches=2,
                    recency_half_life=3,
                    prior_strength=4,
                    home_edge=1.05,
                )
            ],
            minimum_tuning_matches=2,
        )

        self.assertEqual(len(report.matches), 8)
        self.assertEqual(report.matches[0].week_start, "2026-08-10")
        self.assertEqual(report.matches[0].actual_outcome, "H")
        self.assertGreaterEqual(report.matches[0].log_loss, 0)
        self.assertGreater(report.tuning_matches, 0)
        self.assertTrue(all(week.bets == 0 and week.roi is None for week in report.weeks))

    def test_backtest_reports_profitability_when_historical_odds_exist(self) -> None:
        frame = make_season().data
        frame["AvgH"] = 100.0
        frame["AvgD"] = 100.0
        frame["AvgA"] = 100.0
        report = walk_forward_backtest(
            FootballData(frame),
            candidates=[
                ModelParameters(
                    lookback_matches=2,
                    recency_half_life=3,
                    prior_strength=4,
                    home_edge=1.05,
                )
            ],
            minimum_tuning_matches=2,
        )

        self.assertTrue(all(match.value_bet_outcome for match in report.matches))
        self.assertTrue(all(match.profit_units is not None for match in report.matches))
        self.assertEqual(sum(week.bets for week in report.weeks), len(report.matches))
        self.assertTrue(all(week.roi is not None for week in report.weeks))


if __name__ == "__main__":
    unittest.main()
