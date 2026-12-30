"""The evidence pack: one ZIP an administrator hands to an auditor.

It holds the audit log for a period with its seals, a script that re-checks those seals
without this system, who has access and how they sign in, and the security settings in
force. Everything in it is read from the running system at the moment of export.
"""
import csv
import io
import json
import zipfile
from datetime import datetime
from typing import Optional

from backend.app.platform import audit

VERIFY_SCRIPT = '''#!/usr/bin/env python3
"""Re-check the seals of audit-log.jsonl without the system that wrote it.

    python3 verify_audit_log.py audit-log.jsonl

Every entry carries the SHA-256 hash of its own content and of the entry before it.
Changing, removing or inserting an entry breaks the chain from that point on.
Needs only Python 3.8 or later; no other software.
"""
import hashlib
import json
import sys

FIELDS = ("id", "chain", "seq", "prev_hash", "user_id", "user_email", "action", "entity_type", "entity_id",
          "detail", "ip_address", "timestamp")


def seal(entry):
    content = [entry[field] for field in FIELDS]
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def main(path):
    entries = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    entries = sorted((e for e in entries if e.get("seq") is not None), key=lambda e: e["seq"])
    if not entries:
        print("No sealed entries in this file.")
        return 0
    previous = None
    for entry in entries:
        if seal(entry) != entry["entry_hash"]:
            print(f"FAILED: entry {entry['seq']} was changed after it was written.")
            return 1
        if previous is not None:
            if entry["seq"] != previous["seq"] + 1:
                print(f"FAILED: entries between {previous['seq']} and {entry['seq']} are missing.")
                return 1
            if entry["prev_hash"] != previous["entry_hash"]:
                print(f"FAILED: entry {entry['seq']} does not follow entry {previous['seq']}.")
                return 1
        previous = entry
    print(f"OK: {len(entries)} entries, numbers {entries[0]['seq']} to {previous['seq']}, form an unbroken chain.")
    print(f"Hash of the last entry: {previous['entry_hash']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "audit-log.jsonl"))
'''

MAX_ENTRIES = 100_000        # in one pack; a pack that reaches it says so at the top of its README

_README = """ComplyLine evidence pack
=======================

Organisation:  {organisation}
Prepared:      {prepared} (UTC)
Prepared by:   {prepared_by}
Period:        the {days} days up to the moment of export

What is in this pack
--------------------
audit-log.csv            Every recorded action in the period, newest first, for reading.
audit-log.jsonl          The same entries, one per line, exactly as sealed. Used by the check below.
audit-chain.json         The result of checking the whole audit log (not only this period) at export.
verify_audit_log.py      A short script that re-checks the seals in audit-log.jsonl on any computer.
access-review.csv        Everyone with an account: role, whether active, how they sign in, last sign-in.
security-settings.json   The security settings in force at export. It contains no passwords or keys.
library-sources.csv      The regulation sources the reviews draw on.
accuracy-check.json      The latest accuracy check: how many deliberately planted problems the analysis
                         found in the test documents, and its false alarms. Empty if none has been run.

How the audit log is protected
------------------------------
Each entry carries a SHA-256 hash of its own content and of the entry before it, so the
entries of an organisation form a chain. An entry cannot be changed, removed or inserted
without breaking every hash after it. The database also refuses any change to, or
removal of, an existing entry.

To check it yourself:   python3 verify_audit_log.py audit-log.jsonl

The hash of the last entry at export is:
    {head}
Keep that value somewhere outside this system. If a later export contains the same entry
number with a different hash, the log was rewritten in between.

Result of the check at export: {result}
{unsealed}
What this pack does not show
----------------------------
It describes this application. It does not cover the hosting provider's controls (network,
backups, encryption of stored data, staff access), which are evidenced by that provider's
own reports. It is a record of what the system holds, not an auditor's opinion.
"""


def _csv(header: list, rows: list) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    for row in rows:
        # A cell that starts with =, +, - or @ would run as a formula in a spreadsheet.
        writer.writerow([("'" + cell) if isinstance(cell, str) and cell[:1] in "=+-@\t\r" else cell for cell in row])
    return out.getvalue()


def _text(value) -> str:
    if isinstance(value, datetime):
        return audit._stamp(value)
    return "" if value is None else str(value)


def build(*, organisation: str, org_id: str, prepared_by: str, days: int, since: datetime, people: list,
          settings_in_force: dict, sources: list, accuracy: Optional[dict] = None) -> bytes:
    entries = audit.get_audit_log(org_id, limit=MAX_ENTRIES, since=since)
    chain = audit.verify_chain(org_id)
    sealed_fields = audit._SEALED + ("entry_hash",)
    lines = []
    for entry in entries:
        if entry.get("seq") is None:
            continue
        record = {key: entry[key] for key in sealed_fields}
        record["timestamp"] = audit._stamp(entry["timestamp"])
        lines.append(json.dumps(record, ensure_ascii=False))
    if chain["intact"]:
        result = f"intact, {chain['sealed_entries']} sealed entries."
    else:
        result = "NOT INTACT. " + chain["problem"]["detail"]
    unsealed = ""
    if chain["unsealed_entries"]:
        unsealed = (f"\n{chain['unsealed_entries']} older entries were written before sealing was introduced. They are "
                    "in audit-log.csv with an empty seal and are not covered by the check.\n")
    if len(entries) >= MAX_ENTRIES:
        # Never let a pack look complete when it is not.
        unsealed += (f"\nINCOMPLETE: the period holds more than {MAX_ENTRIES:,} entries and only the most recent "
                     f"{MAX_ENTRIES:,} are in this pack. Export a shorter period for the rest.\n")
    readme = _README.format(organisation=organisation, prepared=chain["checked_at"], prepared_by=prepared_by,
                            days=days, head=chain["head_hash"] or "(no sealed entries yet)", result=result,
                            unsealed=unsealed)
    files = {
        "README.txt": readme,
        "audit-log.csv": _csv(
            ["number", "time (UTC)", "who", "action", "on", "id", "detail", "ip address", "seal"],
            [[_text(e.get("seq")), _text(e["timestamp"]), _text(e["user_email"]), e["action"], e["entity_type"],
              e["entity_id"], e["detail"], e["ip_address"], _text(e.get("entry_hash"))] for e in entries]),
        "audit-log.jsonl": "\n".join(lines) + ("\n" if lines else ""),
        "audit-chain.json": json.dumps(chain, indent=2),
        "verify_audit_log.py": VERIFY_SCRIPT,
        "access-review.csv": _csv(
            ["email", "name", "role", "active", "signs in with", "created (UTC)", "last sign-in (UTC)"],
            [[p["email"], p["name"], p["role"], "yes" if p["is_active"] else "no", p["sign_in"],
              _text(p.get("created_at")), _text(p.get("last_login"))] for p in people]),
        "security-settings.json": json.dumps(settings_in_force, indent=2, default=_text),
        "library-sources.csv": _csv(["source"], [[source] for source in sources]),
        "accuracy-check.json": json.dumps(
            accuracy or {"note": "No accuracy check has been run for this organisation."}, indent=2, default=_text),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return buffer.getvalue()
