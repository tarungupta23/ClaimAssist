# How ClaimAssist serves a web page

Enabled development uses [intake pages](../backend/app/templates/pages/intake.html) and a [responsive claim partial](../backend/app/templates/partials/intake.html). The sidebar shows management only for the configured reviewer. Use ordinary CSRF-protected POST forms, including multipart for files. HTMX refreshes the checklist using the protected detail GET. Native navigation works without JavaScript. Dashboard totals, recent activity, saved versions and queue entries come from scoped database queries. See [applicant steps](CLAIM_SUBMISSION_GUIDE.md). The disabled-auth mode retains the original data-free previews.

The [administration workspace](ADMIN_GUIDE.md) uses a shared Jinja template for the overview, account search, confirmation and audit history. Responsive tables switch to labeled rows on narrow screens. Native forms use the existing submission guard, hidden CSRF field and server-side validation. No additional JavaScript is required.

Server-side rendering means FastAPI prepares HTML before sending it to the browser. You can follow the request in Python from the route to the template. This suits a form-based review application and keeps the frontend easy to explain without a separate build. See the [decision and trade-offs](ARCHITECTURE_DECISIONS.md).

## Follow a request

1. The browser asks for `GET /app`. In [web.py](../backend/app/routers/web.py), the router prefix is `/app` and the home route adds an empty suffix.
2. `templates.TemplateResponse(request, "pages/home.html")` renders [home.html](../backend/app/templates/pages/home.html). Jinja2 is a Python template engine. It fills placeholders and combines HTML files.
3. The browser receives HTML and requests the linked styles, icon font and HTMX script from /static. The paths come from the location of web.py, so changing the working directory does not break them.

The home template starts with `{% extends "base.html" %}`. This is inheritance. [base.html](../backend/app/templates/base.html) provides the document structure and includes the navigation and footer. The page fills the title and content blocks. A change to the shared navigation reaches every page that extends the base.

Bootstrap provides CSS classes. For example, `d-flex` arranges elements in a row and `flex-wrap` lets them move onto another line. Bootstrap Icons uses a local font. [main.css](../backend/app/static/css/main.css) supplies ClaimAssist colors and spacing. The development panel uses a small local script. No Bootstrap JavaScript bundle is needed.

## What happens when you click Refresh status?

The button uses these actual HTMX attributes.

```html
hx-get="/app/health" hx-target="#result" hx-swap="innerHTML"
```

HTMX sends a GET request, finds the element with id `result` and replaces its contents with the returned HTML. The button disables itself during the request. The surrounding page stays in place.

1. With APP_ENV=development the panel starts unchecked. Opening it makes no request. The Refresh status button asks for /app/health. HTMX disables the button and shows a spinner. A polite, atomic live region announces loading and then the result.
2. FastAPI reuses the Python functions behind /health and /health/db directly. The first checks liveness. The second runs SELECT 1 in a request session. The HTML handler renders [a fragment](../backend/app/templates/partials/health.html) with the service name, version, database result and UTC time. Jinja escapes display values. No settings object is supplied as display data.
3. HTMX normally skips error responses. [health.js](../backend/app/static/js/health.js) permits a swap only for a marked health report with status 200 or 503. A 503 can still tell you the application responded while PostgreSQL was unavailable. Other failures, network loss or the 20-second client timeout replace stale results with retry guidance. Refresh status runs a new check. There is no automatic polling. The browser timeout does not cancel an already running database operation.

### Environment and errors

Only the exact development environment registers the HTML report and loads its script. The default setting is development, so explicitly set APP_ENV=production on a production host. The static script contains no secrets. Production has no diagnostic button or HTML diagnostic endpoint. Operational JSON checks remain available. Debug pages are disabled even when DEBUG is set.

