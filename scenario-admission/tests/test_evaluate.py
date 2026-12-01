import copy
import json
from pathlib import Path

from scenario_admission.evaluate import evaluate

ROOT = Path(__file__).parents[1]
EXAMPLES = ROOT / "examples"


def _classes(report: dict, which: str = "method") -> list[int]:
    return [item["class_id"] for item in report["reports"][which]["violations"]]


def _load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def test_linear_example_is_clean():
    report = evaluate(_load("linear-ok.json"))
    assert report["reports"]["method"]["violations"] == []


def test_schema_error_stops_pipeline():
    report = evaluate({"operations": []})
    violations = report["reports"]["method"]["violations"]
    assert violations
    assert {item["class_id"] for item in violations} == {1}
    assert {item["layer"] for item in violations} == {"schema"}


def test_unresolved_reference_is_only_class_1():
    document = _load("linear-ok.json")
    document["operations"][1]["resources"] = ["missing-analyzer"]
    report = evaluate(document)
    assert _classes(report) == [1]
    assert "missing-analyzer" in report["reports"]["method"]["violations"][0]["reason"]


def test_version_mismatch_is_class_2_and_baseline_misses_it():
    document = _load("linear-ok.json")
    document["ports"][0]["version"] = "cispr11-old"
    report = evaluate(document, mode="both")
    assert 2 in _classes(report, "method")
    assert _classes(report, "baseline") == []


def test_param_outside_domain():
    document = _load("linear-ok.json")
    document["operations"][1]["params"] = {"power_dbm": 40}
    document["param_domains"] = [
        {"operation": "measure", "param": "power_dbm", "minimum": -30, "maximum": 10}
    ]
    report = evaluate(document)
    assert _classes(report) == [2]


def test_self_loop_is_seen_by_method_and_baseline():
    document = _load("linear-ok.json")
    document["dependencies"].append({"before": "measure", "after": "measure"})
    report = evaluate(document, mode="both")
    assert 3 in _classes(report, "method")
    assert 3 in _classes(report, "baseline")


def test_longer_cycle_is_method_only():
    document = {
        "name": "cycle",
        "operations": [
            {"id": "a", "role": "engineer"},
            {"id": "b", "role": "engineer"},
            {"id": "c", "role": "engineer"},
        ],
        "ports": [],
        "roles": [{"id": "engineer", "operations": ["a", "b", "c"], "ports": []}],
        "resources": [],
        "dependencies": [
            {"before": "a", "after": "b"},
            {"before": "b", "after": "c"},
            {"before": "c", "after": "a"},
        ],
    }
    report = evaluate(document, mode="both")
    assert 3 in _classes(report, "method")
    assert _classes(report, "baseline") == []


def test_declared_iteration_is_not_a_cycle_violation():
    document = _load("linear-ok.json")
    for operation in document["operations"]:
        if operation["id"] in {"load", "measure"}:
            operation["iteration"] = {"declared": True, "exit_condition": "счётчик достиг нуля"}
    document["dependencies"].append({"before": "measure", "after": "load"})
    report = evaluate(document)
    assert 3 not in _classes(report)
    assert report["reports"]["method"]["limitations"]


def test_role_permission_is_method_only():
    document = _load("linear-ok.json")
    document["roles"][1]["operations"] = []
    report = evaluate(document, mode="both")
    assert 4 in _classes(report, "method")
    assert _classes(report, "baseline") == []


def test_parallel_same_resource_is_not_a_deadlock():
    document = _load("resource-deadlock.json")
    document["operations"][1]["resources"] = ["analyzer"]
    document["operations"][2]["resources"] = ["analyzer"]
    report = evaluate(document)
    assert report["reports"]["method"]["violations"] == [], report


def test_crossed_resources_deadlock():
    report = evaluate(_load("resource-deadlock.json"))
    assert 5 in _classes(report)
    assert not any(item["class_id"] != 5 for item in report["reports"]["method"]["violations"])


def test_expected_result_on_non_terminal_is_class_6():
    document = _load("linear-ok.json")
    document["expected"].append({"operation": "load", "port": "limits", "constraint": "файл предела прочитан"})
    report = evaluate(document)
    assert 6 in _classes(report)


def test_read_without_prior_write_is_class_6():
    document = _load("linear-ok.json")
    document["dependencies"] = [
        {"before": "measure", "after": "load"},
        {"before": "load", "after": "report"},
    ]
    report = evaluate(document)
    assert 6 in _classes(report)


def test_xor_branch_is_sound():
    document = {
        "name": "xor",
        "operations": [
            {"id": "preview", "role": "operator", "writes": ["peaks"]},
            {"id": "pass-report", "role": "engineer", "reads": ["peaks"], "writes": ["pass"]},
            {"id": "zoom", "role": "operator", "reads": ["peaks"], "writes": ["zoom-out"]},
        ],
        "ports": [
            {"id": "peaks", "version": "1", "dtype": "list"},
            {"id": "pass", "version": "1", "dtype": "result"},
            {"id": "zoom-out", "version": "1", "dtype": "result"},
        ],
        "roles": [
            {"id": "operator", "operations": ["preview", "zoom"], "ports": ["peaks", "zoom-out"]},
            {"id": "engineer", "operations": ["pass-report"], "ports": ["peaks", "pass"]},
        ],
        "resources": [],
        "dependencies": [],
        "branches": [
            {"id": "after-preview", "kind": "xor", "after": "preview", "options": ["pass-report", "zoom"]}
        ],
        "expected": [
            {"operation": "pass-report", "port": "pass", "constraint": "годное, если список пуст"},
            {"operation": "zoom", "port": "zoom-out", "constraint": "уточнённые частоты"},
        ],
    }
    report = evaluate(document)
    assert report["reports"]["method"]["violations"] == [], report


def test_document_is_not_mutated():
    document = _load("linear-ok.json")
    snapshot = copy.deepcopy(document)
    evaluate(document)
    assert document == snapshot
