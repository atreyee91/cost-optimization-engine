"""
Lifecycle Automator

Automatically manages table lifecycle policies including storage tiering and archiving.

Usage:
    from src.automators.lifecycle_automator import LifecycleAutomator

    automator = LifecycleAutomator(dry_run=True)
    results = automator.execute_policies(policies)

    # Get automation history
    history = automator.get_history()
"""
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import json
import logging
import uuid

logger = logging.getLogger(__name__)


class ActionType(Enum):
    """Lifecycle action types"""
    TIER_DOWN = "tier_down"
    ARCHIVE = "archive"
    CLONE_BEFORE_ARCHIVE = "clone_before_archive"
    DROP = "drop"
    RESTORE = "restore"


class ActionStatus(Enum):
    """Action execution status"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class LifecyclePolicy:
    """Lifecycle policy definition"""
    name: str
    table_pattern: str  # e.g., "logs_*", "events_*"
    min_age_days: int
    action: ActionType
    target_tier: str
    clone_before_action: bool = False
    retention_days: Optional[int] = None


@dataclass
class ActionResult:
    """Result of a lifecycle action"""
    action_id: str
    table_name: str
    schema_name: str
    action: ActionType
    status: ActionStatus
    started_at: datetime
    completed_at: Optional[datetime] = None
    sql_executed: Optional[str] = None
    error: Optional[str] = None
    bytes_moved: int = 0


class LifecycleAutomator:
    """
    Automates table lifecycle management.

    Features:
    - Automated storage tiering
    - Clone before archive
    - Retention policies
    - Dry-run mode
    - History tracking
    """

    def __init__(
        self,
        dry_run: bool = True,
        clone_before_archive: bool = True,
        alert_callback: Optional[Callable] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize Lifecycle Automator.

        Args:
            dry_run: If True, only preview changes
            clone_before_archive: Clone tables before archiving
            alert_callback: Callback for alerts
            config: Configuration dictionary
        """
        self.dry_run = dry_run
        self.clone_before_archive = clone_before_archive
        self.alert_callback = alert_callback
        self.config = config or {}

        self.action_history: List[ActionResult] = []
        self.policies: List[LifecyclePolicy] = []

        logger.info(f"Initialized LifecycleAutomator (dry_run={dry_run})")

    def add_policy(self, policy: LifecyclePolicy):
        """Add a lifecycle policy"""
        self.policies.append(policy)
        logger.info(f"Added policy: {policy.name}")

    def get_default_policies(self) -> List[LifecyclePolicy]:
        """Get default lifecycle policies"""
        return [
            # Move old logs to cold storage
            LifecyclePolicy(
                name="archive_old_logs",
                table_pattern="logs_*",
                min_age_days=90,
                action=ActionType.TIER_DOWN,
                target_tier="COLD",
                clone_before_action=True
            ),
            # Archive old events
            LifecyclePolicy(
                name="archive_old_events",
                table_pattern="events_*",
                min_age_days=180,
                action=ActionType.ARCHIVE,
                target_tier="ARCHIVE",
                clone_before_action=True
            ),
            # Drop very old staging tables
            LifecyclePolicy(
                name="drop_old_staging",
                table_pattern="staging_*",
                min_age_days=30,
                action=ActionType.DROP,
                target_tier="",
                retention_days=30
            ),
            # Tier down large analytics tables
            LifecyclePolicy(
                name="tier_down_large_analytics",
                table_pattern="analytics_*",
                min_age_days=60,
                action=ActionType.TIER_DOWN,
                target_tier="WARM",
                clone_before_action=False
            ),
        ]

    def execute_policies(
        self,
        table_metadata: List[Dict[str, Any]],
        policies: Optional[List[LifecyclePolicy]] = None,
        alert_on_failure: bool = True
    ) -> List[ActionResult]:
        """
        Execute lifecycle policies on tables.

        Args:
            table_metadata: List of table metadata
            policies: Optional list of policies (uses default if not provided)
            alert_on_failure: Send alerts on failures

        Returns:
            List of action results
        """
        policies = policies or self.get_default_policies()
        results = []

        for table in table_metadata:
            for policy in policies:
                if self._matches_policy(table, policy):
                    result = self._execute_action(table, policy)
                    results.append(result)

                    if result.status == ActionStatus.FAILED and alert_on_failure:
                        self._send_alert(result)

        # Log summary
        self._log_summary(results)

        return results

    def _matches_policy(self, table: Dict[str, Any], policy: LifecyclePolicy) -> bool:
        """Check if table matches policy"""
        import fnmatch

        table_name = table.get('table_name', '')
        schema_name = table.get('schema_name', 'public')

        # Check table pattern
        if not fnmatch.fnmatch(table_name, policy.table_pattern):
            return False

        # Check age
        last_accessed = table.get('last_accessed')
        if not last_accessed:
            return False

        if isinstance(last_accessed, str):
            try:
                last_accessed = datetime.fromisoformat(last_accessed.replace('Z', '+00:'))
            except:
                return False

        age_days = (datetime.utcnow() - last_accessed).days

        return age_days >= policy.min_age_days

    def _execute_action(
        self,
        table: Dict[str, Any],
        policy: LifecyclePolicy
    ) -> ActionResult:
        """Execute lifecycle action on table"""
        table_name = table.get('table_name')
        schema_name = table.get('schema_name', 'public')
        action_id = str(uuid.uuid4())

        now = datetime.utcnow()
        result = ActionResult(
            action_id=action_id,
            table_name=table_name,
            schema_name=schema_name,
            action=policy.action,
            status=ActionStatus.RUNNING,
            started_at=now
        )

        logger.info(f"Executing {policy.action.value} on {schema_name}.{table_name}")

        try:
            # Generate SQL based on action
            if policy.action == ActionType.TIER_DOWN:
                sql = self._generate_tier_down_sql(schema_name, table_name, policy.target_tier)
            elif policy.action == ActionType.ARCHIVE:
                if self.clone_before_archive:
                    sql = self._generate_clone_and_archive_sql(
                        schema_name, table_name, policy.target_tier
                    )
                else:
                    sql = self._generate_archive_sql(schema_name, table_name, policy.target_tier)
            elif policy.action == ActionType.CLONE_BEFORE_ARCHIVE:
                sql = self._generate_clone_sql(schema_name, table_name)
            elif policy.action == ActionType.DROP:
                sql = self._generate_drop_sql(schema_name, table_name)
            else:
                raise ValueError(f"Unknown action: {policy.action}")

            result.sql_executed = sql

            if self.dry_run:
                logger.info(f"[DRY RUN] Would execute: {sql}")
                result.status = ActionStatus.COMPLETED
            else:
                # In real implementation, execute SQL here
                logger.info(f"Executing: {sql}")
                result.status = ActionStatus.COMPLETED
                result.bytes_moved = table.get('size_bytes', 0)

            result.completed_at = datetime.utcnow()

        except Exception as e:
            logger.error(f"Action failed: {e}")
            result.status = ActionStatus.FAILED
            result.error = str(e)
            result.completed_at = datetime.utcnow()

        self.action_history.append(result)
        return result

    def _generate_tier_down_sql(
        self,
        schema: str,
        table: str,
        tier: str
    ) -> str:
        """Generate SQL for tiering down storage"""
        return f"""-- Move {schema}.{table} to {tier} storage
ALTER TABLE {schema}.{table}
SET STORAGE_TIER = {tier.upper()};"""

    def _generate_archive_sql(
        self,
        schema: str,
        table: str,
        tier: str
    ) -> str:
        """Generate SQL for archiving table"""
        return f"""-- Archive {schema}.{table}
ALTER TABLE {schema}.{table}
SET STORAGE_TIER = {tier.upper()}
SET ARCHIVE = TRUE;"""

    def _generate_clone_and_archive_sql(
        self,
        schema: str,
        table: str,
        tier: str
    ) -> str:
        """Generate SQL for cloning before archiving"""
        return f"""-- Clone {schema}.{table} before archiving
CREATE TABLE {schema}.{table}_backup CLONE {schema}.{table};

-- Archive original table
ALTER TABLE {schema}.{table}
SET STORAGE_TIER = {tier.upper()}
SET ARCHIVE = TRUE;"""

    def _generate_clone_sql(self, schema: str, table: str) -> str:
        """Generate SQL for cloning table"""
        return f"""-- Clone {schema}.{table}
CREATE TABLE {schema}.{table}_backup CLONE {schema}.{table};"""

    def _generate_drop_sql(self, schema: str, table: str) -> str:
        """Generate SQL for dropping table"""
        return f"""-- Drop {schema}.{table} (backup should exist if policy requires)
DROP TABLE IF EXISTS {schema}.{table};"""

    def _send_alert(self, result: ActionResult):
        """Send alert for failed action"""
        message = f"Lifecycle action failed: {result.action.value} on {result.schema_name}.{result.table_name}: {result.error}"

        logger.error(message)

        if self.alert_callback:
            try:
                self.alert_callback({
                    'type': 'lifecycle_failure',
                    'action_id': result.action_id,
                    'table': f"{result.schema_name}.{result.table_name}",
                    'action': result.action.value,
                    'error': result.error,
                    'timestamp': result.started_at.isoformat()
                })
            except Exception as e:
                logger.error(f"Failed to send alert: {e}")

    def _log_summary(self, results: List[ActionResult]):
        """Log execution summary"""
        total = len(results)
        completed = sum(1 for r in results if r.status == ActionStatus.COMPLETED)
        failed = sum(1 for r in results if r.status == ActionStatus.FAILED)

        logger.info(f"Lifecycle automation summary: {total} tables processed, {completed} completed, {failed} failed")

    def get_history(
        self,
        table_name: Optional[str] = None,
        status: Optional[ActionStatus] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get action history.

        Args:
            table_name: Filter by table name
            status: Filter by status
            limit: Maximum entries

        Returns:
            List of action results
        """
        history = self.action_history

        if table_name:
            history = [h for h in history if h.table_name == table_name]

        if status:
            history = [h for h in history if h.status == status]

        history = history[-limit:]

        return [
            {
                'action_id': h.action_id,
                'table_name': h.table_name,
                'schema_name': h.schema_name,
                'action': h.action.value,
                'status': h.status.value,
                'started_at': h.started_at.isoformat(),
                'completed_at': h.completed_at.isoformat() if h.completed_at else None,
                'error': h.error,
                'bytes_moved': h.bytes_moved,
                'sql_executed': h.sql_executed
            }
            for h in history
        ]

    def get_metrics(self) -> Dict[str, Any]:
        """Get automation metrics"""
        if not self.action_history:
            return {
                'total_actions': 0,
                'completed': 0,
                'failed': 0,
                'total_bytes_processed': 0
            }

        completed = sum(1 for h in self.action_history if h.status == ActionStatus.COMPLETED)
        failed = sum(1 for h in self.action_history if h.status == ActionStatus.FAILED)
        bytes_processed = sum(h.bytes_moved for h in self.action_history)

        return {
            'total_actions': len(self.action_history),
            'completed': completed,
            'failed': failed,
            'success_rate': (completed / len(self.action_history) * 100) if self.action_history else 0,
            'total_bytes_processed': bytes_processed
        }

    def export_history(self, filepath: str):
        """Export action history to JSON"""
        with open(filepath, 'w') as f:
            json.dump(self.get_history(limit=10000), f, indent=2)
        logger.info(f"Exported lifecycle history to {filepath}")
