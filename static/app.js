const competition = document.querySelector("#competition");
const form = document.querySelector("#prediction-form");
const button = document.querySelector("#predict-button");
const status = document.querySelector("#status");
const result = document.querySelector("#result");
const menuToggle = document.querySelector("#menu-toggle");
const appMenu = document.querySelector("#app-menu");
const fixtureSelect = document.querySelector("#fixture-select");
const fixturePreview = document.querySelector("#fixture-preview");
const quickViewStatus = document.querySelector("#quick-view-status");
const quickViewContent = document.querySelector("#quick-view-content");
const quickViewEmpty = document.querySelector("#quick-view-empty");
const quickViewToday = document.querySelector("#quick-view-today");
const quickViewTomorrow = document.querySelector("#quick-view-tomorrow");
const quickViewTodayHeading = document.querySelector("#quick-view-today-heading");
const quickViewTomorrowHeading = document.querySelector("#quick-view-tomorrow-heading");
const valueBetsContent = document.querySelector("#value-bets-content");
const valueBetsEmpty = document.querySelector("#value-bets-empty");
const quickViewOddsStatus = document.querySelector("#quick-view-odds-status");
const visualisationTeam = document.querySelector("#visualisation-team");
const visualisationCompetition = document.querySelector("#visualisation-competition");
const visualisationMetric = document.querySelector("#visualisation-metric");
const visualisationStatus = document.querySelector("#visualisation-status");
const visualisationContent = document.querySelector("#visualisation-content");
const visualisationEmpty = document.querySelector("#visualisation-empty");
const performanceCompetition = document.querySelector("#performance-competition");
const performanceStatus = document.querySelector("#performance-status");
const performanceContent = document.querySelector("#performance-content");
const performanceEmpty = document.querySelector("#performance-empty");
const performanceSummary = document.querySelector("#performance-summary");
const performanceWeeks = document.querySelector("#performance-weeks");
const performanceMethod = document.querySelector("#performance-method");
const accuracyChart = document.querySelector("#accuracy-chart");
let visualisationData = null;
let fixturesById = new Map();
let performanceRequestId = 0;
let quickViewRequestId = 0;
const modelPerformanceCache = new Map();

async function loadFixtures() {
  status.textContent = "Loading fixtures...";
  status.classList.remove("error");
  fixtureSelect.disabled = true;
  fixtureSelect.innerHTML = "";
  fixturesById = new Map();
  fixturePreview.classList.add("hidden");

  try {
    const response = await fetch(
      `/api/fixtures?competition=${encodeURIComponent(competition.value)}`
    );
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);

    fixturesById = new Map(payload.fixtures.map(fixture => [fixture.id, fixture]));
    const availableFixtures = payload.fixtures.filter(fixture => fixture.prediction_available);
    if (!payload.fixtures.length) {
      fixtureSelect.innerHTML = "<option value=\"\">No upcoming fixtures found</option>";
      status.textContent = "No upcoming fixtures are currently available";
      fixtureSelect.disabled = true;
      return;
    }

    fixtureSelect.innerHTML = payload.fixtures.map(fixture => {
      const kickoff = new Date(fixture.kickoff);
      const dateText = new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short"
      }).format(kickoff);
      const disabled = fixture.prediction_available ? "" : "disabled";
      const label = `${dateText} · ${fixture.home_team} vs ${fixture.away_team}`;
      return `<option value="${escapeHtml(fixture.id)}" ${disabled}>${escapeHtml(label)}</option>`;
    }).join("");
    fixtureSelect.disabled = availableFixtures.length === 0;
    if (availableFixtures.length) {
      fixtureSelect.value = availableFixtures[0].id;
      fixtureSelect.disabled = false;
      status.textContent = `${availableFixtures.length} upcoming matches · ${payload.season.slice(0, 2)}/${payload.season.slice(2)}`;
      showSelectedFixture();
    } else {
      status.textContent = "Fixtures found, but team data is not available for predictions";
    }
  } catch (error) {
    status.textContent = error.message;
    status.classList.add("error");
  }
}

