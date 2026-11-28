const competition = document.querySelector("#competition");
const homeTeam = document.querySelector("#home-team");
const awayTeam = document.querySelector("#away-team");
const form = document.querySelector("#prediction-form");
const button = document.querySelector("#predict-button");
const status = document.querySelector("#status");
const result = document.querySelector("#result");
const visualisationTeam = document.querySelector("#visualisation-team");
const visualisationMetric = document.querySelector("#visualisation-metric");
const visualisationStatus = document.querySelector("#visualisation-status");
const visualisationContent = document.querySelector("#visualisation-content");
const visualisationEmpty = document.querySelector("#visualisation-empty");
let visualisationData = null;

async function loadTeams() {
  status.textContent = "Loading teams...";
  status.classList.remove("error");
  homeTeam.disabled = true;
  awayTeam.disabled = true;

  try {
    const response = await fetch(
      `/api/teams?competition=${encodeURIComponent(competition.value)}`
    );
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);

    const teams = payload.teams;
    homeTeam.innerHTML = teams.map(team => `<option value="${team}">${team}</option>`).join("");
    awayTeam.innerHTML = teams.map(team => `<option value="${team}">${team}</option>`).join("");
    if (teams.length > 1) awayTeam.selectedIndex = 1;
    visualisationTeam.innerHTML = teams.map(team => `<option value="${team}">${team}</option>`).join("");
    status.textContent = `${teams.length} teams available`;
    visualisationStatus.textContent = "Choose a team";
    visualisationData = null;
    visualisationContent.classList.add("hidden");
    visualisationEmpty.classList.remove("hidden");
    await loadTeamVisualisation();
  } catch (error) {
    status.textContent = error.message;
    status.classList.add("error");
  } finally {
    homeTeam.disabled = false;
    awayTeam.disabled = false;
  }
}

competition.addEventListener("change", loadTeams);

form.addEventListener("submit", async event => {
  event.preventDefault();
  button.disabled = true;
  button.textContent = "Calculating...";

  try {
    const response = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        competition: competition.value,
        home_team: homeTeam.value,
        away_team: awayTeam.value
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

loadTeams();

document.querySelectorAll(".tab-button").forEach(tab => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab-button").forEach(button => button.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach(content => content.classList.remove("active"));
    tab.classList.add("active");
    document.querySelector(`#${tab.dataset.tab}-tab`).classList.add("active");
  });
});

visualisationTeam.addEventListener("change", loadTeamVisualisation);
visualisationMetric.addEventListener("change", renderTeamChart);

async function loadTeamVisualisation() {
  if (!visualisationTeam.value) return;
  visualisationStatus.textContent = "Loading team data...";
  visualisationStatus.classList.remove("error");

  try {
    const response = await fetch(
      `/api/team/${encodeURIComponent(visualisationTeam.value)}?competition=${encodeURIComponent(competition.value)}`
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
