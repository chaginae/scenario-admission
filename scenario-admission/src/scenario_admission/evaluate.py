from __future__ import annotations

from collections import defaultdict

import networkx as nx

from scenario_admission.model import Scenario, Violation, parse_scenario, violation
from scenario_admission.workflow import check_workflow


def evaluate(document: object, mode: str = "method", marking_limit: int = 20000) -> dict:
    if mode not in {"method", "baseline", "both"}:
        raise ValueError("mode должен быть method, baseline или both")

    scenario, fatal = parse_scenario(document)
    name = document.get("name", "") if isinstance(document, dict) else ""
    if scenario is None:
        packed = _pack(fatal, [])
        reports = {}
        if mode in {"method", "both"}:
            reports["method"] = packed
        if mode in {"baseline", "both"}:
            reports["baseline"] = packed
        return {"scenario": name, "mode": mode, "reports": reports}

    reports = {}
    if mode in {"method", "both"}:
        graph_violations, graph_limitations = _graph(scenario)
        net_violations, net_limitations = check_workflow(scenario, marking_limit)
        reports["method"] = _pack(
            _contracts(scenario) + graph_violations + net_violations,
            net_limitations + graph_limitations,
        )
    if mode in {"baseline", "both"}:
        reports["baseline"] = _pack(_rules(scenario), [])
    return {"scenario": scenario.name, "mode": mode, "reports": reports}


def _pack(found: list[Violation], limitations: list[str]) -> dict:
    unique = {(item.class_id, item.locus, item.reason, item.layer): item for item in found}
    ordered = sorted(unique.values(), key=lambda item: (item.class_id, item.locus, item.reason, item.layer))
    return {
        "violations": [item.as_dict() for item in ordered],
        "limitations": list(dict.fromkeys(limitations)),
    }


def _graph_of(scenario: Scenario) -> nx.DiGraph:
    graph = nx.DiGraph()
    graph.add_nodes_from(scenario.operations)
    for before, after in scenario.dependencies:
        graph.add_edge(before, after)
    for branch in scenario.branches:
        for option in branch.options:
            graph.add_edge(branch.after, option)
    return graph


def _collect_cycles(graph: nx.DiGraph, cap: int = 100) -> tuple[list[list[str]], bool]:
    found: list[list[str]] = []
    for node in graph.nodes:
        if graph.has_edge(node, node):
            found.append([node])
    truncated = False
    for cycle in nx.simple_cycles(graph):
        if len(cycle) == 1:
            continue
        found.append(list(cycle))
        if len(found) >= cap:
            truncated = True
            break
    return found, truncated


def _graph(scenario: Scenario) -> tuple[list[Violation], list[str]]:
    graph = _graph_of(scenario)
    found: list[Violation] = []
    limitations: list[str] = []
    cycles, truncated = _collect_cycles(graph)
    if truncated:
        limitations.append("перебор циклов ограничен")
    for cycle in cycles:
        if any(not scenario.iteration_is_closed(node) for node in cycle):
            locus = "cycle:" + "->".join(cycle)
            found.append(violation(3, locus, "цикл без объявленной итерации с условием выхода", "graph"))

    for operation in scenario.operations.values():
        for required in operation.requires_before:
            if required == operation.id or not nx.has_path(graph, required, operation.id):
                found.append(
                    violation(
                        3,
                        f"operation:{operation.id}",
                        f"нет пути от требуемого предшественника «{required}»",
                        "graph",
                    )
                )

    if graph.number_of_nodes() > 1 and nx.number_weakly_connected_components(graph) > 1:
        found.append(violation(5, "scenario", "сценарий распадается на несвязанные части", "graph"))

    sources = [node for node in graph if graph.in_degree(node) == 0]
    sinks = [node for node in graph if graph.out_degree(node) == 0]
    if sources and sinks:
        for node in graph:
            if not any(node == source or nx.has_path(graph, source, node) for source in sources):
                found.append(violation(5, f"operation:{node}", "операция недостижима от начала", "graph"))
            if not any(node == sink or nx.has_path(graph, node, sink) for sink in sinks):
                found.append(violation(5, f"operation:{node}", "из операции недостижим конец", "graph"))
    return found, limitations


