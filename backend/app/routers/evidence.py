"""Reviewer-only transient policy inspection."""
from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.authorization import require_reviewer
from app.core.tokens import InvalidAccess
from app.routers import auth
from app.routers.intake import Flow, values
from app.routers.web import templates
from app.routers.web_auth import account_context
from app.services.auth_service import DEVELOPMENT_SCOPE
from app.services.clauses import PDF, extract
from app.services.evidence import Report, Target, report

router = APIRouter(dependencies=[Depends(auth.local), Depends(require_reviewer)])


def view(request, flow, data=None):
    context = account_context(request, flow.identity)
    policies = [p for p in flow.catalogue() if p["index_status"] == "ready"]
    result, pages = None, {}
    question, strategy = "", "hybrid"
    template = "pages/evidence.html"
    if data is not None:
        if request.headers.get("HX-Request") == "true":
            template = "partials/evidence.html"
        policy = next((p for p in policies if str(p["id"]) == data.get("policy")), None)
        if not policy:
            raise HTTPException(403)
        question = data.get("question", "").strip()
        strategy = data.get("strategy")
        if (set(data) != {"question", "strategy", "policy"} or strategy not in ("hybrid", "cross")
                or not 3 <= len(question) <= 300 or not question.isprintable()
                or not any(c.isalpha() for c in question)):
            result = Report("Check your question", "Enter one line of 3 to 300 characters including words.")
            question = ""
        else:
            target = Target(policy["id"], policy["version"], DEVELOPMENT_SCOPE)
            try:
                result = report(flow, target, question, strategy == "cross")
                if result.citations:
                    source, _ = extract(PDF.read_bytes())
                    pages = {i: source[i-1] for citation in result.citations
                             for i in range(citation.chunk.page, citation.chunk.end_page+1)}
            except (HTTPException, InvalidAccess):
                raise
            except PermissionError:
                raise HTTPException(403) from None
            except Exception:
                result = Report("Retrieval unavailable", "Try a shorter question or check the local index and models.")
    context.update(page="evidence", reviewer=True, steward=flow.manage, heading="Policy evidence",
                   intro="Inspect verified wording and exceptions before reviewing a claim.",
                   policies=policies, question=question, strategy=strategy, result=result, pages=pages)
    return templates.TemplateResponse(request, template, context, headers={"Cache-Control": "private, no-store"})


@router.get("/evidence")
def inspect_policy(request: Request, flow: Flow):
    return view(request, flow)


@router.post("/evidence")
def inspect_question(request: Request, flow: Flow, data=Depends(values)):
    return view(request, flow, data)
