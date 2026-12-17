import { validateEvidence, studyMarkup, selectStudyRows } from "./ui.js";
import { validateChanges, changeMarkup, selectChange, CHANGE_INDICATORS } from "./changes.js";
import { climatePage, initialPair, pairDetail, validateClimateDifferences } from "./climate.js";

const app = document.querySelector("#app");
const status = document.querySelector("#view-status");
const detailState = new Map();
let evidence = null;
let view = "countries";
let selectedYear = null;
let selectedCountry = "all";
let changeSelection = null;
let climatePair = null;
let request = 0;
let loadingError = false;

function rememberDetails() {
  app.querySelectorAll("details[data-detail]").forEach((detail) => detailState.set(detail.dataset.detail, detail.open));
}
function bindDetails() {
  app.querySelectorAll("details[data-detail]").forEach((detail) => {
    detail.open = detailState.get(detail.dataset.detail) ?? false;
    detail.addEventListener("toggle", () => detailState.set(detail.dataset.detail, detail.open));
  });
}
function render(focusId = null) {
  rememberDetails();
  if (!evidence) {
    app.innerHTML = loadingError
      ? '<section class="state-panel error-panel" role="alert"><h2>The archive could not be opened</h2><p>The data file is unavailable or incomplete. No results have been substituted. Try again, or use the original project archives linked below.</p><button class="button button-primary" type="button" id="retry">Try again</button><p><a href="https://github.com/VikramMenon09/eco-evidence/tree/main/examples">Open the archived examples on GitHub</a></p></section>'
      : '<section class="state-panel" role="status"><p>Opening the archived evidence…</p></section>';
    if (loadingError) document.querySelector("#retry").addEventListener("click", () => loadEvidence(true));
    return;
  }
  app.innerHTML = view === "countries" ? studyMarkup(evidence, selectedYear, selectedCountry)
    : view === "changes" ? changeMarkup(evidence, ...changeSelection) : climatePage(evidence, climatePair);
  bindDetails();
  if (view === "countries") {
    document.querySelector("#study-filters").addEventListener("submit", (event) => event.preventDefault());
    document.querySelector("#study-year").addEventListener("change", (event) => {
      const year = Number(event.target.value);
      if (!evidence.study.years.includes(year)) return;
      selectedYear = year;
      render("study-year");
    });
    document.querySelector("#study-country").addEventListener("change", (event) => {
      const country = event.target.value;
      if (country !== "all" && !evidence.study.countries.some((item) => item.code === country)) return;
      selectedCountry = country;
      render("study-country");
    });
    const rows = selectStudyRows(evidence.study, selectedYear, selectedCountry);
    status.textContent = `${selectedYear}: ${rows.length} ${rows.length === 1 ? "country record" : "country records"}. ${rows.filter((row) => row.pair_complete === "true").length} with both measures available.`;
  } else if (view === "changes") {
    document.querySelector("#change-filters").addEventListener("submit", (event) => event.preventDefault());
    ["change-indicator", "change-from", "change-to", "change-country"].forEach((id, index) => {
      document.getElementById(id).addEventListener("change", (event) => {
        const next = [...changeSelection];
        next[index] = index === 1 || index === 2 ? Number(event.target.value) : event.target.value;
        try { selectChange(evidence, ...next); } catch { render(id); return; }
        changeSelection = next;
        render(id);
      });
    });
    const [alias, from, to] = changeSelection;
    const { rows } = selectChange(evidence, ...changeSelection);
    status.textContent = `${CHANGE_INDICATORS[alias].label}, ${from} to ${to}: ${rows.length} ${rows.length === 1 ? "country record" : "country records"}. ${rows.filter((row) => row.absolute_change.status === "calculated").length} with both endpoints available.`;
  } else {
    document.querySelector(".pair-chart").addEventListener("change", (event) => {
      const pair = evidence.climate.differences.rows.find((row) => row.to.year === Number(event.target.value));
      if (!pair) return;
      climatePair = pair;
      document.querySelector("#pair-detail").innerHTML = pairDetail(pair);
    });
    const counts = evidence.climate.differences.summary;
    status.textContent = `Global atmospheric carbon dioxide. ${counts.requested_year_count} years requested, ${counts.calculated_count} of ${counts.interval_count} changes available.`;
  }
  if (focusId) document.getElementById(focusId)?.focus();
}
function route(focusHeading = false) {
  view = location.hash === "#climate" ? "climate" : location.hash === "#changes" ? "changes" : "countries";
  document.querySelectorAll("[data-route]").forEach((link) => {
    if (link.dataset.route === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  const pages = {
    countries: ["Compare countries.", "Explore domestic output per person and renewable energy use across six countries, with exact values and source archives.", "Country study"],
    changes: ["See what changed.", "Choose a measure and two years. Read the difference, keep the missing values, and trace every result to its source.", "Year changes"],
    climate: ["Global CO₂ over time.", "Compare consecutive years and see the NOAA annual means behind each change.", "Global CO₂"],
  };
  document.querySelector("#page-title").textContent = pages[view][0];
  document.querySelector("#hero-copy").textContent = pages[view][1];
  document.title = `EcoEvidence — ${pages[view][2]}`;
  render();
  if (focusHeading) document.querySelector("#page-title").focus();
}
async function loadEvidence(afterRetry = false) {
  const currentRequest = ++request;
  loadingError = false;
  evidence = null;
  status.textContent = "";
  render();
  try {
    const response = await fetch("./data.json", { cache: "no-cache" });
    if (!response.ok) throw new Error("Archive request failed.");
    const data = validateClimateDifferences(validateChanges(validateEvidence(await response.json())));
    if (currentRequest !== request) return;
    evidence = data;
    selectedYear = data.study.default_year;
    climatePair = initialPair(data.climate.differences);
    selectedCountry = "all";
    changeSelection = [data.changes.default_indicator, data.changes.default_from_year, data.changes.default_to_year, "all"];
    const results = view === "climate" ? "pair-heading" : "results-heading";
    render(afterRetry ? results : null);
  } catch {
    if (currentRequest !== request) return;
    loadingError = true;
    render();
    if (afterRetry) document.querySelector("#retry")?.focus();
  }
}
document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  const main = document.querySelector("#main");
  main.focus();
  main.scrollIntoView();
});
window.addEventListener("hashchange", () => route(true));
route();
loadEvidence();