def _contracts(scenario: Scenario) -> list[Violation]:
    found: list[Violation] = []
    for domain in scenario.param_domains:
        if domain.minimum > domain.maximum:
            found.append(violation(2, f"operation:{domain.operation}", f"домен «{domain.param}» пуст", "contract"))
            continue
        value = scenario.operations[domain.operation].params.get(domain.param)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            found.append(
                violation(2, f"operation:{domain.operation}", f"параметр «{domain.param}» не попадает в числовой домен", "contract")
            )
            continue
        if value < domain.minimum or value > domain.maximum:
            found.append(
                violation(
                    2,
                    f"operation:{domain.operation}",
                    f"параметр «{domain.param}» вне домена [{domain.minimum:g}, {domain.maximum:g}]",
                    "contract",
                )
            )

    for flow in scenario.flows:
        port = scenario.ports[flow.port]
        writer = scenario.operations[flow.writer]
        reader = scenario.operations[flow.reader]
        if flow.dtype and port.dtype != flow.dtype:
            found.append(violation(2, f"port:{port.id}", "тип порта не совпадает с контрактом потока", "contract"))
        if port.version not in flow.accepted_versions:
            found.append(
                violation(2, f"port:{port.id}", f"версия «{port.version}» не входит в допустимые для читателя", "contract")
            )
        if flow.port not in writer.writes or flow.port not in reader.reads:
            found.append(
                violation(6, f"port:{port.id}", "поток указывает запись и чтение, которых нет у операций", "contract")
            )

    found += _forbidden(scenario, "contract")
    found += _roles(scenario)
    found += _expectations(scenario)
    return found


def _roles(scenario: Scenario) -> list[Violation]:
    found: list[Violation] = []
    for operation in scenario.operations.values():
        role = scenario.roles[operation.role]
        if operation.id not in role.operations:
            found.append(violation(4, f"operation:{operation.id}", f"роли «{role.id}» не разрешена эта операция", "contract"))
        for port_id in operation.reads + operation.writes:
            if port_id not in role.ports:
                found.append(
                    violation(4, f"operation:{operation.id}", f"роли «{role.id}» не разрешён порт «{port_id}»", "contract")
                )
    return found


def _expectations(scenario: Scenario) -> list[Violation]:
    graph = _graph_of(scenario)
    sinks = {node for node in graph if graph.out_degree(node) == 0}
    found: list[Violation] = []
    covered = {(item.operation, item.port) for item in scenario.expected}
    for item in scenario.expected:
        if item.operation not in sinks:
            found.append(
                violation(6, f"operation:{item.operation}", "ожидаемый результат задан не у завершающей операции", "contract")
            )
            continue
        if item.port not in scenario.operations[item.operation].writes:
            found.append(
                violation(6, f"operation:{item.operation}", f"завершающая операция не записывает порт «{item.port}»", "contract")
            )
    for sink in sorted(sinks):
        for port_id in scenario.operations[sink].writes:
            if (sink, port_id) not in covered:
                found.append(
                    violation(
                        6,
                        f"operation:{sink}",
                        f"для записи порта «{port_id}» нет ожидаемого результата",
                        "contract",
                    )
                )

    writers: dict[str, list[str]] = defaultdict(list)
    for operation in scenario.operations.values():
        for port_id in operation.writes:
            writers[port_id].append(operation.id)
    for operation in scenario.operations.values():
        for port_id in operation.reads:
            produced_by = writers.get(port_id, [])
            if not produced_by or not any(
                writer != operation.id and nx.has_path(graph, writer, operation.id) for writer in produced_by
            ):
                found.append(
                    violation(
                        6,
                        f"operation:{operation.id}",
                        f"чтение порта «{port_id}» не обеспечено предшествующей записью",
                        "contract",
                    )
                )
    return found


def _forbidden(scenario: Scenario, layer: str) -> list[Violation]:
    found: list[Violation] = []
    for pair in scenario.forbidden_pairs:
        operation = scenario.operations[pair.operation]
        used = operation.reads + operation.writes
        if any(scenario.ports[port_id].dtype == pair.dtype for port_id in used):
            found.append(
                violation(
                    2,
                    f"operation:{pair.operation}",
                    f"запрещённая пара операции и типа порта «{pair.dtype}»",
                    layer,
                )
            )
    return found


def _rules(scenario: Scenario) -> list[Violation]:
    found: list[Violation] = []
    for before, after in scenario.dependencies:
        if before == after:
            found.append(violation(3, f"operation:{before}", "петля зависимости", "rules"))
    found += _forbidden(scenario, "rules")
    return found
