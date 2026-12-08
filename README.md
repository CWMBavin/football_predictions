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
- Internet access for current-season statistics and fixture schedules

Install dependencies:

```powershell
py -m pip install -r requirements.txt
```

## Run the application

Start the web application:

```powershell
py app.py
```

Open `http://127.0.0.1:5000` in a browser. Choose a league and an upcoming fixture,
then choose **Predict match**. The app automatically uses the current season.

To enable live bookmaker odds, create a `.env` file in the repository root and add your
Odds API key (the file is git-ignored and must not be committed):

```text
ODDS_API_KEY=your-key
```

Install the requirements if needed, then restart the app so it loads `.env`:

```powershell
py -m pip install -r requirements.txt
py app.py
```

Odds retrieval uses one UK-region head-to-head (1X2) request per competition and caches
the response for 15 minutes. Requests are made only when odds are needed for a fixture.
Daily value bets are ranked by expected return using model probabilities and the best
available decimal price. Historical profitability uses positive expected-value picks
and any `AvgH`, `AvgD`, and `AvgA` closing odds present in the season data: one unit is
staked per pick, and matches without those odds are excluded. It reports historical
profitability only when such odds exist; live odds are not substituted for past prices.

### Web app features

- Homepage with corner hamburger navigation to all application sections
- Competition dropdown for the Premier League, Championship, League One, and League Two
- Current season selected automatically (no season picker)
- Upcoming fixture dropdown with kickoff time and team badges
- Fixture schedules and logos from ESPN; prediction statistics from football-data.co.uk
- Quick view of today’s and tomorrow’s fixtures with colour-coded outcome probabilities
- Independent league and team selectors in the visualisation tab
- Model performance tab with an accuracy-over-time chart, week-by-week results, log loss,
  goal error, value-bet ROI, and match details
- The Odds API UK 1X2 bookmaker prices, best available price per outcome, and positive
  expected-value selections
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

## Walk-forward model tuning

Run a current-season backtest from the repository root:

```powershell
py -m football_predictions.backtest --competition E0
```

Save every pre-week prediction and its actual result to CSV:

```powershell
py -m football_predictions.backtest --competition E0 --output outputs/E0-walk-forward.csv
```

The backtest groups completed matches into Monday-to-Sunday weeks. It skips the
opening week because no current-season results are available before it. For each
later week, it selects settings using only predictions and results from earlier
weeks, then predicts the current week's matches. Parameter selection optimizes
win/draw/loss probability log loss, with a 20-match minimum tuning history;
until then it uses the existing six-match, unweighted model. The report includes
weekly and match-level predictions, actual scores, log loss, outcome accuracy,
and goal MAE. The CSV includes the parameter settings used for each week.

The parameter search adjusts recent-match lookback, recency half-life, shrinkage
toward league scoring averages, and home-edge scaling. The web app and normal
CLI predictions use the settings selected from the current season's historical
walk-forward results. The web app caches those settings for the running process.
Only current-season match data is used; results for earlier seasons are not
silently included.

## Command options

- `--competition`: league code (`E0`, `E1`, `E2`, or `E3`)
- `--home`: exact home team name
- `--away`: exact away team name
- `--output`: text file for the prediction

## How it works

1. `FootballData` downloads or reads a match CSV and validates its required columns.
2. The walk-forward tuner compares parameter settings on predictions made before
   each historical week, optimizing outcome log loss without using that week's
   results to tune its predictions.
3. `predict_match` calculates weighted, venue-specific attack and defence
   estimates, shrunk toward the current-season league averages.
4. The predicted goal totals feed independent Poisson distributions, and their
   score probabilities are summed for home win, draw, and away win.
5. The CLI prints the result and can save it to a text file.

## Project structure

```text
main.py                         Application entry point
app.py                          Flask web application and JSON endpoints
football_predictions/
  __init__.py                   Public package exports
  data.py                       Current-season CSV download and validation
  model.py                      Tunable goal model and Poisson probabilities
  backtest.py                   Chronological tuning and backtest report
  cli.py                        Command-line interface
templates/index.html            Web application interface
static/                         Browser scripts and styling
tests/                          Unit and endpoint tests
```

Predictions are statistical estimates, not guaranteed outcomes. Match data quality and stale seasons can materially affect results.
