"""
Snowflake Data Collector

Collects query history, warehouse metering, and table metadata from Snowflake.

Usage:
    from src.collectors.snowflake_collector import SnowflakeQueryCollector

    collector = SnowflakeQueryCollector(
        user='admin',
        account='myaccount',
        warehouse='COMPUTE_WH',
        database='SNOWFLAKE',
        schema='ACCOUNT_USAGE',
        role='ACCOUNTADMIN'
    )

    # Fetch query history
    queries = collector.fetch_query_history(
        start_time=datetime(2024, 1, 1),
        end_time=datetime(2024, 1, 2)
    )

    # Fetch warehouse metering
    metering = collector.fetch_warehouse_metering(
        start_date=date(2024, 1, 1),
        end_date=date(2024, 1, 31)
    )

    # Get table metadata
    tables = collector.get_table_metadata(database='MY_DB')

    # Incremental collection
    last_run = collector.get_last_collection_time()
    new_queries = collector.fetch_query_history(since=last_run)
"""
import logging
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any, Generator
from dataclasses import dataclass
import time
import os

try:
    import snowflake.connector
    from snowflake.connector import Error as SnowflakeError
    SNOWFLAKE_SDK_AVAILABLE = True
except ImportError:
    SNOWFLAKE_SDK_AVAILABLE = False
    SnowflakeError = Exception

# Configure logging
logger = logging.getLogger(__name__)


@dataclass
class SnowflakeConfig:
    """Configuration for Snowflake connection"""
    user: str
    account: str
    password: Optional[str] = None
    warehouse: Optional[str] = None
    database: Optional[str] = None
    schema: Optional[str] = None
    role: Optional[str] = None
    authenticator: Optional[str] = None
    private_key_file: Optional[str] = None
    private_key_passphrase: Optional[str] = None
    # OAuth fields
    token: Optional[str] = None
    id_token: Optional[str] = None

    @classmethod
    def from_dict(cls, config: Dict[str, Any]) -> 'SnowflakeConfig':
        """Create config from dictionary"""
        return cls(**{k: v for k, v in config.items() if k in cls.__annotations__})


