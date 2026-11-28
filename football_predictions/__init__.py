"""Football match prediction package."""

from .data import FootballData
from .model import MatchPrediction, predict_match

__all__ = ["FootballData", "MatchPrediction", "predict_match"]
