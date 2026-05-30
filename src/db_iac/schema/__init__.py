"""Deployment configuration schemas.

This module exports all deployment configuration schemas for backwards compatibility.
For new code, import directly from the specific modules:
- from db_iac.schema.model_deploy_schema import ModelDeployConfig
- from db_iac.schema.app_deploy_schema import AppDeployConfig
- from db_iac.schema.job_deploy_schema import JobDeployConfig
"""

from db_iac.schema.model_deploy_schema import ModelDeployConfig
from db_iac.schema.app_deploy_schema import AppDeployConfig
from db_iac.schema.job_deploy_schema import JobDeployConfig

__all__ = ["ModelDeployConfig", "AppDeployConfig", "JobDeployConfig"]
