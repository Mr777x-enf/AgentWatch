"use strict";
const state = document.querySelector("#workspace").dataset;
const form = document.querySelector("#control");
const progress = document.querySelector("#poll");
const requestId = crypto.randomUUID();

async function pollJob() {
  try {
    const response = await fetch("/v1/fixes/" + state.job);
    if (!response.ok) throw new Error();
    const job = await response.json();
    if (!["queued","running","retrying"].includes(job.status)) {
      location.reload();
      return;
    }
    progress.textContent = "Worker status: " + job.status + " · attempt " + job.attempts;
    setTimeout(pollJob, 1500);
  } catch {
    progress.textContent = "Cannot read job status. Refresh to retry.";
  }
}
if (progress) setTimeout(pollJob, 800);

form?.addEventListener("submit", async function submitDecision(event) {
  event.preventDefault();
  const key = document.querySelector("#admin");
  const credential = key.value;
  key.value = "";
  const message = document.querySelector("#message");
  const submit = form.dataset.mode === "approve";
  const path = submit ? "/v1/incidents/" + state.incident + "/fixes" : "/v1/fixes/" + state.job + "/decision";
  const payload = submit ? {
    id:requestId, trace:state.trace, revision:Number(state.revision), occurrences:Number(state.count),
    generator:state.generator, repository:"sample", commit:"v2", cap_micros:0,
    approved:document.querySelector("#approval").checked, allow_fixture:document.querySelector("#permission").checked
  } : {action:event.submitter.value};
  const buttons = form.querySelectorAll("button");
  buttons.forEach(button => button.disabled = true);
  try {
    const response = await fetch(path, {method:"POST", headers:{"Content-Type":"application/json", Authorization:"Bearer " + credential}, body:JSON.stringify(payload)});
    if (!response.ok) {
      message.textContent = ({401:"Check the project admin key.",403:"Explicit approval required.",404:"Fixture not available.",409:"Evidence or job state changed. Refresh before continuing.",422:"Invalid approval scope."})[response.status] || "Request failed.";
      return;
    }
    if (submit) location.assign("/fixes?incident=" + state.incident + "&job=" + (await response.json()).job_id);
    else location.reload();
  } catch {
    message.textContent = "Connection lost. Refresh to check job history.";
  } finally {
    buttons.forEach(button => button.disabled = false);
  }
});
