document.querySelectorAll("[data-visibility]").forEach(button => {
  const input = document.getElementById(button.getAttribute("aria-controls"));
  button.hidden = false;
  button.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.setAttribute("aria-label", (show ? "Hide " : "Show ") + button.dataset.visibility);
    button.querySelector("i").className = show ? "bi bi-eye-slash" : "bi bi-eye";
  });
});

document.querySelectorAll("form[data-once]").forEach(form => {
  form.addEventListener("submit", event => {
    if (form.getAttribute("aria-busy") === "true") {
      event.preventDefault();
      return;
    }
    form.setAttribute("aria-busy", "true");
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    submit.textContent = "Please wait…";
    const status = form.querySelector('[role="status"]');
    if (status) status.textContent = "Submitting form";
  });
});

// Revalidate session state when restoring a document from the browser's back/forward cache.
window.addEventListener("pageshow", event => {
  if (event.persisted) window.location.reload();
});
