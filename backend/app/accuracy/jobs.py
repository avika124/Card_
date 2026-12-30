"""Background job: run the labelled documents through the analysis and score the result.

Each document goes through the same function, prompt, model and reference library as a
submitted document, one after another. Results are saved as each finishes, so the
screen can show progress and a restart continues where it stopped.
"""
import logging

from backend.app.accuracy import repo, scoring
from backend.app.accuracy.cases import ALL_REGULATIONS, CASES
from backend.app.compliance import service
from backend.app.identity.repo import get_user
from backend.app.platform import jobs
from backend.app.platform.audit import log_action
from backend.app.platform.db import now
from backend.app.platform.llm import LLMError

log = logging.getLogger("complyline.accuracy")

KIND = "accuracy.run"


def _record_failure(payload: dict, message: str) -> None:
    run = repo.get(payload.get("run_id", ""), payload.get("org_id", ""))
    if run and run["status"] == "running":
        repo.save(run["id"], run["org_id"], status="failed", finished_at=now(), error=message[:500])


@jobs.register(KIND, max_attempts=2, timeout_seconds=3600, on_give_up=_record_failure)
def run_check(payload: dict) -> dict:
    run = repo.get(payload["run_id"], payload["org_id"])
    if not run:
        raise jobs.PermanentJobError("The run no longer exists.")
    if run["status"] != "running":
        return {"skipped": True}
    results = list(run["results"] or [])
    finished = {result["key"] for result in results}
    for case in CASES:
        if case["key"] in finished:
            continue                    # scored before a restart
        try:
            analysis = service.check_compliance(run["org_id"], case["text"], ALL_REGULATIONS,
                                                purpose="accuracy_check")
            results.append(scoring.score_case(case, analysis.get("findings", [])))
        except LLMError as error:
            # One document that could not be analysed must not look like one that passed.
            results.append({"key": case["key"], "title": case["title"], "control": not case["planted"],
                            "status": "error", "error": str(error)[:300], "problems": [], "false_alarms": [],
                            "minor_notes": [], "not_judged": []})
        repo.save(run["id"], run["org_id"], results=results)

    summary = scoring.summarise(results)
    if summary["documents_done"] == 0:
        raise jobs.PermanentJobError("None of the documents could be analysed. " + results[0].get("error", ""))
    repo.save(run["id"], run["org_id"], status="done", finished_at=now(), summary=summary)
    log_action(run["started_by"], (get_user(run["started_by"]) or {}).get("email"), "accuracy_check",
               "accuracy_run", run["id"],
               f"{summary['caught']} of {summary['planted']} planted problems caught; "
               f"{summary['false_alarms']} false alarms on {summary['controls']} clean documents",
               org_id=run["org_id"])
    return summary
