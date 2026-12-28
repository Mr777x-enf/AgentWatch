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

function updateConsent(form) {
  const send = form.querySelector('[value="send"]');
  if (send) send.disabled = form.dataset.busy === "yes" || !form.querySelector(".export").checked || !form.querySelector(".charge").checked;
}

workspace.querySelectorAll("form.live").forEach(form => {
  form.addEventListener("change", () => updateConsent(form));
});

async function liveCheck(form, action) {
  if (form.dataset.busy === "yes") return;
  const paid = action === "send";
  const {run, project, model, cap} = form.dataset;
  const caseId = form.dataset.case;
  const key = form.querySelector("input[type=password]");
  const output = form.querySelector("output");
  const options = {headers: {Authorization: "Bearer " + key.value, "X-Preview-Project": project}};
  const actor = form.querySelector(".actor-key");
  if ((paid || action === "resolve") && actor.dataset.required === "1" && !actor.value) {
    output.textContent = "Enter your team admin key for this action.";
    actor.focus();
    return;
  }
  if ((paid || action === "resolve") && actor.value) options.headers["X-Team-Key"] = actor.value;
  let path = "/v1/evaluations/" + run + "/live";
  if (action === "resolve") {
    const amount = form.querySelector(".amount");
    if (!amount.value || !form.querySelector(".verified").checked) {
      output.textContent = "Enter and confirm the provider-verified amount.";
      return;
    }
    path += "/" + encodeURIComponent(caseId) + "/reconcile";
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify({verified:true, amount_micros:amount.valueAsNumber});
  } else if (paid) {
    if (!form.querySelector(".export")?.checked || !form.querySelector(".charge")?.checked) return;
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify({case_id:caseId, model, cap_micros:Number(cap), approve_export:true, approve_charge:true});
  } else {
    path += "/" + encodeURIComponent(caseId);
  }
  form.reset();
  actor.value = "";
  key.value = "";
  form.dataset.busy = "yes";
  form.querySelectorAll("button,input").forEach(control => control.disabled = true);
  output.textContent = paid ? "Submitting one check…" : action === "resolve" ? "Recording cost…" : "Looking up receipt…";
  try {
    const response = await fetch(path, options);
    if (!response.ok) {
      if (response.status === 429) {
        output.textContent = "Monthly live budget exceeded. Refresh to see current totals.";
        return;
      }
      if (response.status === 409) {
        output.textContent = "Receipt is too recent or already settled. Look it up again.";
        return;
      }
      output.textContent = ({401:"Check the project admin key.",403:"Approval rejected.",404:"No matching record for this project.",503:"Live checks are disabled."})[response.status] || "Check the receipt before proceeding.";
      return;
    }
    const result = await response.json();
    form.querySelector(".reconcile").hidden = result.state !== "unknown";
    output.textContent = result.state === "reconciled"
      ? "Verified cost: " + result.verified_micros + " micro-USD. No new request sent."
      : result.state === "completed"
      ? result.verdict + " · " + result.input_tokens + " input tokens · " + result.output_tokens + " output tokens"
      : "Outcome unknown. Check provider usage before taking further action.";
    const send = form.querySelector('[value="send"]');
    if (send) send.remove();
  } catch {
    output.textContent = "Connection interrupted. Look up the receipt before proceeding.";
  } finally {
    delete form.dataset.busy;
    form.querySelectorAll("button,input").forEach(control => control.disabled = false);
    updateConsent(form);
  }
}

const receipts = document.querySelector("#receipts");
const older = receipts.querySelector('[value="older"]');
receipts.querySelectorAll("select,input[type=search]").forEach(field => {
  field.addEventListener("input", () => { older.hidden = true; });
});
function revealReceipt() {
  if (!location.hash.startsWith("#receipt-")) return;
  const target = document.getElementById(location.hash.slice(1));
  if (target) {
    for (let node = target.parentElement; node; node = node.parentElement) {
      if (node.tagName === "DETAILS") node.open = true;
    }
    target.scrollIntoView();
  }
}
window.addEventListener("hashchange", revealReceipt);
revealReceipt();

async function searchReceipts(form, action) {
  const history = form.querySelector("select").value === "history";
  const query = form.querySelector("input[type=search]").value.trim();
  const actorFilter = form.querySelector(".actor-filter");
  const actor_id = actorFilter.value.trim() || null;
  const key = form.querySelector("input[type=password]");
  const output = form.querySelector("output");
  const records = form.querySelector(".records");
  const headers = {"Content-Type":"application/json", Authorization:"Bearer " + key.value, "X-Preview-Project":form.dataset.project};
  const before = action === "older" ? Number(older.dataset.before) : null;
  key.value = "";
  records.replaceChildren();
  older.hidden = true;
  output.textContent = "Loading receipts…";
  const controls = form.querySelectorAll("select,input,button");
  controls.forEach(control => control.disabled = true);
  try {
    const response = await fetch("/v1/live/receipts", {method:"POST",headers,body:JSON.stringify({history,query,before,actor_id})});
    if (!response.ok) {
      output.textContent = response.status === 422 ? "Check the membership UUID and case or run ID." : "Unable to load receipts. Check the project admin key.";
      return;
    }
    const data = await response.json();
    for (const row of data.items) {
      const link = document.createElement("a");
      link.href = "?dataset=" + row.dataset + "&version=" + row.version + "&run=" + row.run + "#receipt-" + row.case_id;
      link.textContent = row.case_id + " · " + row.run;
      const line = document.createElement("p");
      const attribution = row.actor_kind === "named" ? row.actor_name + " (" + row.actor_id + ")" :
        ({shared:"Shared project admin",system:"System"})[row.actor_kind] || "Not recorded";
      const status = (history ? row.action : row.stale ? "Ready for verification" : "Pending · wait 10 minutes from submission") + " · " + attribution;
      const amount = row.amount_micros == null ? "" : (row.action === "claimed" ? " · approved cap " : " · verified ") + row.amount_micros + " micro-USD";
      line.append(link, document.createElement("br"), status + " · " + new Date(history ? row.recorded : row.created).toLocaleString() + (row.verdict ? " · " + row.verdict : "") + amount);
      if (row.actor_id && !actor_id) {
        const filter = document.createElement("button");
        filter.type = "button";
        filter.textContent = "Filter by this administrator";
        filter.addEventListener("click", () => {
          actorFilter.value = row.actor_id;
          older.hidden = true;
          output.textContent = "Re-enter your project key and search to apply the filter.";
          key.focus();
        });
        line.append(" ", filter);
      }
      records.append(line);
    }
    older.hidden = !data.before;
    older.dataset.before = data.before;
    output.textContent = data.items.length ? data.items.length + " records shown. Select a case to open its receipt." : "No matching records.";
  } catch {
    output.textContent = "Could not load receipts. Try again.";
  } finally {
    controls.forEach(control => control.disabled = false);
  }
}

workspace.addEventListener("submit", async function submitEvaluation(event) {
  event.preventDefault();
  const form = event.target;
  if (form === receipts) return searchReceipts(form, event.submitter?.value);
  if (form.matches(".live")) return liveCheck(form, event.submitter?.value);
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
