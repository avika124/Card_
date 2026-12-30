"""The accuracy check: how well the analysis does on documents whose problems are known.

It answers one question with a number instead of an impression: of the problems that
were deliberately put into a set of test documents, how many did the analysis find,
and how often did it raise something serious on a document written to be clean.
"""
from fastapi import APIRouter, Depends, HTTPException

from backend.app.accuracy import repo
from backend.app.accuracy.cases import CASES, SET_VERSION, control_total, planted_total
from backend.app.accuracy.jobs import KIND
from backend.app.identity.deps import require_roles
from backend.app.platform import jobs
from backend.app.platform.audit import log_action
from backend.app.platform.config import get_settings
from backend.app.regulations import kb
from backend.app.regulations.catalog import REGULATIONS

router = APIRouter(prefix="/api/accuracy", tags=["accuracy"])

# Running it uses the AI once per document, so it is for the people answerable for the tool.
allowed = require_roles("admin", "compliance", "legal")

LIMITS = ("This measures the documents listed here, not every document you will submit. The documents are short and "
          "their problems are textbook cases, so real documents are harder. The expected answers were written with "
          "the product, not by your counsel: have Compliance read them before relying on the result.")


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def _brief(run: dict) -> dict:
    return {"id": run["id"], "status": run["status"], "set_version": run["set_version"], "model": run["model"],
            "library_loaded": bool(run["library_loaded"]), "started_at": _iso(run["started_at"]),
            "finished_at": _iso(run["finished_at"]), "started_by_name": run.get("started_by_name"),
            "summary": run["summary"], "error": run["error"], "documents_done": len(run["results"] or [])}


def _full(run: dict) -> dict:
    return {**_brief(run), "results": run["results"] or []}


def _set() -> dict:
    return {
        "version": SET_VERSION, "documents": len(CASES), "planted": planted_total(), "controls": control_total(),
        "cases": [{"key": case["key"], "title": case["title"], "control": not case["planted"], "text": case["text"],
                   "planted": [{"key": problem["key"], "what": problem["what"], "citation": problem["citation"],
                                "regulation": REGULATIONS[problem["regulation"]]["label"]}
                               for problem in case["planted"]]}
                  for case in CASES],
    }


@router.get("")
def overview(user: dict = Depends(allowed)):
    running = repo.running(user["org_id"])
    latest = repo.latest_finished(user["org_id"])
    return {
        "set": _set(), "limits": LIMITS, "model": get_settings().model,
        "library_loaded": kb.stats(user["org_id"])["total_chunks"] > 0,
        "running": _brief(running) if running else None,
        "latest": _full(latest) if latest else None,
        "history": [_brief(run) for run in repo.list_for(user["org_id"])],
    }


@router.post("/runs", status_code=202)
def start(user: dict = Depends(allowed)):
    if repo.running(user["org_id"]):
        raise HTTPException(409, "A check is already running. It usually takes five to ten minutes.")
    run_id = repo.create(user["org_id"], user["id"], SET_VERSION, get_settings().model,
                         kb.stats(user["org_id"])["total_chunks"] > 0)
    jobs.enqueue(KIND, {"run_id": run_id, "org_id": user["org_id"]}, org_id=user["org_id"],
                 dedupe_key=f"accuracy:{user['org_id']}")
    log_action(user["id"], user["email"], "accuracy_check_started", "accuracy_run", run_id,
               f"Set {SET_VERSION}, {len(CASES)} documents", org_id=user["org_id"])
    return {"id": run_id}


@router.get("/runs/{run_id}")
def one(run_id: str, user: dict = Depends(allowed)):
    run = repo.get(run_id, user["org_id"])
    if not run:
        raise HTTPException(404, "Run not found.")
    return _full(run)
