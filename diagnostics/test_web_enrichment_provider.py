from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from finance_mvp.categorization.web_enrichment import SafeDuckDuckGoMerchantLookupProvider, build_default_lookup_client


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a small connectivity diagnostic for the configured web enrichment provider.")
    parser.add_argument(
        "--query",
        default="PAUL SAINT LOUIS;68300 ST LOUIS | Debit card payment",
        help="Raw merchant description sample used to build the provider lookup query.",
    )
    parser.add_argument(
        "--output",
        default="diagnostics/provider_connectivity_report.md",
        help="Markdown report path to write.",
    )
    return parser


def _render_markdown(report: dict[str, object]) -> str:
    provider = report["provider_configuration"]
    probe = report["probe"]
    normalization = probe["normalization"]
    return "\n".join(
        [
            "# Provider Connectivity Report",
            "",
            "## Provider Configuration",
            f"- Provider: {provider.get('provider_name', 'N/A')}",
            f"- API URL: {provider.get('api_url', 'N/A')}",
            f"- Endpoint kind: {provider.get('endpoint_kind', 'N/A')}",
            f"- Host: {provider.get('host', 'N/A')}",
            f"- Port: {provider.get('port', 'N/A')}",
            f"- Depends on local helper service: {provider.get('depends_on_local_helper_service', False)}",
            f"- Proxy mode: {provider.get('proxy_mode', 'N/A')}",
            f"- Loopback proxy detected: {provider.get('loopback_proxy_detected', False)}",
            f"- Environment proxy detected: {provider.get('environment_proxy_detected', False)}",
            "",
            "## Probe",
            f"- Raw description: {probe.get('raw_description', '')}",
            f"- Legacy query: {normalization.get('legacy_query', 'N/A')}",
            f"- New query: {probe.get('query', 'N/A')}",
            f"- Network attempted: {probe.get('network_attempted', False)}",
            f"- Response status: {probe.get('response_status', 'N/A') or 'N/A'}",
            f"- Exception type: {probe.get('exception_type', 'N/A') or 'N/A'}",
            f"- Exception message: {probe.get('exception_message', 'N/A') or 'N/A'}",
            f"- Failure category: {probe.get('failure_category', 'N/A') or 'N/A'}",
            f"- Provider reason: {probe.get('provider_reason', 'N/A') or 'N/A'}",
            "",
            "## Proxy Targets",
            f"```json\n{json.dumps(provider.get('environment_proxy_targets', []), indent=2, sort_keys=True)}\n```",
        ]
    )


def main() -> None:
    args = build_parser().parse_args()
    client = build_default_lookup_client()
    if not isinstance(client, SafeDuckDuckGoMerchantLookupProvider):
        report = {
            "provider_configuration": {
                "provider_name": "" if client is None else client.__class__.__name__,
            },
            "probe": {
                "raw_description": args.query,
                "query": "",
                "network_attempted": False,
                "provider_reason": "Default provider is not configured as SafeDuckDuckGoMerchantLookupProvider.",
                "normalization": {},
            },
        }
    else:
        trace = client.debug_lookup("diagnostic", args.query)
        report = {
            "provider_configuration": client.describe_configuration(),
            "probe": {
                "raw_description": args.query,
                "query": trace.get("query", ""),
                "network_attempted": trace.get("network_attempted", False),
                "response_status": trace.get("response_status", ""),
                "exception_type": trace.get("exception_type", ""),
                "exception_message": trace.get("exception_message", ""),
                "failure_category": trace.get("failure_category", ""),
                "provider_reason": trace.get("provider_reason", ""),
                "normalization": trace.get("normalization", {}),
            },
        }
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(_render_markdown(report), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
