"""Local HTML and JSON adapters for the same authorized transaction services."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartParser

from app.core import csrf, tokens
from app.core.authorization import Authenticated, require_applicant, require_reviewer
from app.core.responses import is_web
from app.routers import auth
from app.routers.web import templates
from app.routers.web_auth import account_context, fields
from app.schemas import intake as schema
from app.services.intake import Intake
from app.services.storage.local import LocalStorage
from app.services.storage.validation import MAX_BYTES

router = APIRouter(dependencies=[Depends(auth.local)])
Applicant = Depends(require_applicant)
Reviewer = Depends(require_reviewer)


@lru_cache
def storage():
    return LocalStorage(Path(__file__).resolve().parents[2]/"uploads")


def service(request: Request, identity: Authenticated, db: auth.DB):
    settings = request.app.state.auth_settings
    access = tokens.verify(settings, auth.cookie(request, "access"))
    # Resolve private storage only for file operations.
    flow = Intake(db, access, settings.policy_steward_email, None)
    flow.identity = identity
    flow.manage = identity.role == "reviewer" and identity.email == settings.policy_steward_email
    return flow


Flow = Annotated[Intake, Depends(service)]


def display(request, flow, page, heading, **data):
    if not is_web(request):
        return data
    context = account_context(request, flow.identity)
    context.update(page=page, heading=heading, reviewer=flow.identity.role == "reviewer",
                   steward=flow.manage, intro="Synthetic hospitalization records only. No real insurance or payments.",
                   **data)
    return templates.TemplateResponse(request, "pages/intake.html", context)


def result(request, url, data):
    return RedirectResponse("/app"+url, 303) if is_web(request) else data


def download(raw, name):
    return Response(raw, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}.pdf"',
                             "Cache-Control": "private, no-store"})


def proof(request, identity, data):
    value = csrf.submitted(request, data.pop("csrf_token", None))
    csrf.check_session(auth.cookie(request, "companion"), value, identity.digest)


async def values(request: Request, identity: Authenticated):
    if is_web(request):
        data = await fields(request)
    else:
        raw = await auth.bounded_body(request, "application/json")
        try:
            data = json.loads(raw)
        except ValueError:
            raise HTTPException(422) from None
    if not isinstance(data, dict) or not all(isinstance(x, str) for x in data.values()):
        raise HTTPException(422)
    proof(request, identity, data)
    return data


async def multipart(request: Request, identity: Authenticated):
    request.app.state.upload_limiter.check(request.client.host, auth.DEVELOPMENT_SCOPE, identity.email)
    headers = request.headers
    if ("content-encoding" in headers or len(headers.getlist("content-type")) != 1 or
            not headers["content-type"].lower().startswith("multipart/form-data;")):
        raise HTTPException(415)
    replacing = request.scope["route"].path.endswith("/resubmit")
    limit = MAX_BYTES * (7 if replacing else 1) + 16384
    length = headers.get("content-length", "0")
    if len(headers.getlist("content-length")) > 1 or not length.isdecimal() or len(length) > 10:
        raise HTTPException(400)
    if int(length) > limit:
        raise HTTPException(413)
    body = bytearray()
    async for chunk in request.stream():
        if len(body)+len(chunk) > limit:
            raise HTTPException(413)
        body.extend(chunk)

    async def chunks():
        yield bytes(body)
        yield b""

    try:
        form = await MultiPartParser(headers, chunks(), max_files=7 if replacing else 1, max_fields=6 if replacing else 3,
                                     max_part_size=1024).parse()
    except Exception:
        raise HTTPException(400) from None
    try:
        if replacing:
            inputs = {}
            files = []
            for field, value in form.multi_items():
                if isinstance(value, UploadFile):
                    files.append((field, value))
                elif field not in inputs:
                    inputs[field] = value
                else:
                    raise HTTPException(422)
            proof(request, identity, inputs)
            yield files, inputs
            return
        data = dict(form)
        file = data.pop("file", None)
        if (len(form) != len(form.multi_items()) or not isinstance(file, UploadFile)
                or not all(isinstance(v, str) for v in data.values())):
            raise HTTPException(422)
        proof(request, identity, data)
        yield file, data
    finally:
        await form.close()


def parse(model, data):
    try:
        return model.model_validate(data)
    except ValidationError:
        raise HTTPException(422) from None


@router.get("/policies", dependencies=[Applicant])
def policies(request: Request, flow: Flow):
    return display(request, flow, "policies", "Policy library", policies=flow.catalogue())


@router.get("/manage-policies", dependencies=[Reviewer])
def management(request: Request, flow: Flow):
    return display(request, flow, "manage-policies", "Policy management", policies=flow.catalogue(True))


@router.post("/policies", dependencies=[Reviewer])
def publish(request: Request, flow: Flow, parts=Depends(multipart)):
    file, data = parts
    if data != {"configuration": "CSHP-2026-v1"} or not flow.manage:
        raise HTTPException(403 if not flow.manage else 422)
    flow.storage = storage()
    p = flow.publish(file)
    return result(request, f"/policies/{p['id']}", p)


@router.get("/policies/{pid}")
def policy(request: Request, flow: Flow, pid: UUID):
    return display(request, flow, "policy", "Policy details", policies=[flow.policy_detail(pid)])


@router.post("/policies/{pid}/verify", dependencies=[Reviewer])
def verify(request: Request, flow: Flow, pid: UUID, data=Depends(values)):
    parse(schema.Verify, data)
    flow.storage = storage()
    return result(request, f"/policies/{pid}", flow.verify(pid))


@router.get("/policies/{pid}/document")
def policy_pdf(flow: Flow, pid: UUID):
    flow.storage = storage()
    return download(flow.policy_detail(pid, True), "CareShield-v1")


@router.get("/dashboard", dependencies=[Applicant])
@router.get("/claims", dependencies=[Applicant])
@router.get("/claims/page/{number}", dependencies=[Applicant])
def claims(request: Request, flow: Flow, number: int = 1):
    dashboard = request.url.path.endswith("/dashboard")
    return display(request, flow, "dashboard" if dashboard else "claims",
                   "Applicant dashboard" if dashboard else "My claims", **flow.listing(number=number))


@router.get("/reviewer", dependencies=[Reviewer])
@router.get("/review-queue", dependencies=[Reviewer])
@router.get("/review-queue/page/{number}", dependencies=[Reviewer])
def queue(request: Request, flow: Flow, number: int = 1):
    home = request.url.path.endswith("/reviewer")
    return display(request, flow, "reviewer" if home else "review-queue",
                   "Reviewer overview" if home else "Review queue", **flow.listing(True, number))


@router.get("/claims/new", dependencies=[Applicant])
def new(request: Request, flow: Flow):
    return display(request, flow, "new", "New Claim", choices=flow.catalogue())


@router.post("/claims", dependencies=[Applicant])
def create(request: Request, flow: Flow, data=Depends(values)):
    row = flow.create(parse(schema.Create, data).policy_id)
    return result(request, f"/claims/{row['id']}", row)


@router.get("/claims/{cid}")
def details(request: Request, flow: Flow, cid: UUID):
    row = flow.detail(cid)
    title = "Hospitalization draft" if row["status"] == "draft" else "Claim details"
    return display(request, flow, "detail", title, claim=row)


@router.post("/claims/{cid}", dependencies=[Applicant])
def edit(request: Request, flow: Flow, cid: UUID, data=Depends(values)):
    data = {k: v or None for k, v in data.items()}
    return result(request, f"/claims/{cid}", flow.edit(cid, parse(schema.Details, data)))


@router.post("/claims/{cid}/documents", dependencies=[Applicant])
def attach(request: Request, flow: Flow, cid: UUID, parts=Depends(multipart)):
    file, data = parts
    flow.storage = storage()
    row = flow.attach(cid, parse(schema.Upload, data), file)
    return result(request, f"/claims/{cid}#documents", row)


@router.get("/claims/{cid}/documents/{did}")
def document(flow: Flow, cid: UUID, did: UUID):
    flow.storage = storage()
    raw, kind = flow.retrieve(cid, did)
    return download(raw, kind)


@router.get("/claims/{cid}/review", dependencies=[Applicant])
def review(request: Request, flow: Flow, cid: UUID):
    row = flow.detail(cid)
    if row["status"] != "draft":
        raise HTTPException(409)
    return display(request, flow, "confirm", "Review submission", claim=row)


@router.post("/claims/{cid}/submit", dependencies=[Applicant])
def submit(request: Request, flow: Flow, cid: UUID, data=Depends(values)):
    flow.storage = storage()
    row = flow.submit(cid, parse(schema.Submit, data))
    return result(request, f"/claims/{cid}", row)


@router.post("/claims/{cid}/assign", dependencies=[Reviewer])
def assign(request: Request, flow: Flow, cid: UUID, data=Depends(values)):
    parse(schema.Verify, data)
    return result(request, f"/claims/{cid}", flow.assign(cid))


@router.post("/claims/{cid}/release", dependencies=[Reviewer])
def release(request: Request, flow: Flow, cid: UUID, data=Depends(values)):
    return result(request, "/review-queue", flow.release(cid, parse(schema.Release, data)))


@router.post("/claims/{cid}/correction", dependencies=[Reviewer])
def correction(request: Request, flow: Flow, cid: UUID, data=Depends(values)):
    return result(request, f"/claims/{cid}", flow.request_correction(cid, parse(schema.Correction, data)))


@router.post("/claims/{cid}/resubmit", dependencies=[Applicant])
def resubmit(request: Request, flow: Flow, cid: UUID, parts=Depends(multipart)):
    files, data = parts
    flow.storage = storage()
    return result(request, f"/claims/{cid}", flow.resubmit(cid, parse(schema.Replacement, data), files))