[Response handling](../backend/app/core/responses.py) selects HTML for /app and JSON for the API. Missing pages, unexpected failures and unavailable services retain 404, 500 and 503 respectively. A full page uses the branded error template and safe links. An HTMX error receives a small message instead of a nested document. Raw exceptions stay private. The page policy limits scripts, styles and requests to this origin. [Authentication forms](AUTH_FRONTEND_GUIDE.md) include session checks, CSRF and role restrictions in enabled development mode. Production transport controls remain future work.

## Phase 2.5B layouts

With AUTH_ENABLED=false start at /app. Explore Dashboard links to /app/dashboard. Its sidebar opens /app/policies, /app/claims and /app/claims/new. Return home to enter the separate reviewer preview at /app/reviewer. Open queue leads to /app/review-queue. The public navigation demonstrates layouts only. It grants no role or access. Enabled mode uses separate protected routes. The login and registration panels stack below desktop sizes. Native POST remains usable without the optional password toggles.

The six explicit GET paths in web.py share one preview function. It uses the registered route to choose a page. It never loads claim records. A dash means the statistic is unavailable. The claim form, file picker and submit button are disabled. The status guide shows vocabulary only.

### How inheritance and components fit together

- [base.html](../backend/app/templates/base.html) loads styles, scripts and the skip link. The public page fills its content block.
- [workspace.html](../backend/app/templates/workspace.html) replaces the layout block for previews. It supplies a page heading, demo label, shared footer and [sidebar](../backend/app/templates/components/sidebar.html). Each child sets heading and intro and fills the workspace block.
- [ui.html](../backend/app/templates/components/ui.html) defines macros, small functions that produce HTML. For example, `{{ ui.action('claims/new','New Claim','plus-lg') }}` makes a link with an icon. The same file defines the logo, field labels, summary, status styles, tables and empty messages.
- [workflow.html](../backend/app/templates/components/workflow.html) is an include. Edit its six steps once to update the landing page and applicant dashboard together.

### Styling and accessibility

Change the :root variables in main.css to adjust the system font, spacing, radius, shadow and palette. Navy anchors navigation, blue marks applicant actions, and teal distinguishes review. Pair each status color with its text. Edit the grid rules for layout and the workspace template for shared structure. Keep the vendor files unchanged.

At 960 pixels and below a native details/summary menu replaces the sidebar. Press Enter to open it and Tab to move through links. At 700 pixels and below forms and workflows stack. Empty preview tables retain claim ID, submission date and status on phones. Before adding live records, include a keyboard-accessible claim detail link in each mobile row. The authorized detail page must show the full policy name, version and INR amount with visible labels. Test both fields on phones and with assistive technology before release. Reduced-motion CSS turns off animation and transitions. The menu itself requires no custom JavaScript.

## Add a page later

Create a file in templates/pages that extends base.html and fills the title and content blocks. Copy the home handler in web.py, give it a unique function name, change the decorator suffix to `"/about"` and use the new template filename. That would produce `/app/about`. Link it in the shared navbar and test the response. For private pages check permissions before rendering. Keep decisions in Python services.

## Run and test from the repository root

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Visit http://127.0.0.1:8000/app and open **Development check** near the footer, then click **Refresh status** in development. Check the application, database result and UTC timestamp. Stop with Ctrl+C. Run the full test suite separately.

```powershell
.\backend\.venv\Scripts\python.exe -m pytest -q backend/tests
```

The [web tests](../backend/tests/test_web.py) inspect HTML and assets. A real browser checks that the JavaScript runs and the icons appear.

## Local dependencies

Jinja2 3.1.6 and python-multipart 0.0.37 are runtime pins. The latter will parse forms and uploads in future phases. Development requirements include the runtime file.

The vendor folders contain [Bootstrap 5.3.8](https://github.com/twbs/bootstrap/tree/v5.3.8) CSS, [Bootstrap Icons 1.13.1](https://github.com/twbs/icons/tree/v1.13.1) CSS and fonts, and [HTMX 2.0.8](https://github.com/bigskysoftware/htmx/tree/v2.0.8) JavaScript. Keep each LICENSE file when updating. The home page loads these assets locally.