async function loadQuickView() {
  const requestId = ++quickViewRequestId;
  const today = new Date();
  quickViewStatus.textContent = "Loading today’s and tomorrow’s fixtures...";
  quickViewStatus.classList.remove("error");
  quickViewContent.classList.add("hidden");
  quickViewEmpty.classList.remove("hidden");
  quickViewEmpty.textContent = "Loading current fixture schedules and predictions...";

  try {
    const response = await fetch(
      `/api/quick-view?today=${localDateKey(today)}&utc_offset_minutes=${today.getTimezoneOffset()}`
    );
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);
    if (requestId !== quickViewRequestId) return;

    const tomorrow = new Date(today);
    tomorrow.setDate(tomorrow.getDate() + 1);
    quickViewTodayHeading.textContent =
      `Today · ${new Intl.DateTimeFormat(undefined, { weekday: "long", month: "short", day: "numeric" }).format(today)}`;
    quickViewTomorrowHeading.textContent =
      `Tomorrow · ${new Intl.DateTimeFormat(undefined, { weekday: "long", month: "short", day: "numeric" }).format(tomorrow)}`;

    const todayMatches = [];
    const tomorrowMatches = [];
    for (const match of payload.matches) {
      const matchDate = localDateKey(new Date(match.kickoff));
      if (matchDate === payload.today) todayMatches.push(match);
      if (matchDate === payload.tomorrow) tomorrowMatches.push(match);
    }

    const totalMatches = todayMatches.length + tomorrowMatches.length;
    quickViewStatus.textContent = totalMatches
      ? `${totalMatches} matches · ${payload.season.slice(0, 2)}/${payload.season.slice(2)}`
      : "No scheduled matches today or tomorrow";
    quickViewOddsStatus.textContent = payload.odds_status;
    if (!totalMatches) {
      renderValueBets([]);
      quickViewEmpty.textContent = "No upcoming matches are scheduled for today or tomorrow.";
      return;
    }

    quickViewToday.innerHTML = renderQuickViewMatches(todayMatches);
    quickViewTomorrow.innerHTML = renderQuickViewMatches(tomorrowMatches);
    renderValueBets(payload.value_bets || []);
    quickViewOddsStatus.textContent = payload.odds_status;
    quickViewEmpty.classList.add("hidden");
    quickViewContent.classList.remove("hidden");
  } catch (error) {
    if (requestId !== quickViewRequestId) return;
    quickViewStatus.textContent = error.message;
    quickViewStatus.classList.add("error");
    renderValueBets([]);
    quickViewOddsStatus.textContent = "Live odds could not be loaded.";
    quickViewEmpty.textContent = "Today’s and tomorrow’s fixtures could not be loaded.";
  }
}

function localDateKey(value) {
  const date = value instanceof Date ? value : new Date(value);
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0")
  ].join("-");
}

function renderQuickViewMatches(matches) {
  if (!matches.length) {
    return '<p class="quick-view-no-matches">No upcoming matches scheduled.</p>';
  }

  return matches.map(match => {
    const kickoff = new Date(match.kickoff);
    const teams = `
      <div class="quick-view-team">
        ${match.home_logo ? `<img src="${escapeHtml(match.home_logo)}" alt="" loading="lazy">` : ""}
        <strong>${escapeHtml(match.home_team)}</strong>
      </div>
      <span class="quick-view-versus">vs</span>
      <div class="quick-view-team quick-view-team-away">
        <strong>${escapeHtml(match.away_team)}</strong>
        ${match.away_logo ? `<img src="${escapeHtml(match.away_logo)}" alt="" loading="lazy">` : ""}
      </div>
    `;
    const probabilities = match.prediction_available
      ? [
          ["Home win", match.home_win_probability],
          ["Draw", match.draw_probability],
          ["Away win", match.away_win_probability]
        ].map(([label, probability]) => {
          const chance = Number(probability);
          const hue = Math.round(Math.max(0, Math.min(100, chance)) * 1.2);
          return `
            <div class="quick-view-probability" style="--chance-hue: ${hue}">
              <span>${label}</span>
              <strong>${chance.toFixed(1)}%</strong>
            </div>
          `;
        }).join("")
      : '<p class="quick-view-unavailable">Model prediction unavailable for these teams.</p>';
    const marketOdds = match.live_odds
      ? `<div class="quick-view-market-odds">
          ${["home", "draw", "away"].map(side => {
            const selection = match.live_odds[side];
            return selection
              ? `<span>${side === "home" ? "H" : side === "draw" ? "D" : "A"} ${Number(selection.price).toFixed(2)}</span>`
              : "";
          }).join("")}
        </div>`
      : "";

    return `
      <article class="quick-view-match">
        <div class="quick-view-match-meta">
          <span>${escapeHtml(match.competition)}</span>
          <time datetime="${escapeHtml(match.kickoff)}">
            ${new Intl.DateTimeFormat(undefined, { timeStyle: "short" }).format(kickoff)}
          </time>
        </div>
        <div class="quick-view-teams">${teams}</div>
        <div class="quick-view-probabilities">${probabilities}</div>
        ${marketOdds}
      </article>
    `;
  }).join("");
}

