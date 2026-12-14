"""Command-line entrypoint for executing gateway traffic-control scenarios."""

import argparse

from traffic_gateway.config.gateway_settings import load_gateway_credentials
from traffic_gateway.suites.resilience_scenarios import GatewayExperimentRunner


def build_argument_parser() -> argparse.ArgumentParser:
    """Create CLI parser exposing scenario selection and listing options."""
    parser = argparse.ArgumentParser(
        prog="traffic-gateway",
        description="Execute modular Portkey AI Gateway traffic-engineering demonstrations.",
    )
    parser.add_argument(
        "--scenario",
        default="basic_route",
        help="Scenario key to execute (or 'all'). Run with --list to view keys.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="Print all registered scenario keys and exit.",
    )
    return parser


def execute_cli(argv: list[str] | None = None) -> int:
    """Parse CLI arguments, load credentials, and run requested scenarios."""
    parser = build_argument_parser()
    args = parser.parse_args(argv)

    credentials = load_gateway_credentials()
    runner = GatewayExperimentRunner(credentials)

    if args.list:
        for item in runner.available_scenarios():
            print(f"{item.key:<16} - {item.title}")
        return 0

    runner.run_selected(args.scenario)
    return 0


if __name__ == "__main__":
    raise SystemExit(execute_cli())
