const form = document.querySelector(".evidence-form");
function clearEvidence() {
  document.getElementById("evidence-result").textContent =
    "Search interrupted. Check your connection and sign in again if needed.";
}
for (const event of ["htmx:responseError", "htmx:sendError", "htmx:timeout"]) {
  form?.addEventListener(event, clearEvidence);
}