function renderValueBets(bets) {
  if (!bets.length) {
    valueBetsContent.classList.add("hidden");
    valueBetsEmpty.classList.remove("hidden");
    return;
  }

  valueBetsEmpty.classList.add("hidden");
  valueBetsContent.classList.remove("hidden");
  valueBetsContent.innerHTML = bets.slice(0, 8).map(bet => `
    <article class="value-bet-card">
      <div>
        <strong>${escapeHtml(bet.home_team)} vs ${escapeHtml(bet.away_team)}</strong>
        <small>${escapeHtml(bet.competition)} · ${escapeHtml(bet.label)} · ${escapeHtml(bet.bookmaker)}</small>
      </div>
      <span class="value-bet-price">${Number(bet.odds).toFixed(2)}</span>
      <span class="value-bet-edge">+${Number(bet.expected_value).toFixed(1)}% expected return</span>
    </article>
  `).join("");
}

function renderMarketOdds(odds, bets, message) {
  const statusElement = document.querySelector("#market-odds-status");
  const grid = document.querySelector("#market-odds-grid");
  const valueBetsElement = document.querySelector("#prediction-value-bets");
  statusElement.textContent = message;
  if (!odds) {
    grid.innerHTML = "";
    valueBetsElement.innerHTML = "";
    return;
  }

  grid.innerHTML = ["home", "draw", "away"].map((side, index) => {
    const selection = odds[side];
    const label = ["Home win", "Draw", "Away win"][index];
    return selection
      ? `<article><span>${label}</span><strong>${Number(selection.price).toFixed(2)}</strong><small>${escapeHtml(selection.bookmaker)}</small></article>`
      : `<article><span>${label}</span><strong>—</strong><small>No price available</small></article>`;
  }).join("");
  valueBetsElement.innerHTML = bets.length
    ? `<strong>Positive expected-value picks:</strong> ${bets.map(bet =>
        `${escapeHtml(bet.label)} at ${Number(bet.odds).toFixed(2)} (+${Number(bet.expected_value).toFixed(1)}% EV)`
      ).join(" · ")}`
    : "No positive expected-value picks at the available prices.";
}

function showSelectedFixture() {
  const fixture = fixturesById.get(fixtureSelect.value);
  if (!fixture) {
    fixturePreview.classList.add("hidden");
    return;
  }

  document.querySelector("#fixture-home-name").textContent = fixture.home_team;
  document.querySelector("#fixture-away-name").textContent = fixture.away_team;
  document.querySelector("#fixture-kickoff").textContent =
    new Intl.DateTimeFormat(undefined, { dateStyle: "full", timeStyle: "short" })
      .format(new Date(fixture.kickoff));
  setTeamBadge("home", fixture.home_logo, fixture.home_team);
  setTeamBadge("away", fixture.away_logo, fixture.away_team);
  fixturePreview.classList.remove("hidden");
}

function setTeamBadge(side, logo, teamName) {
  const image = document.querySelector(`#${side}-logo`);
  const initials = document.querySelector(`#${side}-initials`);
  initials.textContent = teamName.split(/\s+/).map(part => part[0]).join("").slice(0, 3);
  initials.hidden = Boolean(logo);
  image.hidden = !logo;
  image.alt = `${teamName} logo`;
  image.onerror = () => {
    image.hidden = true;
    initials.hidden = false;
  };
  image.src = logo || "";
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, character => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "\"": "&quot;",
    "'": "&#39;"
  })[character]);
}