class SnowflakeQueryCollector:
    """
    Collects data from Snowflake's ACCOUNT_USAGE views.

    This collector fetches:
    - Query history from QUERY_HISTORY
    - Warehouse metering from WAREHOUSE_METERING_HISTORY
    - Table metadata from INFORMATION_SCHEMA

    Attributes:
        config: SnowflakeConfig object with connection parameters
        retry_count: Number of retries for failed operations
        retry_delay: Delay between retries in seconds
    """

    # Warehouse size to credits per second mapping (Snowflake pricing)
    WAREHOUSE_CREDITS_PER_SECOND = {
        'XSMALL': 1 / 3600,      # 1 credit per hour
        'SMALL': 2 / 3600,       # 2 credits per hour
        'MEDIUM': 4 / 3600,      # 4 credits per hour
        'LARGE': 8 / 3600,       # 8 credits per hour
        'XLARGE': 16 / 3600,    # 16 credits per hour
        '2XLARGE': 32 / 3600,   # 32 credits per hour
        '3XLARGE': 64 / 3600,   # 64 credits per hour
        '4XLARGE': 128 / 3600,  # 128 credits per hour
    }

    # Default cost per credit (USD)
    DEFAULT_COST_PER_CREDIT = 2.00

    def __init__(
        self,
        user: str,
        account: str,
        password: Optional[str] = None,
        warehouse: Optional[str] = None,
        database: str = 'SNOWFLAKE',
        schema: str = 'ACCOUNT_USAGE',
        role: Optional[str] = None,
        authenticator: Optional[str] = None,
        private_key_file: Optional[str] = None,
        private_key_passphrase: Optional[str] = None,
        token: Optional[str] = None,
        id_token: Optional[str] = None,
        retry_count: int = 3,
        retry_delay: float = 1.0,
        cost_per_credit: float = DEFAULT_COST_PER_CREDIT,
        state_file: Optional[str] = None
    ):
        """
        Initialize Snowflake Query Collector.

        Args:
            user: Snowflake username
            account: Snowflake account identifier (e.g., 'mycompany.us-east-1')
            password: Password for password authentication
            warehouse: Default warehouse to use
            database: Database for ACCOUNT_USAGE views (default: SNOWFLAKE)
            schema: Schema for ACCOUNT_USAGE views (default: ACCOUNT_USAGE)
            role: Role to use for the session
            authenticator: Authenticator type (e.g., 'externalbrowser', 'oauth')
            private_key_file: Path to private key file for key-pair auth
            private_key_passphrase: Passphrase for encrypted private key
            token: OAuth token for OAuth authentication
            id_token: External ID token for SAML/SSO
            retry_count: Number of retries for failed operations
            retry_delay: Base delay between retries in seconds
            cost_per_credit: Cost per credit in USD
            state_file: Path to file for storing collection state
        """
        self.config = SnowflakeConfig(
            user=user,
            account=account,
            password=password,
            warehouse=warehouse,
            database=database,
            schema=schema,
            role=role,
            authenticator=authenticator,
            private_key_file=private_key_file,
            private_key_passphrase=private_key_passphrase,
            token=token,
            id_token=id_token
        )
        self.retry_count = retry_count
        self.retry_delay = retry_delay
        self.cost_per_credit = cost_per_credit
        self.state_file = state_file or os.path.expanduser('~/.cost_engine/snowflake_state.json')
        self._connection = None
        self._last_collection_time: Optional[datetime] = None

        # Ensure state directory exists
        state_dir = os.path.dirname(self.state_file)
        if state_dir and not os.path.exists(state_dir):
            os.makedirs(state_dir, exist_ok=True)

        logger.info(f"Initialized SnowflakeQueryCollector for account: {account}")

    def _create_connection(self) -> 'snowflake.connector.SnowflakeConnection':
        """
        Create a Snowflake connection.

        Returns:
            snowflake.connector.SnowflakeConnection: Active connection

        Raises:
            SnowflakeError: If connection fails
        """
        connect_params = {
            'user': self.config.user,
            'account': self.config.account,
            'database': self.config.database,
            'schema': self.config.schema,
        }

        # Add optional parameters
        if self.config.password:
            connect_params['password'] = self.config.password
        if self.config.warehouse:
            connect_params['warehouse'] = self.config.warehouse
        if self.config.role:
            connect_params['role'] = self.config.role
        if self.config.authenticator:
            connect_params['authenticator'] = self.config.authenticator
        if self.config.private_key_file:
            # Key pair authentication
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.backends import default_backend

            with open(self.config.private_key_file, 'rb') as f:
                private_key = serialization.load_pem_private_key(
                    f.read(),
                    password=self.config.private_key_passphrase.encode() if self.config.private_key_passphrase else None,
                    backend=default_backend()
                )

            connect_params['private_key'] = private_key.private_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption()
            )
        if self.config.token:
            connect_params['token'] = self.config.token
        if self.config.id_token:
            connect_params['id_token'] = self.config.id_token

        logger.debug(f"Connecting to Snowflake account: {self.config.account}")
        return snowflake.connector.connect(**connect_params)

    def _get_connection(self) -> 'snowflake.connector.SnowflakeConnection':
        """
        Get or create a Snowflake connection.

        Returns:
            snowflake.connector.SnowflakeConnection: Active connection
        """
        if self._connection is None or self._connection.is_closed():
            self._connection = self._create_connection()
        return self._connection

    def _execute_with_retry(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute a query with retry logic.

        Args:
            query: SQL query to execute
            params: Optional query parameters

        Returns:
            List of result rows as dictionaries

        Raises:
            SnowflakeError: If all retries fail
        """
        last_error = None

        for attempt in range(self.retry_count):
            try:
                conn = self._get_connection()
                cursor = conn.cursor(snowflake.connector.DictCursor)

                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)

                results = cursor.fetchall()
                cursor.close()

                logger.debug(f"Query executed successfully, returned {len(results)} rows")
                return [dict(row) for row in results]

            except SnowflakeError as e:
                last_error = e
                logger.warning(
                    f"Query failed (attempt {attempt + 1}/{self.retry_count}): {e}"
                )

                # Close and recreate connection on error
                if self._connection:
                    try:
                        self._connection.close()
                    except Exception:
                        pass
                    self._connection = None

                if attempt < self.retry_count - 1:
                    wait_time = self.retry_delay * (2 ** attempt)  # Exponential backoff
                    time.sleep(wait_time)
                else:
                    logger.error(f"Query failed after {self.retry_count} attempts")

        raise last_error

    def fetch_query_history(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        since: Optional[datetime] = None,
        user_name: Optional[str] = None,
        warehouse_name: Optional[str] = None,
        limit: int = 10000
    ) -> List[Dict[str, Any]]:
        """
        Fetch query history from QUERY_HISTORY.

        Fetches queries within the specified time range. Uses QUERY_HISTORY
        which provides up to 365 days of history.

        Args:
            start_time: Start of time range (inclusive)
            end_time: End of time range (inclusive)
            since: Shorthand for start_time (queries since this time)
            user_name: Filter by specific user
            warehouse_name: Filter by specific warehouse
            limit: Maximum number of rows to return

        Returns:
            List of query history records with fields:
            - QUERY_ID: Unique query identifier
            - QUERY_TEXT: The SQL query text
            - USER_NAME: User who executed the query
            - WAREHOUSE_NAME: Warehouse used
            - WAREHOUSE_SIZE: Size of warehouse
            - EXECUTION_TIME: Execution time in milliseconds
            - BYTES_SCANNED: Bytes scanned by the query
            - BYTES_SPILLED_TO_LOCAL: Bytes spilled to local storage
            - BYTES_SPILLED_TO_REMOTE: Bytes spilled to remote storage
            - CREDITS_USED: Credits consumed
            - START_TIME: Query start timestamp
            - END_TIME: Query end timestamp
            - QUERY_TYPE: Type of query (SELECT, INSERT, etc.)
            - SESSION_ID: Session identifier
            - DATABASE_NAME: Database used
            - SCHEMA_NAME: Schema used

        Raises:
            SnowflakeError: If query fails
        """
        # Build WHERE clause
        conditions = []
        params = {}

        if since:
            conditions.append("START_TIME >= %(since)s")
            params['since'] = since

        if start_time:
            conditions.append("START_TIME >= %(start_time)s")
            params['start_time'] = start_time

        if end_time:
            conditions.append("START_TIME <= %(end_time)s")
            params['end_time'] = end_time

        if user_name:
            conditions.append("USER_NAME = %(user_name)s")
            params['user_name'] = user_name

        if warehouse_name:
            conditions.append("WAREHOUSE_NAME = %(warehouse_name)s")
            params['warehouse_name'] = warehouse_name

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        query = f"""
            SELECT
                QUERY_ID,
                QUERY_TEXT,
                USER_NAME,
                WAREHOUSE_NAME,
                WAREHOUSE_SIZE,
                EXECUTION_TIME,
                BYTES_SCANNED,
                BYTES_SPILLED_TO_LOCAL,
                BYTES_SPILLED_TO_REMOTE,
                CREDITS_USED,
                START_TIME,
                END_TIME,
                QUERY_TYPE,
                SESSION_ID,
                DATABASE_NAME,
                SCHEMA_NAME,
                ROLE_NAME
            FROM {self.config.database}.{self.config.schema}.QUERY_HISTORY
            WHERE {where_clause}
            ORDER BY START_TIME DESC
            LIMIT %(limit)s
        """
        params['limit'] = limit

        logger.info(
            f"Fetching query history from {start_time or since} to {end_time}, "
            f"limit={limit}"
        )

        results = self._execute_with_retry(query, params)

        # Update last collection time
        if results:
            self._last_collection_time = results[0].get('START_TIME')
            self.save_collection_state()

        logger.info(f"Fetched {len(results)} query history records")
        return results

    def fetch_warehouse_metering(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        warehouse_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Fetch warehouse metering history.

        Gets credit usage per warehouse per day from WAREHOUSE_METERING_HISTORY.

        Args:
            start_date: Start date (inclusive)
            end_date: End date (inclusive)
            warehouse_name: Filter by specific warehouse

        Returns:
            List of metering records with fields:
            - WAREHOUSE_NAME: Warehouse name
            - START_TIME: Start of the hour
            - CREDITS_USED: Credits consumed
            - CREDITS_USED_COMPUTE: Credits for compute
            - CREDITS_USED_CLOUD_SERVICES: Credits for cloud services

        Raises:
            SnowflakeError: If query fails
        """
        conditions = []
        params = {}

        if start_date:
            conditions.append("START_TIME >= %(start_date)s")
            params['start_date'] = start_date

        if end_date:
            conditions.append("START_TIME <= %(end_date)s")
            params['end_date'] = end_date + timedelta(days=1)  # Include end date

        if warehouse_name:
            conditions.append("WAREHOUSE_NAME = %(warehouse_name)s")
            params['warehouse_name'] = warehouse_name

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        query = f"""
            SELECT
                WAREHOUSE_NAME,
                START_TIME,
                CREDITS_USED,
                CREDITS_USED_COMPUTE,
                CREDITS_USED_CLOUD_SERVICES
            FROM {self.config.database}.{self.config.schema}.WAREHOUSE_METERING_HISTORY
            WHERE {where_clause}
            ORDER BY START_TIME DESC
        """

        logger.info(f"Fetching warehouse metering from {start_date} to {end_date}")

        results = self._execute_with_retry(query, params)
        logger.info(f"Fetched {len(results)} metering records")
        return results

    def get_table_metadata(
        self,
        database: Optional[str] = None,
        schema: Optional[str] = None,
        table_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get table metadata from INFORMATION_SCHEMA.

        Args:
            database: Filter by specific database
            schema: Filter by specific schema
            table_name: Filter by specific table name

        Returns:
            List of table metadata with fields:
            - TABLE_CATALOG: Database name
            - TABLE_SCHEMA: Schema name
            - TABLE_NAME: Table name
            - TABLE_TYPE: Type of table (BASE TABLE, VIEW, etc.)
            - ROW_COUNT: Approximate row count
            - BYTES: Size in bytes
            - CREATED: Creation timestamp
            - LAST_ALTERED: Last modification timestamp
            - PARTITION_COUNT: Number of partitions (if clustered)

        Raises:
            SnowflakeError: If query fails
        """
        conditions = []
        params = {}

        if database:
            conditions.append("TABLE_CATALOG = %(database)s")
            params['database'] = database.upper()

        if schema:
            conditions.append("TABLE_SCHEMA = %(schema)s")
            params['schema'] = schema.upper()

        if table_name:
            conditions.append("TABLE_NAME = %(table_name)s")
            params['table_name'] = table_name.upper()

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        query = f"""
            SELECT
                TABLE_CATALOG,
                TABLE_SCHEMA,
                TABLE_NAME,
                TABLE_TYPE,
                ROW_COUNT,
                BYTES,
                CREATED,
                LAST_ALTERED,
                COMMENT
            FROM {self.config.database}.INFORMATION_SCHEMA.TABLES
            WHERE {where_clause}
            ORDER BY TABLE_CATALOG, TABLE_SCHEMA, TABLE_NAME
        """

        logger.info(f"Fetching table metadata for {database}.{schema}")

        results = self._execute_with_retry(query, params)
        logger.info(f"Fetched {len(results)} table metadata records")
        return results

    def get_warehouse_info(self) -> List[Dict[str, Any]]:
        """
        Get information about all warehouses.

        Returns:
            List of warehouse information including size, state, etc.

        Raises:
            SnowflakeError: If query fails
        """
        query = """
            SELECT
                NAME,
                WAREHOUSE_SIZE,
                WAREHOUSE_TYPE,
                STATE,
                RUNNING,
                QUEUED,
                IS_DEFAULT,
                IS_CURRENT
            FROM {db}.INFORMATION_SCHEMA.WAREHOUSES
            ORDER BY NAME
        """.format(db=self.config.database)

        results = self._execute_with_retry(query)
        logger.info(f"Fetched {len(results)} warehouse records")
        return results

    def get_last_collection_time(self) -> Optional[datetime]:
        """
        Get the last time queries were collected.

        Returns:
            Last collection time or None if never collected
        """
        if self._last_collection_time:
            return self._last_collection_time

        # Try to load from state file
        return self.load_collection_state()

    def save_collection_state(self):
        """Save collection state to file."""
        import json

        if self._last_collection_time:
            state = {
                'last_collection_time': self._last_collection_time.isoformat()
            }
            try:
                with open(self.state_file, 'w') as f:
                    json.dump(state, f)
                logger.debug(f"Saved collection state to {self.state_file}")
            except Exception as e:
                logger.warning(f"Failed to save collection state: {e}")

    def load_collection_state(self) -> Optional[datetime]:
        """Load collection state from file."""
        import json

        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, 'r') as f:
                    state = json.load(f)

                last_time = state.get('last_collection_time')
                if last_time:
                    self._last_collection_time = datetime.fromisoformat(last_time)
                    logger.info(f"Loaded last collection time: {self._last_collection_time}")
                    return self._last_collection_time
            except Exception as e:
                logger.warning(f"Failed to load collection state: {e}")

        return None

    def incremental_collect(
        self,
        lookback_hours: int = 24
    ) -> Generator[Dict[str, Any], None, None]:
        """
        Incrementally collect new queries since last run.

        This is a convenience method that:
        1. Gets the last collection time (or uses lookback_hours)
        2. Fetches new queries
        3. Yields them one at a time

        Args:
            lookback_hours: Hours to look back if no last collection time

        Yields:
            Query records that are new since last collection
        """
        last_time = self.get_last_collection_time()

        if last_time is None:
            # No previous collection, use lookback
            last_time = datetime.utcnow() - timedelta(hours=lookback_hours)
            logger.info(f"No previous collection, looking back {lookback_hours} hours")

        logger.info(f"Incrementally collecting queries since {last_time}")

        queries = self.fetch_query_history(since=last_time)

        for query in queries:
            yield query

        logger.info(f"Incremental collection complete, processed {len(queries)} new queries")

    def close(self):
        """Close the Snowflake connection."""
        if self._connection and not self._connection.is_closed():
            self._connection.close()
            logger.debug("Closed Snowflake connection")

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
        return False
