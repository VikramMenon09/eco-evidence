import { validateEvidence, studyMarkup, climateMarkup, selectStudyRows } from "./ui.js";

const app = document.querySelector("#app");
const status = document.querySelector("#view-status");
const detailState = new Map();
let evidence = null;
let view = "countries";
let selectedYear = null;
let selectedCountry = "all";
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
  app.innerHTML = view === "countries" ? studyMarkup(evidence, selectedYear, selectedCountry) : climateMarkup(evidence);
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
  } else {
    status.textContent = `${evidence.climate.rows.length} requested years of global atmospheric carbon dioxide, with unavailable years retained.`;
  }
  if (focusId) document.getElementById(focusId)?.focus();
}
function route(focusHeading = false) {
  view = location.hash === "#climate" ? "climate" : "countries";
  document.querySelectorAll("[data-route]").forEach((link) => {
    if (link.dataset.route === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.querySelector("#page-title").textContent = view === "countries" ? "Compare countries." : "Read the global carbon dioxide record.";
  document.querySelector("#hero-copy").textContent = view === "countries" ? "Explore domestic output per person and renewable energy use across six countries, with exact values and source archives." : "Annual atmospheric concentration from NOAA, with reported uncertainty and the source record intact.";
  document.title = `EcoEvidence — ${view === "countries" ? "Country study" : "Global CO₂"}`;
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
    const data = validateEvidence(await response.json());
    if (currentRequest !== request) return;
    evidence = data;
    selectedYear = data.study.default_year;
    selectedCountry = "all";
    render(afterRetry ? "results-heading" : null);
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
