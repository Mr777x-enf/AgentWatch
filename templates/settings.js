"use strict";
const form = document.querySelector("#settings");
const message = document.querySelector("#message");
const estimate = document.querySelector("#estimate");
const admin = document.querySelector("#admin");
const previewButton = document.querySelector("#preview");
let draftVersion = 0;

function draft() {
  const sampling = JSON.parse(document.querySelector("#policy").value);
  const thresholds = document.querySelector("#thresholds").value.split(",").map(Number);
  return {expected: Number(form.dataset.version), sampling, thresholds};
}

async function requestRevision(path, key) {
  const headers = {"Content-Type":"application/json"};
  if (key !== undefined) headers.Authorization = "Bearer " + key;
  const response = await fetch(path, {method:"POST", headers, body:JSON.stringify(draft())});
  if (!response.ok) {
    const errors = {401:"Check your credentials.",409:"Revision changed. Reload before editing.",
      422:"Check the sampling policy and enter 1–10 increasing whole percentages from 1 to 100."};
    throw new Error(errors[response.status] || "Request failed.");
  }
  return response.json();
}

form.addEventListener("input", function invalidate(event) {
  if (event.target !== admin) {
    draftVersion++;
    estimate.textContent = "";
  }
  message.textContent = "";
});

previewButton.addEventListener("click", async function previewImpact() {
  const version = draftVersion;
  estimate.textContent = "Estimating…";
  try {
    const result = await requestRevision("/v1/config/preview");
    if (version !== draftVersion) return;
    estimate.textContent = "Estimated ordinary selections this month (remaining): " +
      result.before + " → " + result.after + " of " + result.ordinary +
      " at " + (100 * result.effective_rate).toFixed(2) + "% after quota limits. " +
      "Assumes SDK defaults and unchanged priority demand. " +
      (result.priority_changed ? "New priority rules cannot be estimated from aggregate data." : "");
  } catch (error) {
    if (version === draftVersion) estimate.textContent = error instanceof SyntaxError ? "Invalid policy JSON." : error.message;
  }
});

form.addEventListener("submit", async function saveRevision(event) {
  event.preventDefault();
  const credential = admin.value;
  admin.value = "";
  if (!credential) {message.textContent = "Admin key required."; return;}
  try {
    await requestRevision("/v1/admin/config", credential);
    location.reload();
  } catch (error) {
    message.textContent = error instanceof SyntaxError ? "Invalid policy JSON." : error.message;
  }
});
function revealSampling() {
  if (location.hash === "#sampling") {
    const panel = document.getElementById("sampling");
    panel.open = true;
    panel.scrollIntoView();
  }
}
window.addEventListener("hashchange", revealSampling);
revealSampling();

document.getElementById("trace-search")?.addEventListener("input", event => {
  const term = event.target.value.trim().toLowerCase();
  let matches = 0;
  for (const link of document.querySelectorAll("[data-search]")) {
    link.hidden = !link.dataset.search.includes(term);
    if (!link.hidden) matches++;
  }
  document.getElementById("trace-empty").hidden = matches !== 0;
});
