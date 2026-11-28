"""Football match prediction package."""

from .data import FootballData
from .model import MatchPrediction, ModelParameters, predict_match

__all__ = ["FootballData", "MatchPrediction", "ModelParameters", "predict_match"]
