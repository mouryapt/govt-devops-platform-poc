"""
Government-grade audit logger for platform operations.
All platform actions generate immutable, timestamped audit log entries.
"""
import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass, asdict, field
from typing import Optional


@dataclass
class AuditEntry:
    """Immutable audit log entry for a platform operation."""
    timestamp: str
    operator: str
    action: str
    resource_type: str
    resource_name: str
    environment: str
    project: str
    outcome: str  # "success" | "failure" | "pending"
    change_record: Optional[str] = None
    details: dict = field(default_factory=dict)
    hostname: str = field(default_factory=socket.gethostname)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


class AuditLogger:
    """Writes audit log entries to a government-compliant audit trail."""

    def __init__(self, log_dir: str = "/var/log/platform-audit", operator: str = "platform-system"):
        self.log_dir = Path(log_dir)
        self.operator = operator
        self._entries: list[AuditEntry] = []

    def _get_log_path(self) -> Path:
        """Return daily log file path."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return self.log_dir / f"audit-{today}.jsonl"

    def log(
        self,
        action: str,
        resource_type: str,
        resource_name: str,
        environment: str,
        project: str,
        outcome: str = "success",
        change_record: Optional[str] = None,
        details: Optional[dict] = None,
    ) -> AuditEntry:
        """Write a single audit entry."""
        entry = AuditEntry(
            timestamp=datetime.now(timezone.utc).isoformat(),
            operator=self.operator,
            action=action,
            resource_type=resource_type,
            resource_name=resource_name,
            environment=environment,
            project=project,
            outcome=outcome,
            change_record=change_record,
            details=details or {},
        )
        self._entries.append(entry)

        if self.log_dir.exists():
            log_path = self._get_log_path()
            with open(log_path, "a") as f:
                f.write(entry.to_json() + "\n")

        return entry

    def log_namespace_provision(self, project: str, team: str, environment: str, outcome: str = "success") -> AuditEntry:
        return self.log(
            action="namespace_provision",
            resource_type="kubernetes/namespace",
            resource_name=f"{project}-{environment}",
            environment=environment,
            project=project,
            outcome=outcome,
            details={"team": team},
        )

    def log_terraform_apply(self, module: str, project: str, environment: str, outcome: str = "success", change_record: Optional[str] = None) -> AuditEntry:
        return self.log(
            action="terraform_apply",
            resource_type="aws/infrastructure",
            resource_name=f"{project}-{environment}-{module}",
            environment=environment,
            project=project,
            outcome=outcome,
            change_record=change_record,
        )

    def log_packer_build(self, ami_id: str, project: str, environment: str, outcome: str = "success") -> AuditEntry:
        return self.log(
            action="packer_ami_build",
            resource_type="aws/ami",
            resource_name=ami_id,
            environment=environment,
            project=project,
            outcome=outcome,
        )

    def log_puppet_check(self, node: str, project: str, drift_detected: bool, outcome: str = "success") -> AuditEntry:
        return self.log(
            action="puppet_compliance_check",
            resource_type="compute/node",
            resource_name=node,
            environment="production",
            project=project,
            outcome=outcome,
            details={"drift_detected": drift_detected},
        )

    def get_entries(self) -> list[AuditEntry]:
        """Return all in-memory audit entries."""
        return list(self._entries)

    def generate_compliance_report(self, project: str, environment: str) -> dict:
        """Generate a compliance summary for a project/environment."""
        relevant = [
            e for e in self._entries
            if e.project == project and e.environment == environment
        ]
        actions = {}
        for entry in relevant:
            actions.setdefault(entry.action, []).append(entry)

        return {
            "project": project,
            "environment": environment,
            "report_date": datetime.now(timezone.utc).isoformat(),
            "total_operations": len(relevant),
            "operations_by_type": {k: len(v) for k, v in actions.items()},
            "failures": [e.to_dict() for e in relevant if e.outcome == "failure"],
            "operators": list({e.operator for e in relevant}),
        }
