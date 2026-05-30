#!/usr/bin/env python3
"""
Deployment CLI - Thin wrapper calling db_iac functions directly.

Configuration is read from .databricks/bundle/{target}/variable-overrides.json
All config (profile, cluster_id, paths) comes from overrides - no CLI args needed.

Usage:
    python scripts/deploy.py deploy-app [--target dev] [--bump patch]
    python scripts/deploy.py deploy-job [--target dev] [--bump patch] [--run]
    python scripts/deploy.py deploy-agent [--target dev] [--bump patch]
    python scripts/deploy.py deploy-all [--target dev] [--bump patch]
    python scripts/deploy.py clean
"""

import argparse
import shutil
from typing import Literal

from db_iac.command.deployment_db_command import (
    load_app_deployment_config,
    compile_app_build_info,
    build_app_project,
    update_app_artifacts,
    deploy_app_and_cleanup,
    load_job_deployment_config,
    compile_job_build_info,
    build_job_project,
    update_job_artifacts,
    deploy_job as db_deploy_job,
    run_job,
    load_model_deployment_config,
    compile_model_build_info,
    build_model_project,
    update_model_artifacts,
    deploy_model_and_cleanup,
)
from db_iac.command.secret_db_command import setup_secrets
from db_iac.utility.path_file import find_project_root


def deploy_app(target: str = "dev", bump: Literal["patch", "minor", "major"] = "patch"):
    """Deploy app - just calls db_iac functions in sequence."""
    config = load_app_deployment_config({"target": target})
    compile_app_build_info(config, bump_type=bump)
    build_app_project(config)
    update_app_artifacts(config)
    deploy_app_and_cleanup(config)


def deploy_job(
    target: str = "dev",
    bump: Literal["patch", "minor", "major"] = "patch",
    run: bool = False,
):
    """Deploy job - just calls db_iac functions in sequence."""
    config = load_job_deployment_config({"target": target})
    compile_job_build_info(config, bump_type=bump)
    build_job_project(config)
    update_job_artifacts(config)
    db_deploy_job(config)
    if run:
        run_job(config)


def deploy_agent(
    target: str = "dev", bump: Literal["patch", "minor", "major"] = "patch"
):
    """Deploy agent - just calls db_iac functions in sequence."""
    config = load_model_deployment_config({"target": target})
    setup_secrets(scope_name="cloud-databrick-secrets", profile=config.profile)
    compile_model_build_info(config, bump_type=bump)
    build_model_project(config)
    update_model_artifacts(config)
    deploy_model_and_cleanup(config)


def deploy_all(target: str = "dev", bump: Literal["patch", "minor", "major"] = "patch"):
    """Deploy all resources."""
    deploy_app(target, bump)
    deploy_job(target, bump)
    deploy_agent(target, bump)


def clean():
    """Clean build artifacts."""
    root = find_project_root()
    for d in ["dist", "requirements"]:
        p = root / d
        if p.exists():
            shutil.rmtree(p)
    app_path = root / "src" / "cloud_databrick" / "app"
    if app_path.exists():
        for f in app_path.glob("*.whl"):
            f.unlink()


def main():
    parser = argparse.ArgumentParser(description="Deployment CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # App
    p_app = sub.add_parser("deploy-app", help="Deploy Streamlit app")
    p_app.add_argument("--target", default="dev", help="Bundle target (default: dev)")
    p_app.add_argument(
        "--bump",
        default="patch",
        choices=["patch", "minor", "major"],
        help="Version bump type (default: patch)",
    )

    # Job
    p_job = sub.add_parser("deploy-job", help="Deploy batch job")
    p_job.add_argument("--target", default="dev", help="Bundle target (default: dev)")
    p_job.add_argument(
        "--bump",
        default="patch",
        choices=["patch", "minor", "major"],
        help="Version bump type (default: patch)",
    )
    p_job.add_argument("--run", action="store_true", help="Run job after deployment")

    # Agent
    p_agent = sub.add_parser("deploy-agent", help="Deploy AI agent")
    p_agent.add_argument("--target", default="dev", help="Bundle target (default: dev)")
    p_agent.add_argument(
        "--bump",
        default="patch",
        choices=["patch", "minor", "major"],
        help="Version bump type (default: patch)",
    )

    # All
    p_all = sub.add_parser("deploy-all", help="Deploy all resources")
    p_all.add_argument("--target", default="dev", help="Bundle target (default: dev)")
    p_all.add_argument(
        "--bump",
        default="patch",
        choices=["patch", "minor", "major"],
        help="Version bump type (default: patch)",
    )

    # Clean
    sub.add_parser("clean", help="Clean build artifacts")

    args = parser.parse_args()

    bump = args.bump if hasattr(args, "bump") else "patch"

    if args.cmd == "deploy-app":
        deploy_app(args.target, bump)
    elif args.cmd == "deploy-job":
        deploy_job(args.target, bump, args.run)
    elif args.cmd == "deploy-agent":
        deploy_agent(args.target, bump)
    elif args.cmd == "deploy-all":
        deploy_all(args.target, bump)
    elif args.cmd == "clean":
        clean()


if __name__ == "__main__":
    main()
