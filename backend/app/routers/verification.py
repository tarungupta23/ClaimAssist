"""Private reviewer reports for existing submitted extraction attempts only."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from app.core.authorization import require_reviewer
from app.routers import auth
from app.routers.intake import Flow, storage, values
from app.routers.web import templates
from app.routers.web_auth import account_context
from app.services.verification.service import Unavailable, monitored

router = APIRouter(dependencies=[Depends(auth.local),Depends(require_reviewer)])
PATH = "/claims/{cid}/verification/{revision}"
MESSAGES = {
    "schema_pending":"Verification is not installed in this environment.",
    "missing_extraction":"No compatible completed extraction is available yet.",
    "stale":"The source revision or extraction changed. A fresh extraction is needed.",
    "not_run":"A compatible extraction is ready for verification.",
    "invalid_citation":"The policy evidence could not be verified. The report was withheld.",
    "busy":"Another verification is finishing. Refresh shortly."
}


def render(request,flow,cid,revision,publish):
    context=account_context(request,flow.identity)
    context.update(page="verification",heading="Claim verification",intro=f"Submitted revision {revision} · Synthetic hospitalization",
                   reviewer=True,steward=flow.manage,cid=cid,revision=revision)
    with flow.db.begin():
        row=flow.claim(cid)
        if row.status!="submitted" or row.revision!=revision:
            raise HTTPException(409)
    flow.storage=storage()
    try:
        report,docs,sources=monitored(flow,cid,revision,lambda event:setattr(request.state,"verification",event),
                                      publish=publish)
        context.update(report=report,documents={str(k):v for k,v in docs.items()},sources=sources)
    except Unavailable as exc:
        context.update(notice=MESSAGES.get(exc.code,"Check original documents before retrying."),
                       ready=exc.code=="not_run")
    template="partials/verification.html" if request.headers.get("HX-Request")=="true" else "pages/verification.html"
    return templates.TemplateResponse(request,template,context)


@router.get(PATH)
def show(request: Request,flow: Flow,cid: UUID,revision:int):
    return render(request,flow,cid,revision,False)


@router.post(PATH)
def generate(request: Request,flow: Flow,cid: UUID,revision:int,data=Depends(values)):
    if data:
        raise HTTPException(422)
    return render(request,flow,cid,revision,True)
