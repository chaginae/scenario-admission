"""Проверка workflow-сети: тупик, мёртвый переход, недостижимость выхода.

Ресурс — место с числом фишек, равным ёмкости. Операция забирает фишки
в порядке списка resources и возвращает их в конце, если ресурс не расходный.
Две параллельные операции, которые берут одни и те же ресурсы в разном порядке,
дают тупик. Одинаковый порядок только выстраивает их в очередь, это не тупик.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import networkx as nx

from scenario_admission.model import Scenario, Violation, violation


@dataclass(frozen=True)
class Transition:
    name: str
    consume: tuple[tuple[str, int], ...]
    produce: tuple[tuple[str, int], ...]


def _bag(pairs: list[tuple[str, int]]) -> tuple[tuple[str, int], ...]:
    totals: dict[str, int] = {}
    for place, weight in pairs:
        totals[place] = totals.get(place, 0) + weight
    return tuple(sorted(totals.items()))


def _digraph(scenario: Scenario) -> nx.DiGraph:
    graph = nx.DiGraph()
    graph.add_nodes_from(scenario.operations)
    for before, after in scenario.dependencies:
        graph.add_edge(before, after)
    for branch in scenario.branches:
        for option in branch.options:
            graph.add_edge(branch.after, option)
    return graph


def _cycles(graph: nx.DiGraph, cap: int = 100) -> tuple[list[list[str]], bool]:
    found: list[list[str]] = []
    truncated = False
    for node in graph.nodes:
        if graph.has_edge(node, node):
            found.append([node])
    try:
        iterator = nx.simple_cycles(graph)
    except nx.NetworkXError:
        return found, False
    for cycle in iterator:
        if len(cycle) == 1:
            continue
        found.append(list(cycle))
        if len(found) >= cap:
            truncated = True
            break
    return found, truncated


def _enabled(marking: dict[str, int], transition: Transition) -> bool:
    return all(marking.get(place, 0) >= weight for place, weight in transition.consume)


def _fire(marking: dict[str, int], transition: Transition) -> dict[str, int]:
    nxt = dict(marking)
    for place, weight in transition.consume:
        nxt[place] -= weight
    for place, weight in transition.produce:
        nxt[place] = nxt.get(place, 0) + weight
    return nxt


def _key(marking: dict[str, int], places: list[str]) -> tuple[int, ...]:
    return tuple(marking.get(place, 0) for place in places)


def check_workflow(scenario: Scenario, marking_limit: int) -> tuple[list[Violation], list[str]]:
    graph = _digraph(scenario)
    cycles, truncated = _cycles(graph)
    limitations: list[str] = []
    violations: list[Violation] = []

    if truncated:
        limitations.append("перебор циклов ограничен, сеть не строилась")
        return violations, limitations

    illegal = [
        cycle
        for cycle in cycles
        if any(not scenario.iteration_is_closed(node) for node in cycle)
    ]
    if illegal:
        limitations.append("сеть не строилась: цикл без условия выхода")
        return violations, limitations

    stripped = set(scenario.dependencies)
    if cycles:
        limitations.append("объявленная итерация в проверку сети не переносилась")
        cyclic: set[tuple[str, str]] = set()
        for cycle in cycles:
            ring = cycle + [cycle[0]]
            cyclic.update(zip(ring, ring[1:]))
        stripped = {edge for edge in stripped if edge not in cyclic}

    net = _build_net(scenario, stripped)
    if net is None:
        limitations.append("у сети нет начальной операции")
        return violations, limitations
    transitions, initial, resource_targets = net
    found, search_limitations = _search(transitions, initial, resource_targets, marking_limit)
    limitations.extend(search_limitations)
    violations.extend(found)
    return violations, limitations


def _build_net(
    scenario: Scenario,
    dependencies: set[tuple[str, str]],
) -> tuple[list[Transition], dict[str, int], dict[str, int]] | None:
    ops = list(scenario.operations)
    succ: dict[str, set[str]] = {op: set() for op in ops}
    preds: dict[str, set[str]] = {op: set() for op in ops}
    for before, after in dependencies:
        succ[before].add(after)
        preds[after].add(before)

    xor_after: dict[str, tuple[str, ...]] = {}
    for branch in scenario.branches:
        xor_after[branch.after] = branch.options
        for option in branch.options:
            succ[branch.after].discard(option)
            preds[option].discard(branch.after)

    xor_options = {option for options in xor_after.values() for option in options}
    join_producers: dict[str, str] = {}
    join_targets: set[str] = set()
    for options in xor_after.values():
        nexts: list[str] = []
        shared = True
        for option in options:
            if len(succ[option]) != 1:
                shared = False
                break
            nexts.append(next(iter(succ[option])))
        if shared and nexts and len(set(nexts)) == 1:
            target = nexts[0]
            join_targets.add(target)
            for option in options:
                succ[option].discard(target)
                preds[target].discard(option)
                join_producers[option] = f"join:{target}"

    sources = [
        op
        for op in ops
        if not preds[op] and op not in xor_options and op not in join_targets
    ]
    if not sources:
        return None

    def entry_places(op: str) -> list[str]:
        places: list[str] = []
        if op in sources and len(sources) == 1:
            places.append("p_in")
        elif op in sources:
            places.append(f"pre:{op}")
        if op in xor_options:
            places.append(f"choice-out:{op}")
        for pred in sorted(preds[op]):
            places.append(f"arc:{pred}:{op}")
        if op in join_targets:
            places.append(f"join:{op}")
        return places

    productions: dict[str, list[str]] = {}
    terminals: list[str] = []
    for op in ops:
        places: list[str] = []
        if op in xor_after:
            places.append(f"choice:{op}")
        for nxt in sorted(succ[op]):
            places.append(f"arc:{op}:{nxt}")
        if op in join_producers:
            places.append(join_producers[op])
        if places:
            productions[op] = places
        else:
            terminals.append(op)

    terminal_set = set(terminals)
    exclusive = any(terminal_set and terminal_set <= set(options) for options in xor_after.values())
    if exclusive or len(terminals) == 1:
        for op in terminals:
            productions[op] = ["p_out"]
        finish: list[str] | None = None
    else:
        for op in terminals:
            productions[op] = [f"exit:{op}"]
        finish = [f"exit:{op}" for op in terminals]

    transitions: list[Transition] = []
    if len(sources) > 1:
        transitions.append(
            Transition(
                "split-start",
                _bag([("p_in", 1)]),
                _bag([(f"pre:{op}", 1) for op in sources]),
            )
        )

    for op_id in ops:
        operation = scenario.operations[op_id]
        inputs = entry_places(op_id)
        if not operation.resources:
            transitions.append(Transition(f"begin:{op_id}", _bag([(p, 1) for p in inputs]), _bag([(f"busy:{op_id}", 1)])))
        else:
            for index, resource_id in enumerate(operation.resources):
                consume_places = inputs if index == 0 else [f"hold:{op_id}:{index}"]
                produce_place = f"busy:{op_id}" if index == len(operation.resources) - 1 else f"hold:{op_id}:{index + 1}"
                transitions.append(
                    Transition(
                        f"acquire:{op_id}:{resource_id}:{index}",
                        _bag([(p, 1) for p in consume_places] + [(f"res:{resource_id}", 1)]),
                        _bag([(produce_place, 1)]),
                    )
                )
        returned: list[tuple[str, int]] = []
        for resource_id in operation.resources:
            resource = scenario.resources[resource_id]
            if not resource.consumable:
                returned.append((f"res:{resource_id}", 1))
        transitions.append(
            Transition(
                f"end:{op_id}",
                _bag([(f"busy:{op_id}", 1)]),
                _bag([(p, 1) for p in productions[op_id]] + returned),
            )
        )

    for after, options in xor_after.items():
        for option in options:
            transitions.append(
                Transition(
                    f"pick:{after}:{option}",
                    _bag([(f"choice:{after}", 1)]),
                    _bag([(f"choice-out:{option}", 1)]),
                )
            )

    if finish:
        transitions.append(Transition("finish", _bag([(p, 1) for p in finish]), _bag([("p_out", 1)])))

    initial: dict[str, int] = {"p_in": 1}
    resource_targets: dict[str, int] = {}
    for resource in scenario.resources.values():
        initial[f"res:{resource.id}"] = resource.capacity
        resource_targets[f"res:{resource.id}"] = resource.capacity
    return transitions, initial, resource_targets


def _search(
    transitions: list[Transition],
    initial: dict[str, int],
    resource_targets: dict[str, int],
    marking_limit: int,
) -> tuple[list[Violation], list[str]]:
    places = sorted({place for transition in transitions for place, _ in transition.consume + transition.produce})
    for place in list(initial):
        if place not in places:
            places.append(place)
    places = sorted(set(places))

    queue: deque[dict[str, int]] = deque([initial])
    visited: set[tuple[int, ...]] = {_key(initial, places)}
    fired: set[str] = set()
    saw_final = False
    saw_deadlock = False
    saw_dirty_final = False
    truncated = False

    while queue:
        if len(visited) > marking_limit:
            truncated = True
            break
        marking = queue.popleft()
        enabled = [transition for transition in transitions if _enabled(marking, transition)]
        final = _is_final(marking, resource_targets)
        if marking.get("p_out", 0) >= 1 and not final:
            saw_dirty_final = True
        if final:
            saw_final = True
        if not enabled and not final:
            saw_deadlock = True
        for transition in enabled:
            fired.add(transition.name)
            nxt = _fire(marking, transition)
            if any(weight > marking_limit for weight in nxt.values()):
                truncated = True
                continue
            key = _key(nxt, places)
            if key in visited:
                continue
            visited.add(key)
            queue.append(nxt)

    violations: list[Violation] = []
    limitations: list[str] = []
    if saw_deadlock:
        violations.append(
            violation(5, "scenario", "достижима тупиковая разметка: выход не отмечен и ни один переход не может сработать", "workflow")
        )
    if saw_dirty_final:
        violations.append(
            violation(5, "scenario", "в разметке выхода остаются фишки кроме выходного места", "workflow")
        )
    if truncated:
        limitations.append("пространство разметок не доведено до конца")
    elif not saw_final:
        violations.append(violation(5, "scenario", "выходное место недостижимо", "workflow"))
    if not truncated:
        for transition in transitions:
            if transition.name not in fired and transition.name != "split-start":
                # split-start fires when there are several sources; a missing fire is still dead.
                pass
            if transition.name not in fired:
                violations.append(
                    violation(5, f"transition:{transition.name}", "переход ни разу не срабатывает", "workflow")
                )
    return violations, limitations


def _is_final(marking: dict[str, int], resource_targets: dict[str, int]) -> bool:
    if marking.get("p_out", 0) != 1:
        return False
    for place, tokens in marking.items():
        if place == "p_out":
            continue
        if place in resource_targets:
            if tokens != resource_targets[place]:
                return False
            continue
        if tokens != 0:
            return False
    for place, expected in resource_targets.items():
        if marking.get(place, 0) != expected:
            return False
    return True
