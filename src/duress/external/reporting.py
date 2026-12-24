"""Portable CI and HTML reports from stored evidence; never execute on render."""
import html
import json
import os
import signal
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring


def explain(scenario: dict) -> list[str]:
    """Why a scenario did not pass, from the first trial that decided its status."""
    status = scenario["result"]["status"]
    trial = next((t for t in scenario["trials"] if t["verdict"]["status"] == status), None)
    if status == "PASS" or trial is None:
        return []
    failed = [f"{r['id']}: {r['reason']} {r['identities']}" for r in trial["invariants"]
              if r["status"] == "violated"]
    # A FAIL lists the violated checks among its reasons; they are already shown.
    checks = {f"{r['id']}@{r['version']}" for r in trial["invariants"] if r["status"] == "violated"}
    lines = failed + [reason for reason in trial["verdict"]["reasons"] if reason not in checks]
    if "settlement:crashed" in lines and trial.get("execution", {}).get("exit_code") == -signal.SIGTERM:
        lines.append("the application was ended by SIGTERM: it must finish in-flight work and exit 0")
    if scenario.get("dna_error"):
        lines.append(scenario["dna_error"])
    return lines


def check_destinations(*files: Path | None, directory: Path | None = None) -> None:
    """Refuse an unusable output path before the run, not after its evidence exists."""
    for path in files:
        if path is None:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_dir() or not os.access(path if path.exists() else path.parent, os.W_OK):
            raise ValueError(f"cannot write output file {path}")
    if directory is not None:
        directory.mkdir(parents=True, exist_ok=True)
        if not os.access(directory, os.W_OK):
            raise ValueError(f"cannot write to artifacts directory {directory}")


def junit(record: dict) -> str:
    scenarios = record.get("scenarios", [])
    suite = Element("testsuite", name="duress-business-effects", tests=str(len(scenarios)),
                    failures=str(sum(s["result"]["status"] == "FAIL" for s in scenarios)),
                    skipped=str(sum(s["result"]["status"] == "INCONCLUSIVE" for s in scenarios)))
    for scenario in scenarios:
        case = SubElement(suite,"testcase",classname=record["project"],name=scenario["scenario_id"])
        status = scenario["result"]["status"]
        if status != "PASS":
            element = SubElement(case,"failure" if status == "FAIL" else "skipped",
                                 message="; ".join([status, *explain(scenario)]))
            element.text = json.dumps({"result":scenario["result"],"dna":record.get("dna",[]),
                "trials":[{"trial_id":t["trial_id"],**{k:t["verdict"][k] for k in ("status","reasons")}}
                          for t in scenario["trials"]],
                "violations":[r for t in scenario["trials"] for r in t["invariants"] if r["status"] != "satisfied"]},indent=2)
    return '<?xml version="1.0" encoding="utf-8"?>\n' + tostring(suite,encoding="unicode")


def html_report(record: dict) -> str:
    from ..web import _render, _report_css

    return _render("external_report.html", record=record, css=_report_css(),
                   raw_record=html.escape(json.dumps(record, indent=2)))


def export_run(record: dict, *, output: Path | None = None, junit_path: Path | None = None,
               artifacts: Path | None = None, config: Path | None = None):
    if output:
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps(record,indent=2)+"\n")
    if junit_path:
        junit_path.parent.mkdir(parents=True,exist_ok=True)
        junit_path.write_text(junit(record))
    if artifacts:
        from .manifest import load_project
        from .storage import ProjectStore
        store=ProjectStore(load_project(config).manifest.duress.project)
        artifacts.mkdir(parents=True,exist_ok=True)
        for dna_id in record.get("dna",[]):
            (artifacts/f"{dna_id}.json").write_text(json.dumps(store.load("dna",dna_id)["payload"],indent=2)+"\n")
