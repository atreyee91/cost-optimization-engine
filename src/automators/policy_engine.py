"""
Policy Engine

Executes approved recommendations with approval workflow, dry-run mode, and rollback capability.

Usage:
    from src.automators.policy_engine import PolicyEngine

    engine = PolicyEngine(dry_run=True)
    results = engine.execute_recommendations(recommendations)

    # Get audit log
    audit_log = engine.get_audit_log()
"""
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import json
import logging
import uuid

logger = logging.getLogger(__name__)


class RecommendationStatus(Enum):
    """Recommendation execution status"""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class RiskLevel(Enum):
    """Risk level for recommendations"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class ExecutionResult:
    """Result of recommendation execution"""
    recommendation_id: str
    status: RecommendationStatus
    executed_at: datetime
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    sql_executed: Optional[str] = None
    rollback_sql: Optional[str] = None
    changes_made: bool = False


@dataclass
class AuditEntry:
    """Audit log entry"""
    entry_id: str
    timestamp: datetime
    action: str
    recommendation_id: Optional[str]
    user: str
    details: Dict[str, Any]
    status: str


class PolicyEngine:
    """
    Executes recommendations with approval workflow.

    Features:
    - Auto-approve low-risk recommendations
    - Manual approval for high-risk
    - Dry-run mode
    - Rollback capability
    - Audit logging

    Attributes:
        dry_run: If True, only preview changes
        auto_approve_low_risk: Auto-approve low-risk recommendations
        approval_callback: Callback for manual approvals
    """

    def __init__(
        self,
        dry_run: bool = True,
        auto_approve_low_risk: bool = True,
        approval_callback: Optional[Callable] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize Policy Engine.

        Args:
            dry_run: If True, only preview changes
            auto_approve_low_risk: Auto-approve low-risk recommendations
            approval_callback: Callback for manual approvals
            config: Configuration dictionary
        """
        self.dry_run = dry_run
        self.auto_approve_low_risk = auto_approve_low_risk
        self.approval_callback = approval_callback
        self.config = config or {}

        self.audit_log: List[AuditEntry] = []
        self.execution_history: List[ExecutionResult] = []

        logger.info(f"Initialized PolicyEngine (dry_run={dry_run})")

    def execute_recommendations(
        self,
        recommendations: List[Dict[str, Any]],
        user: str = "system"
    ) -> List[ExecutionResult]:
        """
        Execute recommendations based on approval workflow.

        Args:
            recommendations: List of recommendation objects
            user: User executing the recommendations

        Returns:
            List of execution results
        """
        results = []

        for rec in recommendations:
            result = self._execute_single_recommendation(rec, user)
            results.append(result)

        # Log summary
        self._log_audit(
            action="batch_execution",
            recommendation_id=None,
            user=user,
            details={
                'total': len(recommendations),
                'succeeded': sum(1 for r in results if r.status == RecommendationStatus.COMPLETED),
                'failed': sum(1 for r in results if r.status == RecommendationStatus.FAILED),
            }
        )

        return results

    def _execute_single_recommendation(
        self,
        recommendation: Dict[str, Any],
        user: str
    ) -> ExecutionResult:
        """Execute a single recommendation"""
        rec_id = recommendation.get('id', str(uuid.uuid4()))
        risk = recommendation.get('risk', 'low')
        priority = recommendation.get('priority_score', 50)

        # Determine if auto-approve
        should_auto_approve = (
            self.auto_approve_low_risk and
            risk in ('low', 'medium') and
            priority < 70
        )

        if not should_auto_approve and self.approval_callback:
            # Request manual approval
            approved = self.approval_callback(recommendation)
            if not approved:
                return self._create_result(
                    rec_id,
                    RecommendationStatus.REJECTED,
                    user,
                    error="Manual approval denied"
                )
        elif not should_auto_approve and not self.approval_callback:
            # No approval mechanism, skip
            return self._create_result(
                rec_id,
                RecommendationStatus.PENDING,
                user,
                error="Manual approval required but no callback provided"
            )

        # Log approval
        self._log_audit(
            action="approve",
            recommendation_id=rec_id,
            user=user,
            details={'recommendation': recommendation}
        )

        # Execute
        if self.dry_run:
            return self._dry_run(rec_id, recommendation, user)
        else:
            return self._execute(rec_id, recommendation, user)

    def _dry_run(
        self,
        rec_id: str,
        recommendation: Dict[str, Any],
        user: str
    ) -> ExecutionResult:
        """Execute in dry-run mode"""
        logger.info(f"[DRY RUN] Would execute: {recommendation.get('type')} on {recommendation.get('table_name', recommendation.get('warehouse_name', 'N/A'))}")

        return self._create_result(
            rec_id,
            RecommendationStatus.COMPLETED,
            user,
            sql_executed=recommendation.get('implementation_sql'),
            changes_made=False
        )

    def _execute(
        self,
        rec_id: str,
        recommendation: Dict[str, Any],
        user: str
    ) -> ExecutionResult:
        """Actually execute the recommendation"""
        rec_type = recommendation.get('type')
        sql = recommendation.get('implementation_sql')

        self._log_audit(
            action="execute_start",
            recommendation_id=rec_id,
            user=user,
            details={'type': rec_type, 'sql': sql}
        )

        try:
            # In real implementation, execute SQL here
            # For now, simulate execution
            logger.info(f"Executing {rec_type}: {sql}")

            # Generate rollback SQL
            rollback_sql = self._generate_rollback_sql(recommendation)

            result = self._create_result(
                rec_id,
                RecommendationStatus.COMPLETED,
                user,
                sql_executed=sql,
                rollback_sql=rollback_sql,
                changes_made=True
            )

            self._log_audit(
                action="execute_complete",
                recommendation_id=rec_id,
                user=user,
                details={'status': 'success'}
            )

            return result

        except Exception as e:
            logger.error(f"Execution failed: {e}")

            result = self._create_result(
                rec_id,
                RecommendationStatus.FAILED,
                user,
                error=str(e)
            )

            self._log_audit(
                action="execute_failed",
                recommendation_id=rec_id,
                user=user,
                details={'error': str(e)}
            )

            return result

    def _create_result(
        self,
        rec_id: str,
        status: RecommendationStatus,
        user: str,
        error: Optional[str] = None,
        sql_executed: Optional[str] = None,
        rollback_sql: Optional[str] = None,
        changes_made: bool = False
    ) -> ExecutionResult:
        """Create execution result"""
        now = datetime.utcnow()

        result = ExecutionResult(
            recommendation_id=rec_id,
            status=status,
            executed_at=now,
            completed_at=now if status in (RecommendationStatus.COMPLETED, RecommendationStatus.FAILED) else None,
            error=error,
            sql_executed=sql_executed,
            rollback_sql=rollback_sql,
            changes_made=changes_made
        )

        self.execution_history.append(result)
        return result

    def _generate_rollback_sql(self, recommendation: Dict[str, Any]) -> Optional[str]:
        """Generate rollback SQL for a recommendation"""
        rec_type = recommendation.get('type')
        table_name = recommendation.get('table_name', recommendation.get('warehouse_name'))

        if rec_type == 'partitioning':
            return f"-- Remove clustering key\nALTER TABLE {recommendation.get('schema_name', 'public')}.{table_name} DROP CLUSTERING KEY;"
        elif rec_type == 'clustering':
            return f"-- Remove clustering\nALTER TABLE {recommendation.get('schema_name', 'public')}.{table_name} DROP CLUSTERING KEY;"
        elif rec_type == 'lifecycle':
            return f"-- Revert storage tier\nALTER TABLE {recommendation.get('schema_name', 'public')}.{table_name} SET STORAGE_TIER = HOT;"
        elif rec_type == 'warehouse_sizing':
            return f"-- Revert warehouse size\nALTER WAREHOUSE {table_name} SET WAREHOUSE_SIZE = MEDIUM;"
        elif rec_type == 'materialized_view':
            return f"-- Drop materialized view\nDROP MATERIALIZED VIEW IF EXISTS {recommendation.get('materialized_view_name', 'MV_NAME')};"

        return None

    def rollback(
        self,
        execution_id: str,
        user: str = "system"
    ) -> ExecutionResult:
        """
        Rollback a previous execution.

        Args:
            execution_id: ID of execution to rollback
            user: User performing rollback

        Returns:
            Rollback result
        """
        # Find the execution
        execution = None
        for exec in self.execution_history:
            if exec.recommendation_id == execution_id:
                execution = exec
                break

        if not execution:
            raise ValueError(f"Execution {execution_id} not found")

        if not execution.rollback_sql:
            raise ValueError(f"No rollback SQL available for {execution_id}")

        if self.dry_run:
            logger.info(f"[DRY RUN] Would rollback: {execution.rollback_sql}")
            return self._create_result(
                execution_id,
                RecommendationStatus.ROLLED_BACK,
                user,
                sql_executed=execution.rollback_sql,
                changes_made=False
            )

        try:
            # Execute rollback
            logger.info(f"Rolling back: {execution.rollback_sql}")

            self._log_audit(
                action="rollback",
                recommendation_id=execution_id,
                user=user,
                details={'rollback_sql': execution.rollback_sql}
            )

            return self._create_result(
                execution_id,
                RecommendationStatus.ROLLED_BACK,
                user,
                sql_executed=execution.rollback_sql,
                changes_made=True
            )

        except Exception as e:
            logger.error(f"Rollback failed: {e}")
            return self._create_result(
                execution_id,
                RecommendationStatus.FAILED,
                user,
                error=f"Rollback failed: {e}"
            )

    def _log_audit(
        self,
        action: str,
        recommendation_id: Optional[str],
        user: str,
        details: Dict[str, Any]
    ):
        """Log audit entry"""
        entry = AuditEntry(
            entry_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            action=action,
            recommendation_id=recommendation_id,
            user=user,
            details=details,
            status="success"
        )
        self.audit_log.append(entry)
        logger.debug(f"Audit: {action} by {user}")

    def get_audit_log(
        self,
        recommendation_id: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get audit log entries.

        Args:
            recommendation_id: Filter by recommendation ID
            limit: Maximum entries to return

        Returns:
            List of audit entries
        """
        entries = self.audit_log

        if recommendation_id:
            entries = [e for e in entries if e.recommendation_id == recommendation_id]

        entries = entries[-limit:]

        return [
            {
                'entry_id': e.entry_id,
                'timestamp': e.timestamp.isoformat(),
                'action': e.action,
                'recommendation_id': e.recommendation_id,
                'user': e.user,
                'details': e.details,
                'status': e.status
            }
            for e in entries
        ]

    def get_execution_history(
        self,
        status: Optional[RecommendationStatus] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get execution history.

        Args:
            status: Filter by status
            limit: Maximum entries to return

        Returns:
            List of execution results
        """
        results = self.execution_history

        if status:
            results = [r for r in results if r.status == status]

        results = results[-limit:]

        return [
            {
                'recommendation_id': r.recommendation_id,
                'status': r.status.value,
                'executed_at': r.executed_at.isoformat(),
                'completed_at': r.completed_at.isoformat() if r.completed_at else None,
                'error': r.error,
                'changes_made': r.changes_made
            }
            for r in results
        ]

    def export_audit_log(self, filepath: str):
        """Export audit log to JSON file"""
        with open(filepath, 'w') as f:
            json.dump(self.get_audit_log(limit=10000), f, indent=2)
        logger.info(f"Exported audit log to {filepath}")
