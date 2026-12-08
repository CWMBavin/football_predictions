"""Low-request-cost access to The Odds API."""

from __future__ import annotations

import os
from pathlib import Path
from threading import Lock
import time

from dotenv import load_dotenv
import requests


load_dotenv(Path(__file__).resolve().parent.parent / ".env")

SPORT_KEYS = {
    "E0": "soccer_epl",
    "E1": "soccer_efl_champ",
    "E2": "soccer_england_league1",
    "E3": "soccer_england_league2",
}
ODDS_CACHE_SECONDS = 900
ODDS_API_URL = "https://api.the-odds-api.com/v4/sports/{sport}/odds"
_odds_cache: dict[str, tuple[float, tuple[dict, ...]]] = {}
_odds_cache_lock = Lock()


def _fetch_odds(sport: str) -> tuple[dict, ...]:
    api_key = os.environ.get("ODDS_API_KEY")
    if not api_key:
        raise RuntimeError("Live odds are not configured. Set the ODDS_API_KEY environment variable.")

    try:
        response = requests.get(
            ODDS_API_URL.format(sport=sport),
            params={
                "apiKey": api_key,
                "regions": "uk",
                "markets": "h2h",
                "oddsFormat": "decimal",
                "dateFormat": "iso",
            },
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError("Could not retrieve live odds from The Odds API.") from exc

    if not isinstance(payload, list):
        raise RuntimeError("The Odds API returned an unexpected response.")
    return tuple(payload)


def competition_odds(competition: str) -> tuple[dict, ...]:
    """Fetch one h2h market/region per competition, cached for 15 minutes."""
    sport = SPORT_KEYS.get(competition)
    if sport is None:
        raise ValueError(f"Unknown competition: {competition}")
    with _odds_cache_lock:
        cached = _odds_cache.get(sport)
        if cached and time.monotonic() - cached[0] < ODDS_CACHE_SECONDS:
            return cached[1]
        events = _fetch_odds(sport)
        _odds_cache[sport] = (time.monotonic(), events)
        return events


def clear_odds_cache() -> None:
    """Clear cached odds; primarily useful when configuration changes."""
    with _odds_cache_lock:
        _odds_cache.clear()


def is_configured() -> bool:
    """Return whether an Odds API key is available to this process."""
    return bool(os.environ.get("ODDS_API_KEY"))


def best_match_odds(
    events: tuple[dict, ...],
    home_team: str,
    away_team: str,
) -> dict[str, dict[str, str | float]] | None:
    """Return each 1X2 outcome's best available price and bookmaker."""
    matching_event = next(
        (
            event
            for event in events
            if _normalize_team(str(event.get("home_team", ""))) == _normalize_team(home_team)
            and _normalize_team(str(event.get("away_team", ""))) == _normalize_team(away_team)
        ),
        None,
    )
    if matching_event is None:
        return None

    outcomes: dict[str, dict[str, str | float]] = {}
    outcome_names = {
        _normalize_team(str(matching_event.get("home_team", ""))): "home",
        "draw": "draw",
        _normalize_team(str(matching_event.get("away_team", ""))): "away",
    }
    for bookmaker in matching_event.get("bookmakers", []):
        bookmaker_name = str(bookmaker.get("title", ""))
        for market in bookmaker.get("markets", []):
            if market.get("key") != "h2h":
                continue
            for outcome in market.get("outcomes", []):
                side = outcome_names.get(_normalize_team(str(outcome.get("name", ""))))
                try:
                    price = float(outcome.get("price"))
                except (TypeError, ValueError):
                    continue
                if side is None or price <= 1:
                    continue
                if side not in outcomes or price > float(outcomes[side]["price"]):
                    outcomes[side] = {"price": price, "bookmaker": bookmaker_name}

    return outcomes or None


def value_bets(
    odds: dict[str, dict[str, str | float]] | None,
    probabilities: dict[str, float],
) -> list[dict[str, str | float]]:
    """Return positive expected-return 1X2 selections, sorted by value."""
    if not odds:
        return []

    labels = {"home": "Home win", "draw": "Draw", "away": "Away win"}
    bets = []
    for side, selection in odds.items():
        probability = probabilities.get(side, 0) / 100
        price = float(selection["price"])
        expected_value = probability * price - 1
        if expected_value > 0:
            bets.append(
                {
                    "outcome": side,
                    "label": labels[side],
                    "probability": probabilities[side],
                    "odds": price,
                    "bookmaker": str(selection["bookmaker"]),
                    "expected_value": round(expected_value * 100, 2),
                }
            )
    return sorted(bets, key=lambda bet: float(bet["expected_value"]), reverse=True)


def _normalize_team(name: str) -> str:
    return "".join(character.lower() for character in name if character.isalnum())
