"use strict";
const workspace = document.querySelector("#workspace");
const {id, version} = workspace.dataset;
const upload = document.querySelector("#upload");
upload.addEventListener("change", async function importFile() {
  const file = upload.files[0];
  if (!file) return;
  const output = document.querySelector("#dataset output");
  try {
    if (file.size > 65536) throw new Error();
    document.querySelector("#source").value = JSON.stringify(JSON.parse(await file.text()), null, 2);
    output.textContent = "Loaded locally. Check the cases before saving.";
  } catch {
    output.textContent = "Choose valid JSON of at most 64 KiB.";
  }
});

workspace.addEventListener("submit", async function submitEvaluation(event) {
  event.preventDefault();
  const form = event.target;
  const key = form.querySelector("input[type=password]");
  const credential = key.value;
  key.value = "";
  const output = form.querySelector("output");
  output.textContent = "Saving…";
  const buttons = form.querySelectorAll("button");
  buttons.forEach(button => button.disabled = true);
  let path = "/v1/datasets";
  let body;
  try {
    if (form.id === "dataset") {
      if (event.submitter.value === "revise") path += "/" + id + "/versions?expected=" + version;
      body = JSON.parse(document.querySelector("#source").value);
    } else if (form.id === "execute") {
      path += "/" + id + "/versions/" + version + "/runs";
      body = {label:document.querySelector("#label").value, observations:JSON.parse(document.querySelector("#observations").value)};
      const signature = JSON.stringify(body);
      if (form.lastDraft !== signature) {
        form.lastDraft = signature;
        form.runId = crypto.randomUUID();
      }
      body.id = form.runId;
    } else if (form.classList.contains("trial")) {
      path = "/v1/evaluations/" + form.dataset.run + "/trial";
      body = {approved:form.querySelector("input[type=checkbox]").checked, cap_micros:Number(form.dataset.cap)};
    } else if (form.classList.contains("sample")) {
      path = "/v1/evaluations/" + form.dataset.run + "/samples";
      body = {population:form.dataset.population, count:Number(form.querySelector("input[type=number]").value)};
    } else {
      path = "/v1/evaluations/" + form.dataset.run + "/reviews";
      body = {case_id:form.dataset.case, verdict:form.querySelector("select").value};
    }
    const response = await fetch(path, {method:"POST", headers:{"Content-Type":"application/json", Authorization:"Bearer " + credential}, body:JSON.stringify(body)});
    if (!response.ok) {
      if (response.status === 409 && form.classList.contains("trial")) {
        output.textContent = "Check sandbox credits in Billing or reload to see a previous trial.";
        return;
      }
      output.textContent = ({429:"Not enough cases left in this evaluation pool.",401:"Check the project admin key.",404:"Not found for this project.",409:"Name, version or run conflict. Reload to check history.",413:"Request exceeds 64 KiB.",422:"Check required fields, unique case IDs, repository and commit."})[response.status] || "Unable to save.";
      return;
    }
    const result = await response.json();
    if (form.id === "dataset") location.assign("?dataset=" + result.id + "&version=" + result.version);
    else if (form.id === "execute") location.assign("?dataset=" + id + "&version=" + version + "&run=" + result.id);
    else if (form.matches(".sample, .trial")) location.reload();
    else {
      form.querySelector("b").textContent = "Human review: " + result.verdict;
      output.textContent = "Saved.";
    }
  } catch (error) {
    output.textContent = error instanceof SyntaxError ? "Invalid JSON. Check the input." : "Connection failed. Check history before retrying.";
  } finally {
    buttons.forEach(button => button.disabled = false);
  }
});