competition.addEventListener("change", loadFixtures);
fixtureSelect.addEventListener("change", showSelectedFixture);

form.addEventListener("submit", async event => {
  event.preventDefault();
  const fixture = fixturesById.get(fixtureSelect.value);
  if (!fixture || !fixture.prediction_available) {
    status.textContent = "Select a fixture with available current-season team data.";
    status.classList.add("error");
    return;
  }

  button.disabled = true;
  button.textContent = "Calculating...";

  try {
    const response = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        competition: competition.value,
        home_team: fixture.home_team,
        away_team: fixture.away_team
      })
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);

    document.querySelector("#result-title").textContent =
      `${payload.home_team} vs ${payload.away_team}`;
    document.querySelector("#score").textContent =
      `${payload.home_goals.toFixed(2)} - ${payload.away_goals.toFixed(2)} goals`;
    document.querySelector("#home-name").textContent = payload.home_team;
    document.querySelector("#away-name").textContent = payload.away_team;
    document.querySelector("#home-win").textContent =
      `${payload.home_win_probability.toFixed(2)}%`;
    document.querySelector("#draw").textContent =
      `${payload.draw_probability.toFixed(2)}%`;
    document.querySelector("#away-win").textContent =
      `${payload.away_win_probability.toFixed(2)}%`;
    document.querySelector("#home-odds").textContent =
      `${payload.home_win_odds.toFixed(2)}/1`;
    document.querySelector("#draw-odds").textContent =
      `${payload.draw_odds.toFixed(2)}/1`;
    document.querySelector("#away-odds").textContent =
      `${payload.away_win_odds.toFixed(2)}/1`;
    renderMarketOdds(
      payload.live_odds,
      payload.value_bets || [],
      payload.odds_status
    );
    document.querySelector("#shots").textContent =
      `${payload.home_shots.toFixed(2)} - ${payload.away_shots.toFixed(2)}`;
    document.querySelector("#shots-target").textContent =
      `${payload.home_shots_on_target.toFixed(2)} - ${payload.away_shots_on_target.toFixed(2)}`;
    document.querySelector("#corners").textContent =
      `${payload.home_corners.toFixed(2)} - ${payload.away_corners.toFixed(2)}`;

    result.classList.remove("hidden");
    result.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    status.textContent = error.message;
    status.classList.add("error");
  } finally {
    button.disabled = false;
    button.textContent = "Predict match";
  }
});

loadFixtures();
loadVisualisationTeams();

function setAppMenuOpen(isOpen) {
  appMenu.hidden = !isOpen;
  menuToggle.setAttribute("aria-expanded", String(isOpen));
  menuToggle.setAttribute(
    "aria-label",
    isOpen ? "Close navigation menu" : "Open navigation menu"
  );
}

function selectView(viewName) {
  const view = document.querySelector(`#${viewName}-tab`);
  if (!view) throw new Error(`Unknown application view: ${viewName}`);

  const menuWasOpen = !appMenu.hidden;
  document.querySelectorAll(".tab-content").forEach(content => {
    content.classList.remove("active");
  });
  view.classList.add("active");
  setAppMenuOpen(false);
  if (menuWasOpen) menuToggle.focus();

  if (viewName === "quick-view") loadQuickView();
  if (viewName === "performance") loadModelPerformance();
}

menuToggle.addEventListener("click", () => {
  const opening = appMenu.hidden;
  setAppMenuOpen(opening);
  if (opening) {
    const firstItem = appMenu.querySelector("button");
    if (firstItem) firstItem.focus();
  }
});

document.querySelectorAll("[data-tab]").forEach(control => {
  control.addEventListener("click", () => selectView(control.dataset.tab));
});

document.addEventListener("click", event => {
  if (
    !appMenu.hidden
    && !appMenu.contains(event.target)
    && !menuToggle.contains(event.target)
  ) {
    setAppMenuOpen(false);
  }
});

document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !appMenu.hidden) {
    setAppMenuOpen(false);
    menuToggle.focus();
  }
});

visualisationCompetition.addEventListener("change", loadVisualisationTeams);
visualisationTeam.addEventListener("change", loadTeamVisualisation);
visualisationMetric.addEventListener("change", renderTeamChart);
performanceCompetition.addEventListener("change", loadModelPerformance);

