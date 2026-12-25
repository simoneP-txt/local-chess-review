/* ============================================================
   SUMMARY
   ============================================================ */
let wpChart = null;

function showSummary() {
  showScreen("summary");
  renderSummary();
}

function renderSummary() {
  // the card's ratings: analysis.real_elo is converted to the Chess.com scale
  document.getElementById("summary-white-name").textContent = playerName(meta, "white");
  document.getElementById("summary-black-name").textContent = playerName(meta, "black");
  document.getElementById("summary-white-meta").innerHTML =
    `${flagEmoji(meta.white_country)} Elo ${meta.white_rating || "—"}`;
  document.getElementById("summary-black-meta").innerHTML =
    `Elo ${meta.black_rating || "—"} ${flagEmoji(meta.black_country)}`;

  document.getElementById("summary-white-accuracy").textContent = analysis.accuracy.white.toFixed(1);
  document.getElementById("summary-black-accuracy").textContent = analysis.accuracy.black.toFixed(1);
  document.getElementById("summary-white-elo").textContent = analysis.performance_elo.white;
  document.getElementById("summary-black-elo").textContent = analysis.performance_elo.black;
  document.getElementById("summary-scale").classList.toggle("d-none", meta.site !== "lichess");

  renderPhases();
  renderMoveStats();
  renderChart();
}

function renderPhases() {
  const target = document.getElementById("phases-rows");
  target.innerHTML = "";
  const phases = analysis.phases || {};
  const phaseLabels = {
    opening:    t("summary.phase_opening"),
    middlegame: t("summary.phase_middlegame"),
    endgame:    t("summary.phase_endgame"),
  };
  for (const phaseKey of ["opening", "middlegame", "endgame"]) {
    const ph = phases[phaseKey] || {};
    const w = ph.white || {};
    const b = ph.black || {};

    const icon = (label) => label
      ? `<span class="phase-icon ${TAG_META[label].className}" title="${tagLabel(label)}">${TAG_META[label].symbol}</span>`
      : `<span class="phase-icon empty">—</span>`;

    const row = document.createElement("div");
    row.className = "phase-row";
    row.innerHTML = `
      <div>${icon(w.label)}</div>
      <div class="phase-name">${phaseLabels[phaseKey]}</div>
      <div>${icon(b.label)}</div>
    `;
    target.appendChild(row);
  }
}

function renderMoveStats() {
  const target = document.getElementById("moves-stats");
  target.innerHTML = "";
  const counts = analysis.move_counts;

  for (const cls of Object.keys(TAG_META)) {
    const w = counts.white[cls] || 0;
    const b = counts.black[cls] || 0;
    if (w === 0 && b === 0) continue;
    const meta_ = TAG_META[cls];
    const row = document.createElement("div");
    row.className = "stat-move-row";
    row.innerHTML = `
      <div class="stat-move-count white-bg">${w}</div>
      <div class="stat-move-tag">
        <span class="badge-circle ${meta_.className}">${meta_.symbol}</span>
        <span>${tagLabel(cls)}</span>
      </div>
      <div class="stat-move-count black-bg">${b}</div>
    `;
    target.appendChild(row);
  }
}

/* ============================================================
   EVAL CHART (split area chart)
   ============================================================ */
function renderChart() {
  if (wpChart) { wpChart.destroy(); wpChart = null; }

  const labels = [0, ...analysis.wp_series.map((p) => p.ply)];
  const values = [50, ...analysis.wp_series.map((p) => p.wp_white)];
  const dotColors = ["transparent", ...analysis.wp_series.map((p) => TAG_META[p.classification]?.color || "#888")];
  const dotRadii = [0, ...analysis.wp_series.map((p) =>
    ["blunder", "mistake", "miss", "brilliant", "great"].includes(p.classification) ? 5 : 3.2
  )];

  const ctx = document.getElementById("wp-chart").getContext("2d");

  // Plugin that draws the clean zero line (50%) at the chart center.
  const zeroLinePlugin = {
    id: "zeroLine",
    beforeDatasetsDraw(chart) {
      const { ctx, chartArea, scales } = chart;
      if (!chartArea) return;
      const y = scales.y.getPixelForValue(50);
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(chartArea.left, y);
      ctx.lineTo(chartArea.right, y);
      ctx.strokeStyle = "rgba(180,180,180,0.55)";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.restore();
    },
  };

  wpChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [{
        label: "WP White",
        data: values,
        borderColor: "rgba(180,180,180,0.85)",
        borderWidth: 1.2,
        tension: 0.18,
        pointRadius: dotRadii,
        pointHoverRadius: 7,
        pointBackgroundColor: dotColors,
        pointBorderColor: "#ffffff",
        pointBorderWidth: 1,
        // Two-color fill: solid WHITE above 50%, dark/black BELOW.
        fill: {
          target: { value: 50 },
          above: "rgba(245,243,238,0.96)",
          below: "rgba(20,18,16,0.96)",
        },
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { top: 4, bottom: 4, left: 2, right: 2 } },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const idx = ctx.dataIndex;
              if (idx === 0) return t("review.initial_position");
              const p = analysis.wp_series[idx - 1];
              const sym = TAG_META[p.classification]?.symbol || "";
              return `Ply ${p.ply} (${p.color === "white" ? "W" : "B"}): WP ${p.wp_white}% · ${sym} ${tagLabel(p.classification)}`;
            },
          },
        },
      },
      scales: {
        // No grid, no ticks. The zero line is drawn by the plugin.
        y: { min: 0, max: 100, display: false, grid: { display: false } },
        x: { display: false, grid: { display: false } },
      },
    },
    plugins: [zeroLinePlugin],
  });
}

document.getElementById("btn-start-review").addEventListener("click", () => {
  showScreen("moves");
  setupBoard();
  renderPlayerCards();
  renderMovesList();
  renderAccuracy();
  goToPly(0);
  setTimeout(() => board.resize(), 50);
});

// Hidden too: the way back from the moves does not draw it again.
document.addEventListener("langchange", () => {
  if (wpChart) renderSummary();
});
