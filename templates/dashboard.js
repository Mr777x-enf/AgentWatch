const rows = [...document.querySelectorAll("[data-trace]")];
const buttons = document.querySelectorAll("[data-op]");
const query = document.querySelector("#query");
const result = document.querySelector("#result");
let operation = "";

function filter_traces() {
  const term = query.value.trim().toLowerCase();
  let count = 0;
  for (const row of rows) {
    row.hidden = Boolean(
      (operation && row.dataset.operation !== operation) ||
      (result.value && row.dataset.status !== result.value) ||
      !(row.dataset.trace + " " + row.textContent).toLowerCase().includes(term)
    );
    if (!row.hidden) count++;
  }
  for (const button of buttons)
    button.setAttribute("aria-pressed", String(operation === button.dataset.op));
  document.querySelector("#total").textContent = count + " of " + rows.length + " traces";
  document.querySelector("#no-match").hidden = count !== 0;
}

for (const button of buttons) button.addEventListener("click", () => {
  operation = operation === button.dataset.op ? "" : button.dataset.op;
  filter_traces();
  document.querySelector("#recent").scrollIntoView({block: "nearest"});
});
query.addEventListener("input", filter_traces);
result.addEventListener("change", filter_traces);
document.querySelector("#reset").addEventListener("click", () => {
  operation = query.value = result.value = "";
  filter_traces();
  query.focus();
});
filter_traces();