async function loadModelPerformance() {
  const requestId = ++performanceRequestId;
  const competitionCode = performanceCompetition.value;
  const cached = modelPerformanceCache.get(competitionCode);
  if (cached) {
    renderModelPerformance(cached);
    return;
  }

  performanceStatus.textContent = "Loading weekly results...";
  performanceStatus.classList.remove("error");
  performanceContent.classList.add("hidden");
  performanceEmpty.classList.remove("hidden");
  performanceEmpty.textContent = "Loading the current-season backtest...";

  try {
    const response = await fetch(
      `/api/model-performance?competition=${encodeURIComponent(competitionCode)}`
    );
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);
    if (requestId !== performanceRequestId) return;

    modelPerformanceCache.set(competitionCode, payload);
    renderModelPerformance(payload);
  } catch (error) {
    if (requestId !== performanceRequestId) return;
    performanceStatus.textContent = error.message;
    performanceStatus.classList.add("error");
    performanceEmpty.textContent = "Weekly model performance could not be loaded.";
  }
}

function renderModelPerformance(payload) {
  const metrics = payload.metrics;
  performanceStatus.classList.remove("error");
  if (!metrics.matches) {
    performanceStatus.textContent = "No evaluated matches";
    performanceContent.classList.add("hidden");
    performanceEmpty.classList.remove("hidden");
    performanceEmpty.textContent = "There are no current-season weeks with enough prior results to evaluate yet.";
    return;
  }

  performanceStatus.textContent =
    `${metrics.matches} matches · ${payload.weeks.length} weeks · ${payload.season.slice(0, 2)}/${payload.season.slice(2)}`;
  performanceEmpty.classList.add("hidden");
  performanceContent.classList.remove("hidden");
  performanceSummary.innerHTML = [
    ["Outcome accuracy", `${(metrics.accuracy * 100).toFixed(1)}%`, "Correct most-likely results"],
    ["Log loss", metrics.log_loss.toFixed(3), "Lower is better"],
    ["Mean goal error", `${metrics.goal_mae.toFixed(2)} goals`, "Average error per team"],
    ["Value-bet ROI", metrics.roi === null ? "N/A" : `${metrics.roi.toFixed(1)}%`, metrics.value_bets ? `${metrics.value_bets} one-unit bets · ${metrics.profit_units.toFixed(2)} units` : "Historical odds unavailable"],
    ["Matches evaluated", metrics.matches, "Across completed weeks"]
  ].map(([label, value, note]) => `
    <article class="performance-card">
      <p>${label}</p>
      <strong>${value}</strong>
      <small>${note}</small>
    </article>
  `).join("");

  performanceMethod.textContent =
    `Results are grouped Monday to Sunday. Each week's forecasts use only matches completed before that week; tuning uses earlier weeks only and begins after ${payload.minimum_tuning_matches} prior predictions. Value-bet ROI stakes one unit only when model probability × recorded AvgH/AvgD/AvgA odds exceeds 1; ROI is per unit staked. Matches without historical bookmaker odds are excluded.`;
  performanceWeeks.innerHTML = payload.weeks.map(week => {
    const date = formatPerformanceDate(week.week_start);
    const tuningHistory = week.tuning_matches < payload.minimum_tuning_matches
      ? `Baseline · ${week.tuning_matches} earlier predictions`
      : `${week.tuning_matches} earlier predictions`;
    const parameters = describeModelParameters(week.parameters);
    const matches = week.match_details.map(match => `
      <li class="performance-match">
        <div class="performance-fixture">
          <strong>${escapeHtml(match.home_team)} vs ${escapeHtml(match.away_team)}</strong>
          <small>${formatPerformanceDate(match.match_date)}</small>
        </div>
        <span><small>Predicted goals</small>${match.predicted_home_goals.toFixed(2)} - ${match.predicted_away_goals.toFixed(2)}</span>
        <span><small>Home / draw / away</small>${match.home_win_probability.toFixed(1)}% / ${match.draw_probability.toFixed(1)}% / ${match.away_win_probability.toFixed(1)}%</span>
        <span><small>Actual result</small>${match.actual_home_goals} - ${match.actual_away_goals} · ${outcomeLabel(match.actual_outcome)}</span>
        <span><small>Value bet</small>${match.value_bet_outcome ? `${outcomeLabel(match.value_bet_outcome)} at ${match.value_bet_odds.toFixed(2)} · ${match.profit_units >= 0 ? "+" : ""}${match.profit_units.toFixed(2)} units` : "No positive EV bet"}</span>
      </li>
    `).join("");

    return `
      <tr>
        <th scope="row">
          <span>${date}</span>
          <small>${parameters}</small>
          <details class="week-match-details">
            <summary>View ${week.matches} match results</summary>
            <ul class="performance-match-list">${matches}</ul>
          </details>
        </th>
        <td>${week.matches}</td>
        <td>${(week.accuracy * 100).toFixed(1)}%</td>
        <td>${week.log_loss.toFixed(3)}</td>
        <td>${week.goal_mae.toFixed(2)}</td>
        <td>${week.roi === null ? "N/A" : `${week.roi.toFixed(1)}%`}</td>
        <td>${tuningHistory}</td>
      </tr>
    `;
  }).join("");
  renderAccuracyChart(payload.weeks);
}

