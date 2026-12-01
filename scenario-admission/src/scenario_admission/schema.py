SCENARIO_SCHEMA: dict = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["name", "operations", "ports", "roles", "resources", "dependencies"],
    "properties": {
        "name": {"type": "string", "minLength": 1},
        "operations": {
            "type": "array",
            "minItems": 1,
            "items": {"$ref": "#/$defs/operation"},
        },
        "ports": {"type": "array", "items": {"$ref": "#/$defs/port"}},
        "roles": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/role"}},
        "resources": {"type": "array", "items": {"$ref": "#/$defs/resource"}},
        "dependencies": {"type": "array", "items": {"$ref": "#/$defs/dependency"}},
        "branches": {"type": "array", "items": {"$ref": "#/$defs/branch"}},
        "param_domains": {"type": "array", "items": {"$ref": "#/$defs/param_domain"}},
        "flows": {"type": "array", "items": {"$ref": "#/$defs/flow"}},
        "expected": {"type": "array", "items": {"$ref": "#/$defs/expected"}},
        "forbidden_pairs": {"type": "array", "items": {"$ref": "#/$defs/forbidden_pair"}},
    },
    "$defs": {
        "operation": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "role"],
            "properties": {
                "id": {"type": "string", "minLength": 1},
                "role": {"type": "string", "minLength": 1},
                "resources": {"type": "array", "items": {"type": "string", "minLength": 1}},
                "reads": {"type": "array", "items": {"type": "string", "minLength": 1}},
                "writes": {"type": "array", "items": {"type": "string", "minLength": 1}},
                "params": {"type": "object"},
                "iteration": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["declared"],
                    "properties": {
                        "declared": {"type": "boolean"},
                        "exit_condition": {"type": ["string", "null"]},
                    },
                },
                "requires_before": {"type": "array", "items": {"type": "string", "minLength": 1}},
            },
        },
        "port": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "version", "dtype"],
            "properties": {
                "id": {"type": "string", "minLength": 1},
                "version": {"type": "string", "minLength": 1},
                "dtype": {"type": "string", "minLength": 1},
            },
        },
        "role": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "operations", "ports"],
            "properties": {
                "id": {"type": "string", "minLength": 1},
                "operations": {"type": "array", "items": {"type": "string", "minLength": 1}},
                "ports": {"type": "array", "items": {"type": "string", "minLength": 1}},
            },
        },
        "resource": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "capacity"],
            "properties": {
                "id": {"type": "string", "minLength": 1},
                "capacity": {"type": "integer", "minimum": 1},
                "consumable": {"type": "boolean"},
            },
        },
        "dependency": {
            "type": "object",
            "additionalProperties": False,
            "required": ["before", "after"],
            "properties": {
                "before": {"type": "string", "minLength": 1},
                "after": {"type": "string", "minLength": 1},
            },
        },
        "branch": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "kind", "after", "options"],
            "properties": {
                "id": {"type": "string", "minLength": 1},
                "kind": {"enum": ["xor"]},
                "after": {"type": "string", "minLength": 1},
                "options": {
                    "type": "array",
                    "minItems": 2,
                    "items": {"type": "string", "minLength": 1},
                },
            },
        },
        "param_domain": {
            "type": "object",
            "additionalProperties": False,
            "required": ["operation", "param", "minimum", "maximum"],
            "properties": {
                "operation": {"type": "string", "minLength": 1},
                "param": {"type": "string", "minLength": 1},
                "minimum": {"type": "number"},
                "maximum": {"type": "number"},
            },
        },
        "flow": {
            "type": "object",
            "additionalProperties": False,
            "required": ["port", "writer", "reader", "accepted_versions"],
            "properties": {
                "port": {"type": "string", "minLength": 1},
                "writer": {"type": "string", "minLength": 1},
                "reader": {"type": "string", "minLength": 1},
                "accepted_versions": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "string", "minLength": 1},
                },
                "dtype": {"type": "string", "minLength": 1},
            },
        },
        "expected": {
            "type": "object",
            "additionalProperties": False,
            "required": ["operation", "port", "constraint"],
            "properties": {
                "operation": {"type": "string", "minLength": 1},
                "port": {"type": "string", "minLength": 1},
                "constraint": {"type": "string", "minLength": 1},
            },
        },
        "forbidden_pair": {
            "type": "object",
            "additionalProperties": False,
            "required": ["operation", "dtype"],
            "properties": {
                "operation": {"type": "string", "minLength": 1},
                "dtype": {"type": "string", "minLength": 1},
            },
        },
    },
}
