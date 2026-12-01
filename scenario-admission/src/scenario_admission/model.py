from __future__ import annotations

from dataclasses import dataclass, field

from jsonschema import Draft202012Validator

from scenario_admission.schema import SCENARIO_SCHEMA

CLASS_NAMES = {
    1: "структура и ссылки",
    2: "данные и версии",
    3: "порядок и зависимости",
    4: "роли",
    5: "блокировка и достижимость",
    6: "пред-, постусловия и ожидаемый результат",
}


@dataclass(frozen=True)
class Violation:
    class_id: int
    locus: str
    reason: str
    layer: str

    def as_dict(self) -> dict:
        return {
            "class_id": self.class_id,
            "class_name": CLASS_NAMES[self.class_id],
            "locus": self.locus,
            "reason": self.reason,
            "layer": self.layer,
        }


def violation(class_id: int, locus: str, reason: str, layer: str) -> Violation:
    return Violation(class_id, locus, reason, layer)


@dataclass(frozen=True)
class Operation:
    id: str
    role: str
    resources: tuple[str, ...]
    reads: tuple[str, ...]
    writes: tuple[str, ...]
    params: dict
    iteration_declared: bool
    exit_condition: str | None
    requires_before: tuple[str, ...]


@dataclass(frozen=True)
class Port:
    id: str
    version: str
    dtype: str


@dataclass(frozen=True)
class Role:
    id: str
    operations: frozenset[str]
    ports: frozenset[str]


@dataclass(frozen=True)
class Resource:
    id: str
    capacity: int
    consumable: bool


@dataclass(frozen=True)
class Branch:
    id: str
    after: str
    options: tuple[str, ...]


@dataclass(frozen=True)
class Domain:
    operation: str
    param: str
    minimum: float
    maximum: float


@dataclass(frozen=True)
class Flow:
    port: str
    writer: str
    reader: str
    accepted_versions: frozenset[str]
    dtype: str | None


@dataclass(frozen=True)
class Expected:
    operation: str
    port: str
    constraint: str


@dataclass(frozen=True)
class ForbiddenPair:
    operation: str
    dtype: str


@dataclass
class Scenario:
    name: str
    operations: dict[str, Operation]
    ports: dict[str, Port]
    roles: dict[str, Role]
    resources: dict[str, Resource]
    dependencies: list[tuple[str, str]]
    branches: list[Branch] = field(default_factory=list)
    param_domains: list[Domain] = field(default_factory=list)
    flows: list[Flow] = field(default_factory=list)
    expected: list[Expected] = field(default_factory=list)
    forbidden_pairs: list[ForbiddenPair] = field(default_factory=list)

    def iteration_is_closed(self, operation_id: str) -> bool:
        operation = self.operations[operation_id]
        return operation.iteration_declared and bool(operation.exit_condition)


def _unique(items: list[dict], kind: str) -> list[Violation]:
    seen: set[str] = set()
    found: list[Violation] = []
    for item in items:
        identifier = item["id"]
        if identifier in seen:
            found.append(
                violation(1, f"{kind}:{identifier}", "повторяющийся идентификатор", "structure")
            )
        seen.add(identifier)
    return found


def _schema_violations(document: object) -> list[Violation]:
    validator = Draft202012Validator(SCENARIO_SCHEMA)
    found: list[Violation] = []
    for error in validator.iter_errors(document):
        path = ".".join(str(part) for part in error.absolute_path)
        locus = f"document:{path}" if path else "document"
        found.append(violation(1, locus, f"документ не соответствует схеме: {error.message}", "schema"))
        if len(found) >= 30:
            break
    return found