function renderAccuracyChart(weeks) {
  const width = 760;
  const height = 300;
  if (!weeks.length) {
    accuracyChart.setAttribute("viewBox", `0 0 ${width} ${height}`);
    accuracyChart.innerHTML = `
      <title>Weekly outcome accuracy</title>
      <text x="${width / 2}" y="${height / 2}" text-anchor="middle">
        No weekly accuracy data available
      </text>
    `;
    return;
  }

  const margin = { top: 20, right: 18, bottom: 46, left: 48 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const x = index => margin.left + (
    weeks.length === 1 ? plotWidth / 2 : index * plotWidth / (weeks.length - 1)
  );
  const y = accuracy => margin.top + plotHeight * (1 - accuracy);
  let svg = `
    <title>Weekly outcome accuracy</title>
    <desc>Accuracy for ${weeks.length} evaluated matchweeks, from ${escapeHtml(formatPerformanceDate(weeks[0].week_start))} to ${escapeHtml(formatPerformanceDate(weeks[weeks.length - 1].week_start))}.</desc>
    <g class="chart-grid">
  `;

  for (let tick = 0; tick <= 4; tick += 1) {
    const accuracy = tick / 4;
    const gridY = y(accuracy);
    svg += `
      <line x1="${margin.left}" y1="${gridY}" x2="${width - margin.right}" y2="${gridY}"></line>
      <text x="${margin.left - 10}" y="${gridY + 4}" text-anchor="end">${accuracy * 100}%</text>
    `;
  }
  svg += "</g>";

  const points = weeks.map((week, index) => `${x(index)},${y(week.accuracy)}`).join(" ");
  if (weeks.length > 1) {
    svg += `<polyline class="accuracy-line" points="${points}"></polyline>`;
  }
  weeks.forEach((week, index) => {
    const date = formatPerformanceDate(week.week_start);
    svg += `
      <circle class="accuracy-point" cx="${x(index)}" cy="${y(week.accuracy)}" r="5">
        <title>${escapeHtml(date)}: ${(week.accuracy * 100).toFixed(1)}% accuracy across ${week.matches} matches</title>
      </circle>
    `;
  });

  const labelEvery = Math.max(1, Math.ceil(weeks.length / 7));
  weeks.forEach((week, index) => {
    if (index % labelEvery === 0 || index === weeks.length - 1) {
      svg += `
        <text class="accuracy-x-label" x="${x(index)}" y="${height - 12}" text-anchor="middle">
          ${escapeHtml(formatPerformanceShortDate(week.week_start))}
        </text>
      `;
    }
  });

  accuracyChart.setAttribute("viewBox", `0 0 ${width} ${height}`);
  accuracyChart.innerHTML = svg;
}

function formatPerformanceDate(value) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" })
    .format(new Date(`${value}T12:00:00`));
}

function formatPerformanceShortDate(value) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" })
    .format(new Date(`${value}T12:00:00`));
}

function describeModelParameters(parameters) {
  const lookback = parameters.lookback_matches ?? "all";
  const halfLife = parameters.recency_half_life === null
    ? "uniform weighting"
    : `${parameters.recency_half_life} match half-life`;
  return `${lookback}-match window · ${halfLife} · ${parameters.prior_strength} prior · ${parameters.home_edge.toFixed(2)} home edge`;
}

