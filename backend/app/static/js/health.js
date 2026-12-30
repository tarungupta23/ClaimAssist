// Keep failures inside the status region, even when no HTML reaches the browser.
const refresh = document.getElementById("refresh");
const result = document.getElementById("result");

refresh.addEventListener("htmx:beforeRequest", () => {
  result.textContent = "Checking application and database…";
});

result.addEventListener("htmx:beforeSwap", (event) => {
  const { xhr } = event.detail;
  // Accept only the server's health fragment, including its safe 503 report.
  const report = xhr.getResponseHeader("X-ClaimAssist-Fragment") === "health";
  event.detail.shouldSwap = report && [200, 503].includes(xhr.status);
  event.detail.isError = !event.detail.shouldSwap;
});

refresh.addEventListener("htmx:afterRequest", (event) => {
  if (!event.detail.successful) {
    result.textContent = "Status check failed. Select Refresh status to retry.";
  }
});