def parse_scenario(document: object) -> tuple[Scenario | None, list[Violation]]:
    schema_errors = _schema_violations(document)
    if schema_errors:
        return None, schema_errors
    assert isinstance(document, dict)

    uniqueness = []
    uniqueness += _unique(document["operations"], "operation")
    uniqueness += _unique(document["ports"], "port")
    uniqueness += _unique(document["roles"], "role")
    uniqueness += _unique(document["resources"], "resource")
    if uniqueness:
        return None, uniqueness

    operations: dict[str, Operation] = {}
    for raw in document["operations"]:
        iteration = raw.get("iteration") or {}
        exit_condition = iteration.get("exit_condition")
        operations[raw["id"]] = Operation(
            id=raw["id"],
            role=raw["role"],
            resources=tuple(raw.get("resources") or []),
            reads=tuple(raw.get("reads") or []),
            writes=tuple(raw.get("writes") or []),
            params=dict(raw.get("params") or {}),
            iteration_declared=bool(iteration.get("declared", False)),
            exit_condition=exit_condition if isinstance(exit_condition, str) and exit_condition else None,
            requires_before=tuple(raw.get("requires_before") or []),
        )
    ports = {
        raw["id"]: Port(raw["id"], raw["version"], raw["dtype"]) for raw in document["ports"]
    }
    roles = {
        raw["id"]: Role(raw["id"], frozenset(raw["operations"]), frozenset(raw["ports"]))
        for raw in document["roles"]
    }
    resources = {
        raw["id"]: Resource(raw["id"], int(raw["capacity"]), bool(raw.get("consumable", False)))
        for raw in document["resources"]
    }

    refs: list[Violation] = []

    def missing(kind: str, identifier: str, locus: str) -> None:
        refs.append(violation(1, locus, f"ссылка на {kind} «{identifier}» не разрешается", "structure"))

    for operation in operations.values():
        if operation.role not in roles:
            missing("роль", operation.role, f"operation:{operation.id}")
        for resource_id in operation.resources:
            if resource_id not in resources:
                missing("ресурс", resource_id, f"operation:{operation.id}")
        for port_id in operation.reads + operation.writes:
            if port_id not in ports:
                missing("порт", port_id, f"operation:{operation.id}")
        for required in operation.requires_before:
            if required not in operations:
                missing("операцию", required, f"operation:{operation.id}")

    dependencies: list[tuple[str, str]] = []
    seen_edges: set[tuple[str, str]] = set()
    for raw in document["dependencies"]:
        before, after = raw["before"], raw["after"]
        if before not in operations:
            missing("операцию", before, "dependency")
        if after not in operations:
            missing("операцию", after, "dependency")
        edge = (before, after)
        if edge in seen_edges:
            refs.append(violation(1, f"dependency:{before}->{after}", "повтор зависимости", "structure"))
        seen_edges.add(edge)
        dependencies.append(edge)

    branches: list[Branch] = []
    for raw in document.get("branches") or []:
        if raw["after"] not in operations:
            missing("операцию", raw["after"], f"branch:{raw['id']}")
        for option in raw["options"]:
            if option not in operations:
                missing("операцию", option, f"branch:{raw['id']}")
        branches.append(Branch(raw["id"], raw["after"], tuple(raw["options"])))

    domains: list[Domain] = []
    for raw in document.get("param_domains") or []:
        if raw["operation"] not in operations:
            missing("операцию", raw["operation"], f"param:{raw['param']}")
        domains.append(
            Domain(raw["operation"], raw["param"], float(raw["minimum"]), float(raw["maximum"]))
        )

    flows: list[Flow] = []
    for raw in document.get("flows") or []:
        if raw["port"] not in ports:
            missing("порт", raw["port"], "flow")
        if raw["writer"] not in operations:
            missing("операцию", raw["writer"], "flow")
        if raw["reader"] not in operations:
            missing("операцию", raw["reader"], "flow")
        flows.append(
            Flow(
                raw["port"],
                raw["writer"],
                raw["reader"],
                frozenset(raw["accepted_versions"]),
                raw.get("dtype"),
            )
        )

    expected: list[Expected] = []
    for raw in document.get("expected") or []:
        if raw["operation"] not in operations:
            missing("операцию", raw["operation"], "expected")
        if raw["port"] not in ports:
            missing("порт", raw["port"], "expected")
        expected.append(Expected(raw["operation"], raw["port"], raw["constraint"]))

    forbidden: list[ForbiddenPair] = []
    for raw in document.get("forbidden_pairs") or []:
        if raw["operation"] not in operations:
            missing("операцию", raw["operation"], "forbidden_pair")
        forbidden.append(ForbiddenPair(raw["operation"], raw["dtype"]))

    for role in roles.values():
        for operation_id in role.operations:
            if operation_id not in operations:
                missing("операцию", operation_id, f"role:{role.id}")
        for port_id in role.ports:
            if port_id not in ports:
                missing("порт", port_id, f"role:{role.id}")

    if refs:
        return None, refs

    return (
        Scenario(
            name=document["name"],
            operations=operations,
            ports=ports,
            roles=roles,
            resources=resources,
            dependencies=dependencies,
            branches=branches,
            param_domains=domains,
            flows=flows,
            expected=expected,
            forbidden_pairs=forbidden,
        ),
        [],
    )