function outcomeLabel(outcome) {
  return { H: "home win", D: "draw", A: "away win" }[outcome] || "unknown";
}

async function loadVisualisationTeams() {
  visualisationStatus.textContent = "Loading teams...";
  visualisationStatus.classList.remove("error");
  visualisationTeam.disabled = true;

  try {
    const response = await fetch(
      `/api/teams?competition=${encodeURIComponent(visualisationCompetition.value)}`
    );
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);

    visualisationTeam.innerHTML = payload.teams
      .map(team => `<option value="${escapeHtml(team)}">${escapeHtml(team)}</option>`)
      .join("");
    visualisationTeam.disabled = payload.teams.length === 0;
    if (payload.teams.length) {
      await loadTeamVisualisation();
    } else {
      visualisationStatus.textContent = "No teams available";
      visualisationContent.classList.add("hidden");
      visualisationEmpty.classList.remove("hidden");
    }
  } catch (error) {
    visualisationStatus.textContent = error.message;
    visualisationStatus.classList.add("error");
    visualisationContent.classList.add("hidden");
    visualisationEmpty.classList.remove("hidden");
  } finally {
    visualisationTeam.disabled = visualisationTeam.options.length === 0;
  }
}

async function loadTeamVisualisation() {
  if (!visualisationTeam.value) return;
  visualisationStatus.textContent = "Loading team data...";
  visualisationStatus.classList.remove("error");

  try {
    const response = await fetch(
      `/api/team/${encodeURIComponent(visualisationTeam.value)}?competition=${encodeURIComponent(visualisationCompetition.value)}`
    );
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);

    visualisationData = payload;
    visualisationStatus.textContent = `${payload.summary.matches} matches`;
    visualisationEmpty.classList.add("hidden");
    visualisationContent.classList.remove("hidden");
    renderSummary(payload);
    renderTeamChart();
    renderResultBreakdown(payload);
    renderRecentForm(payload);
  } catch (error) {
    visualisationStatus.textContent = error.message;
    visualisationStatus.classList.add("error");
    visualisationContent.classList.add("hidden");
    visualisationEmpty.classList.remove("hidden");
  }
}

function renderSummary(payload) {
  const summary = payload.summary;
  const items = [
    ["Matches", summary.matches],
    ["Goals", `${summary.goals} <small>${summary.goals_average} avg</small>`],
    ["Conceded", `${summary.conceded} <small>${summary.conceded_average} avg</small>`],
    ["Shots", `${summary.shots} <small>${summary.shots_average} avg</small>`],
    ["On target", `${summary.shots_on_target} <small>${summary.shots_on_target_average} avg</small>`],
    ["Corners", `${summary.corners} <small>${summary.corners_average} avg</small>`],
    ["Yellow cards", `${summary.yellow_cards} <small>${summary.yellow_cards_average} avg</small>`],
    ["Red cards", summary.red_cards]
  ];

  document.querySelector("#team-summary").innerHTML = items.map(([label, value]) => `
    <article>
      <p>${label}</p>
      <strong>${value}</strong>
    </article>
  `).join("");
}

function metricConfig(metric) {
  const configurations = {
    goals: {
      title: "Goals scored and conceded",
      series: [
        { key: "goals", label: "Goals scored", color: "#6fe2a3" },
        { key: "conceded", label: "Goals conceded", color: "#ff9a76" }
      ]
    },
    shots: {
      title: "Shots and shots conceded",
      series: [
        { key: "shots", label: "Shots", color: "#6fe2a3" },
        { key: "shots_conceded", label: "Shots conceded", color: "#ff9a76" }
      ]
    },
    target: {
      title: "Shots on target",
      series: [
        { key: "shots_on_target", label: "Shots on target", color: "#6fe2a3" },
        { key: "shots_on_target_conceded", label: "Conceded on target", color: "#ff9a76" }
      ]
    },
    corners: {
      title: "Corners",
      series: [
        { key: "corners", label: "Corners won", color: "#6fe2a3" },
        { key: "corners_conceded", label: "Corners conceded", color: "#ff9a76" }
      ]
    },
    cards: {
      title: "Yellow and red cards",
      series: [
        { key: "yellow_cards", label: "Yellow cards", color: "#f7c65a" },
        { key: "red_cards", label: "Red cards", color: "#ef6a72" }
      ]
    }
  };
  return configurations[metric];
}

