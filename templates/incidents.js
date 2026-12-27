"use strict";
const form = document.querySelector("#triage");
form?.addEventListener("submit", async function saveTriage(event) {
  event.preventDefault();
  const field = document.querySelector("#credential");
  const key = field.value;
  field.value = "";
  const message = document.querySelector("#message");
  try {
    const response = await fetch("/v1/incidents/" + form.dataset.id + "/triage", {
      method:"POST", headers:{"Authorization":"Bearer " + key, "Content-Type":"application/json"},
      body:JSON.stringify({status:document.querySelector("#status").value,
        owner:document.querySelector("#owner").value.trim() || null,
        expected:Number(form.dataset.revision)})
    });
    if (response.ok) location.reload();
    else message.textContent = ({401:"Check the admin key.",404:"Incident not found.",409:"This incident changed. Reload before editing.",422:"Use a short handle with letters, numbers, dots, hyphens or underscores."})[response.status] || "Save failed.";
  } catch { message.textContent = "Network error. Check history before retrying."; }
});
document.querySelector("#copy")?.addEventListener("click", async function copyInstructions() {
  const source = document.querySelector("#instructions");
  const output = document.querySelector("#copied");
  try {
    await navigator.clipboard.writeText(source.value);
    output.textContent = "Copied.";
  } catch {
    source.select();
    output.textContent = "Text selected. Use your system copy shortcut.";
  }
});
