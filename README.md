# Football Predictions

A Python application that estimates match outcomes and match statistics for English football competitions. It loads only the current season's CSV from [football-data.co.uk](https://www.football-data.co.uk/) and applies rolling team averages and an independent Poisson model to goals. The active football season is inferred automatically using the August-to-July season calendar.

## Supported competitions

| Code | Competition |
|---|---|
| `E0` | Premier League |
| `E1` | Championship |
| `E2` | League One |
| `E3` | League Two |

## Requirements

- Python 3.10 or later
- Internet access for downloading match data, unless a local CSV is supplied

Install dependencies:

```powershell
py -m pip install -r requirements.txt
```

## Run the application

Start the web application:

```powershell
py app.py
```

Open `http://127.0.0.1:5000` in a browser. Select a competition, home team, and away
team, then choose **Predict match**. The app automatically uses the current season.

### Web app features

- Competition dropdown for the Premier League, Championship, League One, and League Two
- Current season selected automatically (no season picker)
- Home and away team dropdowns loaded from the selected competition
- Predicted goals, win/draw/away probabilities, decimal odds, shots, shots on target,
  and corners
- Data visualisation tab with team season totals and averages
- Match-by-match charts for goals, shots, shots on target, corners, and cards
- Season win/draw/loss breakdown and recent-form display
- Responsive interface for desktop and mobile

## Command-line application

Run from the repository root:

```powershell
py main.py --competition E0 --home Arsenal --away Chelsea
```

The application prompts for team names when `--home` or `--away` is omitted.

Write the result to a file:

```powershell
py main.py --competition E1 --home "Norwich" --away "Ipswich" --output outputs/prediction.txt
```

Display command help:

```powershell
py main.py --help
```

## Command options

- `--competition`: league code (`E0`, `E1`, `E2`, or `E3`)
- `--home`: exact home team name
- `--away`: exact away team name
- `--output`: text file for the prediction

## How it works

1. `FootballData` downloads or reads a match CSV and validates its required columns.
2. `predict_match` calculates recent goal, shot, shot-on-target, and corner averages.
3. Attack and defence strength values are compared with league averages.
4. The predicted goal totals feed a Poisson distribution over scores from 0-0 to 9-9.
5. Probabilities are summed for home win, draw, and away win outcomes.
6. The CLI prints the result and can save it to a text file.

## Project structure

```text
main.py                         Application entry point
football_predictions/
  __init__.py                   Public package exports
  data.py                       CSV/download handling and validation
  model.py                      Prediction calculations
  cli.py                        Command-line interface
active_files/                   Earlier working scripts retained for reference
analysis/                       Earlier experimental analysis
files_in_progress/              Experimental API integrations
redundant_files/                Superseded implementation files
```

Predictions are statistical estimates, not guaranteed outcomes. Match data quality and stale seasons can materially affect results.