function renderTeamChart() {
  if (!visualisationData) return;
  const config = metricConfig(visualisationMetric.value);
  const matches = visualisationData.matches;
  const chart = document.querySelector("#team-chart");
  const width = 760;
  const height = 300;
  const margin = { top: 20, right: 18, bottom: 42, left: 38 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const allValues = matches.flatMap(match => config.series.map(series => match[series.key]));
  const maximum = Math.max(1, ...allValues);
  const roundedMaximum = Math.ceil(maximum / 5) * 5;
  const x = index => margin.left + (matches.length === 1 ? plotWidth / 2 : index * plotWidth / (matches.length - 1));
  const y = value => margin.top + plotHeight - (value / roundedMaximum) * plotHeight;

  let svg = `<g class="chart-grid">`;
  for (let index = 0; index <= 4; index += 1) {
    const value = roundedMaximum * index / 4;
    const gridY = y(value);
    svg += `<line x1="${margin.left}" y1="${gridY}" x2="${width - margin.right}" y2="${gridY}"></line>`;
    svg += `<text x="${margin.left - 10}" y="${gridY + 4}" text-anchor="end">${Number(value.toFixed(1))}</text>`;
  }
  svg += "</g>";

  config.series.forEach(series => {
    const points = matches.map((match, index) => `${x(index)},${y(match[series.key])}`).join(" ");
    svg += `<polyline points="${points}" fill="none" stroke="${series.color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"></polyline>`;
    matches.forEach((match, index) => {
      svg += `<circle cx="${x(index)}" cy="${y(match[series.key])}" r="4" fill="${series.color}">
        <title>${match.date}: ${match[series.key]} ${series.label}</title>
      </circle>`;
    });
  });

  const labelEvery = Math.max(1, Math.ceil(matches.length / 8));
  matches.forEach((match, index) => {
    if (index % labelEvery === 0 || index === matches.length - 1) {
      svg += `<text class="x-label" x="${x(index)}" y="${height - 12}" text-anchor="middle">${match.date}</text>`;
    }
  });

  chart.setAttribute("viewBox", `0 0 ${width} ${height}`);
  chart.innerHTML = svg;
  document.querySelector("#chart-title").textContent = config.title;
  document.querySelector("#chart-legend").innerHTML = config.series.map(series => `
    <span><i style="background:${series.color}"></i>${series.label}</span>
  `).join("");
}

function renderResultBreakdown(payload) {
  const summary = payload.summary;
  const total = summary.wins + summary.draws + summary.losses;
  const winPercent = total ? summary.wins / total * 100 : 0;
  const drawPercent = total ? summary.draws / total * 100 : 0;
  const lossPercent = total ? summary.losses / total * 100 : 0;
  const drawStop = winPercent + drawPercent;
  document.querySelector("#result-donut").style.background =
    `conic-gradient(#6fe2a3 0 ${winPercent}%, #f7c65a ${winPercent}% ${drawStop}%, #ef6a72 ${drawStop}% 100%)`;
  document.querySelector("#result-donut").innerHTML =
    `<strong>${summary.wins}</strong><span>wins</span>`;
  document.querySelector("#result-legend").innerHTML = `
    <div><i class="win"></i><span>Wins</span><strong>${summary.wins}</strong></div>
    <div><i class="draw"></i><span>Draws</span><strong>${summary.draws}</strong></div>
    <div><i class="loss"></i><span>Losses</span><strong>${summary.losses}</strong></div>
  `;
}

function renderRecentForm(payload) {
  const recent = payload.matches.slice(-10).reverse();
  document.querySelector("#form-list").innerHTML = recent.map(match => `
    <article class="${match.result}" title="${match.opponent} (${match.venue})">
      <strong>${match.result === "win" ? "W" : match.result === "draw" ? "D" : "L"}</strong>
      <div>
        <span>${match.opponent}</span>
        <small>${match.date} · ${match.goals}-${match.conceded}</small>
      </div>
    </article>
  `).join("");
}
