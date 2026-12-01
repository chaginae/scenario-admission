from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def _request(url: str, payload: dict | None = None, timeout: float = 30) -> dict:
    data = None
    headers = {"Accept": "application/json"}
    method = "GET"
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
        method = "POST"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"сервис ответил {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"нет связи с сервисом: {exc.reason}") from exc


def validate_file(base_url: str, path: Path, mode: str) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    url = f"{base_url.rstrip('/')}/v1/scenarios/validate?mode={mode}"
    return _request(url, document)


def fetch_stats(base_url: str) -> dict:
    return _request(f"{base_url.rstrip('/')}/stats")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scenario-client", description="Клиент сервиса допуска сценария")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="проверить JSON-сценарий")
    validate.add_argument("path", type=Path)
    validate.add_argument("--mode", choices=["method", "baseline", "both"], default="method")

    sub.add_parser("stats", help="сервисная статистика")

    args = parser.parse_args(argv)
    if args.command == "stats":
        report = fetch_stats(args.base_url)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    report = validate_file(args.base_url, args.path, args.mode)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    reports = report.get("reports") or {}
    selected = [reports["method"]] if "method" in reports else list(reports.values())
    if any(item.get("violations") for item in selected):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
