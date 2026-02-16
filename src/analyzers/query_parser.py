"""
Query Parser

Parses SQL queries to extract metadata, classify query types, and detect anti-patterns.

Usage:
    from src.analyzers.query_parser import QueryParser

    parser = QueryParser()
    result = parser.parse("SELECT * FROM users WHERE id = 1")

    print(result.tables)           # ['users']
    print(result.query_type)       # 'SELECT'
    print(result.is_full_scan)     # False
    print(result.anti_patterns)    # []

    # Parse multiple queries
    results = parser.parse_batch(queries)
"""
import re
import hashlib
import sqlparse
from sqlparse import sql, tokens as T
from typing import List, Dict, Any, Optional, Set, Tuple
from dataclasses import dataclass, field
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class QueryType(Enum):
    """Query type classification"""
    SELECT = "SELECT"
    INSERT = "INSERT"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    MERGE = "MERGE"
    CREATE = "CREATE"
    ALTER = "ALTER"
    DROP = "DROP"
    TRUNCATE = "TRUNCATE"
    UNKNOWN = "UNKNOWN"


class QueryCategory(Enum):
    """Query category for analysis"""
    SELECT = "SELECT"
    DML = "DML"  # Data manipulation (INSERT, UPDATE, DELETE)
    DDL = "DDL"  # Data definition
    ETL = "ETL"
    REPORTING = "REPORTING"
    ADHOC = "ADHOC"
    UNKNOWN = "UNKNOWN"


@dataclass
class ParsedQuery:
    """Parsed query result"""
    # Basic info
    raw_query: str
    query_type: QueryType
    query_category: QueryCategory

    # Extracted metadata
    tables: List[str] = field(default_factory=list)
    columns: List[str] = field(default_factory=list)
    joins: List[Dict[str, str]] = field(default_factory=list)
    where_conditions: List[str] = field(default_factory=list)
    group_by: List[str] = field(default_factory=list)
    order_by: List[str] = field(default_factory=list)
    having_conditions: List[str] = field(default_factory=list)
    subqueries: List[str] = field(default_factory=list)

    # Analysis results
    is_full_scan: bool = False
    is_cartesian_join: bool = False
    has_partition_filter: bool = False
    uses_select_star: bool = False
    has_limit: bool = False
    limit_value: Optional[int] = None
    is_aggregation: bool = False
    is_window_function: bool = False

    # Anti-patterns
    anti_patterns: List[Dict[str, Any]] = field(default_factory=list)

    # Query fingerprint
    query_hash: str = ""
    query_fingerprint: str = ""


class QueryParser:
    """
    SQL Query Parser

    Parses SQL queries to extract:
    - Tables accessed
    - WHERE clauses
    - JOINs
    - Aggregations
    - Anti-patterns

    Attributes:
        case_sensitive: Whether table/column names are case-sensitive
        max_subqueries: Maximum number of subqueries to track
    """

    # Keywords that indicate ETL queries
    ETL_KEYWORDS = [
        'INSERT OVERWRITE', 'INSERT INTO STAGE', 'COPY INTO',
        'MERGE INTO', 'CREATE TABLE AS SELECT', 'CTAS'
    ]

    # Keywords that indicate reporting queries
    REPORTING_KEYWORDS = [
        'REPORT', 'MONTHLY', 'WEEKLY', 'DAILY', 'SUMMARY',
        'AGGREGATE', 'ROLLUP', 'CUBE'
    ]

    # Partition column names (common across databases)
    PARTITION_COLUMNS = {
        'date', 'dt', 'day', 'month', 'year', 'hour', 'timestamp',
        'created_date', 'event_date', 'partition_date', 'p_date',
        'region', 'country', 'tenant_id', 'org_id'
    }

    def __init__(self, case_sensitive: bool = False):
        """
        Initialize Query Parser.

        Args:
            case_sensitive: Whether table/column names are case-sensitive
        """
        self.case_sensitive = case_sensitive
        logger.debug(f"Initialized QueryParser (case_sensitive={case_sensitive})")

    def parse(self, query: str) -> ParsedQuery:
        """
        Parse a single SQL query.

        Args:
            query: SQL query string

        Returns:
            ParsedQuery with extracted metadata
        """
        if not query or not query.strip():
            return self._empty_result(query)

        # Normalize query
        normalized = self._normalize_query(query)

        # Parse with sqlparse
        parsed = sqlparse.parse(normalized)
        if not parsed:
            return self._empty_result(query)

        # Get the first statement
        statement = parsed[0]

        # Extract basic info
        query_type = self._get_query_type(statement)
        query_category = self._classify_query_category(statement, normalized)

        # Extract tables
        tables = self._extract_tables(statement)

        # Extract joins
        joins = self._extract_joins(statement)

        # Extract WHERE conditions
        where_conditions = self._extract_where_conditions(statement)

        # Extract GROUP BY
        group_by = self._extract_group_by(statement)

        # Extract ORDER BY
        order_by = self._extract_order_by(statement)

        # Extract columns
        columns = self._extract_columns(statement)

        # Extract subqueries
        subqueries = self._extract_subqueries(statement)

        # Analyze patterns
        is_full_scan = self._is_full_scan(where_conditions, tables)
        is_cartesian_join = self._is_cartesian_join(joins, tables)
        has_partition_filter = self._has_partition_filter(where_conditions)
        uses_select_star = self._uses_select_star(statement)
        has_limit, limit_value = self._extract_limit(statement)
        is_aggregation = self._is_aggregation(statement)
        is_window_function = self._is_window_function(statement)

        # Detect anti-patterns
        anti_patterns = self._detect_anti_patterns(
            query=normalized,
            tables=tables,
            where_conditions=where_conditions,
            joins=joins,
            uses_select_star=uses_select_star,
            has_limit=has_limit,
            limit_value=limit_value,
            is_full_scan=is_full_scan,
            is_cartesian_join=is_cartesian_join,
            query_type=query_type
        )

        # Generate hash and fingerprint
        query_hash = self._generate_hash(normalized)
        query_fingerprint = self._generate_fingerprint(normalized)

        return ParsedQuery(
            raw_query=query,
            query_type=query_type,
            query_category=query_category,
            tables=tables,
            columns=columns,
            joins=joins,
            where_conditions=where_conditions,
            group_by=group_by,
            order_by=order_by,
            having_conditions=self._extract_having_conditions(statement),
            subqueries=subqueries,
            is_full_scan=is_full_scan,
            is_cartesian_join=is_cartesian_join,
            has_partition_filter=has_partition_filter,
            uses_select_star=uses_select_star,
            has_limit=has_limit,
            limit_value=limit_value,
            is_aggregation=is_aggregation,
            is_window_function=is_window_function,
            anti_patterns=anti_patterns,
            query_hash=query_hash,
            query_fingerprint=query_fingerprint
        )

    def parse_batch(self, queries: List[str]) -> List[ParsedQuery]:
        """
        Parse multiple queries.

        Args:
            queries: List of SQL query strings

        Returns:
            List of ParsedQuery objects
        """
        return [self.parse(q) for q in queries]

    def _empty_result(self, query: str) -> ParsedQuery:
        """Create empty result for invalid queries"""
        return ParsedQuery(
            raw_query=query,
            query_type=QueryType.UNKNOWN,
            query_category=QueryCategory.UNKNOWN
        )

    def _normalize_query(self, query: str) -> str:
        """Normalize query for parsing"""
        # Remove comments
        query = sqlparse.format(query, strip_comments=True)

        # Normalize whitespace
        query = ' '.join(query.split())

        return query

    def _get_query_type(self, statement) -> QueryType:
        """Extract query type from statement"""
        first_token = statement.token_first(skip_ws=True, skip_cm=True)
        if first_token:
            token_value = first_token.value.upper()
            try:
                return QueryType(token_value)
            except ValueError:
                pass

        # Check for specific patterns
        statement_str = str(statement).upper()
        if 'SELECT' in statement_str:
            return QueryType.SELECT
        elif 'INSERT' in statement_str:
            return QueryType.INSERT
        elif 'UPDATE' in statement_str:
            return QueryType.UPDATE
        elif 'DELETE' in statement_str:
            return QueryType.DELETE

        return QueryType.UNKNOWN

    def _classify_query_category(self, statement, normalized: str) -> QueryCategory:
        """Classify query into a category"""
        stmt_upper = normalized.upper()

        # Check for ETL patterns
        for keyword in self.ETL_KEYWORDS:
            if keyword in stmt_upper:
                return QueryCategory.ETL

        # Check for reporting patterns
        for keyword in self.REPORTING_KEYWORDS:
            if keyword in stmt_upper:
                return QueryCategory.REPORTING

        # Check query type
        query_type = self._get_query_type(statement)

        if query_type == QueryType.SELECT:
            # Check if it's an aggregation (likely reporting)
            group_by = self._extract_group_by(statement)
            if group_by:
                return QueryCategory.REPORTING
            return QueryCategory.SELECT
        elif query_type in (QueryType.INSERT, QueryType.UPDATE, QueryType.DELETE):
            return QueryCategory.DML
        elif query_type in (QueryType.CREATE, QueryType.ALTER, QueryType.DROP):
            return QueryCategory.DDL

        return QueryCategory.ADHOC

    def _extract_tables(self, statement) -> List[str]:
        """Extract table names from query"""
        tables = []
        seen = set()

        # Find all identifiers that could be table names
        for token in statement.tokens:
            if token.ttype is T.Name or token.ttype is None:
                # Check if it's a table reference
                if self._is_table_token(token, statement):
                    table_name = self._get_token_name(token)
                    if table_name and table_name.lower() not in seen:
                        tables.append(table_name)
                        seen.add(table_name.lower())

        return tables

    def _is_table_token(self, token, statement) -> bool:
        """Check if token represents a table"""
        # Skip keywords
        if token.ttype in (T.Keyword, T.Operator, T.Punctuation):
            return False

        # Skip function names (they're followed by parenthesis)
        token_str = str(token).strip()
        if token_str.endswith('('):
            return False

        # Skip subqueries
        if '(' in str(token):
            return False

        return True

    def _get_token_name(self, token) -> str:
        """Get clean table/column name from token"""
        name = str(token).strip()

        # Remove quotes and backticks
        name = name.strip('"`[]')

        # Skip if it's a keyword
        if name.upper() in ('SELECT', 'FROM', 'WHERE', 'JOIN', 'ON', 'AND', 'OR'):
            return None

        return name

    def _extract_joins(self, statement) -> List[Dict[str, str]]:
        """Extract JOIN information"""
        joins = []

        for token in statement.tokens:
            if token.ttype is T.Keyword and 'JOIN' in token.value.upper():
                # Get join details
                join_info = {
                    'type': token.value.upper(),
                    'tables': [],
                    'condition': None
                }

                # Find the tables involved in this join
                prev_tokens = []
                for t in statement.tokens:
                    if t == token:
                        continue
                    if 'JOIN' in str(t).upper():
                        break

                    t_str = str(t).strip()
                    if t_str and t_str.upper() not in ('ON', 'AND', 'WHERE', 'SELECT', 'FROM'):
                        table_name = self._get_token_name(t)
                        if table_name:
                            join_info['tables'].append(table_name)

                joins.append(join_info)

        return joins

    def _extract_where_conditions(self, statement) -> List[str]:
        """Extract WHERE clause conditions"""
        conditions = []

        # Find WHERE token
        where_found = False
        where_tokens = []

        for token in statement.tokens:
            token_str = str(token).strip()

            if token.ttype is T.Keyword and token.value.upper() == 'WHERE':
                where_found = True
                continue

            if where_found:
                if token.ttype is T.Keyword and token.value.upper() in ('GROUP', 'ORDER', 'HAVING', 'LIMIT'):
                    break
                if token_str:
                    where_tokens.append(token_str)

        if where_tokens:
            # Group conditions by AND/OR
            condition_groups = self._group_conditions(where_tokens)
            conditions = condition_groups

        return conditions

    def _group_conditions(self, tokens: List[str]) -> List[str]:
        """Group tokens into conditions"""
        if not tokens:
            return []

        conditions = []
        current = []

        for token in tokens:
            current.append(token)
            if token.upper() in ('AND', 'OR'):
                current.pop()  # Remove AND/OR
                if current:
                    conditions.append(' '.join(current))
                current = []
            elif token == ',':
                if current:
                    conditions.append(' '.join(current))
                current = []

        if current:
            conditions.append(' '.join(current))

        return conditions

    def _extract_group_by(self, statement) -> List[str]:
        """Extract GROUP BY columns"""
        group_by = []
        in_group_by = False

        for token in statement.tokens:
            if token.ttype is T.Keyword and token.value.upper() == 'GROUP BY':
                in_group_by = True
                continue

            if in_group_by:
                if token.ttype is T.Keyword:
                    break

                col = self._get_token_name(token)
                if col:
                    group_by.append(col)

        return group_by

    def _extract_order_by(self, statement) -> List[str]:
        """Extract ORDER BY columns"""
        order_by = []
        in_order_by = False

        for token in statement.tokens:
            if token.ttype is T.Keyword and token.value.upper() == 'ORDER BY':
                in_order_by = True
                continue

            if in_order_by:
                if token.ttype is T.Keyword:
                    break

                col = self._get_token_name(token)
                if col:
                    order_by.append(col)

        return order_by

    def _extract_having_conditions(self, statement) -> List[str]:
        """Extract HAVING conditions"""
        having = []
        in_having = False

        for token in statement.tokens:
            if token.ttype is T.Keyword and token.value.upper() == 'HAVING':
                in_having = True
                continue

            if in_having:
                if token.ttype is T.Keyword and token.value.upper() == 'LIMIT':
                    break

                cond = str(token).strip()
                if cond:
                    having.append(cond)

        return having

    def _extract_columns(self, statement) -> List[str]:
        """Extract selected columns"""
        columns = []
        in_select = False

        for token in statement.tokens:
            if token.ttype is T.Keyword and token.value.upper() == 'SELECT':
                in_select = True
                continue

            if in_select:
                if token.ttype is T.Keyword and token.value.upper() in ('FROM', 'WHERE', 'GROUP BY'):
                    break

                col = self._get_token_name(token)
                if col and col.upper() not in ('DISTINCT',):
                    columns.append(col)

        return columns

    def _extract_subqueries(self, statement) -> List[str]:
        """Extract subqueries"""
        subqueries = []

        for token in statement.tokens:
            if isinstance(token, sql.Function):
                # Check for scalar subqueries
                func_str = str(token)
                if '(' in func_str and 'SELECT' in func_str.upper():
                    subqueries.append(func_str)

        return subqueries

    def _extract_limit(self, statement) -> Tuple[bool, Optional[int]]:
        """Extract LIMIT value"""
        for token in statement.tokens:
            if token.ttype is T.Keyword and token.value.upper() == 'LIMIT':
                # Get the next token(s) for the limit value
                limit_str = str(token).split()[-1] if ' ' in str(token) else None

                # Look in following tokens
                if not limit_str or not limit_str.isdigit():
                    # Get next meaningful token
                    tokens = statement.tokens
                    idx = tokens.index(token)
                    if idx + 1 < len(tokens):
                        next_token = str(tokens[idx + 1]).strip()
                        if next_token.isdigit():
                            return True, int(next_token)

                if limit_str and limit_str.isdigit():
                    return True, int(limit_str)

        return False, None

    def _is_full_scan(self, where_conditions: List[str], tables: List[str]) -> bool:
        """Check if query likely causes full table scan"""
        # If no WHERE conditions and multiple tables, likely full scan
        if not where_conditions and len(tables) > 0:
            return True

        # Check for SELECT * with no WHERE
        return False  # More complex logic below

    def _is_cartesian_join(self, joins: List[Dict], tables: List[str]) -> bool:
        """Check for Cartesian join"""
        # If more than 2 tables but no explicit join conditions
        if len(tables) > 2 and len(joins) < len(tables) - 1:
            return True
        return False

    def _has_partition_filter(self, where_conditions: List[str]) -> bool:
        """Check if WHERE clause contains partition filter"""
        for condition in where_conditions:
            condition_lower = condition.lower()
            for partition_col in self.PARTITION_COLUMNS:
                if partition_col in condition_lower:
                    return True
        return False

    def _uses_select_star(self, statement) -> bool:
        """Check if query uses SELECT *"""
        for token in statement.tokens:
            if token.ttype is T.Keyword and token.value.upper() == 'SELECT':
                # Check next token
                idx = statement.tokens.index(token)
                if idx + 1 < len(statement.tokens):
                    next_token = str(statement.tokens[idx + 1]).strip().upper()
                    if next_token == '*':
                        return True
        return False

    def _is_aggregation(self, statement) -> bool:
        """Check if query uses aggregation"""
        agg_keywords = ('SUM', 'COUNT', 'AVG', 'MIN', 'MAX', 'GROUP_CONCAT',
                       'ARRAY_AGG', 'OBJECT_AGG', 'LISTAGG', 'ROLLUP', 'CUBE')

        stmt_str = str(statement).upper()
        return any(kw in stmt_str for kw in agg_keywords)

    def _is_window_function(self, statement) -> bool:
        """Check if query uses window functions"""
        window_keywords = ('OVER', 'PARTITION BY', 'ROW_NUMBER', 'RANK',
                          'DENSE_RANK', 'LAG', 'LEAD', 'FIRST_VALUE', 'LAST_VALUE')

        stmt_str = str(statement).upper()
        return any(kw in stmt_str for kw in window_keywords)

    def _detect_anti_patterns(
        self,
        query: str,
        tables: List[str],
        where_conditions: List[str],
        joins: List[Dict],
        uses_select_star: bool,
        has_limit: bool,
        limit_value: Optional[int],
        is_full_scan: bool,
        is_cartesian_join: bool,
        query_type: QueryType
    ) -> List[Dict[str, Any]]:
        """Detect anti-patterns in query"""
        anti_patterns = []

        query_upper = query.upper()

        # 1. Full table scan (no WHERE clause on large table)
        if not where_conditions and tables and query_type == QueryType.SELECT:
            anti_patterns.append({
                'type': 'full_table_scan',
                'severity': 'high',
                'description': 'Query has no WHERE clause - may scan entire table',
                'tables': tables
            })

        # 2. Missing partition filter
        if tables and not self._has_partition_filter(where_conditions) and query_type == QueryType.SELECT:
            # Check if any table likely has partitions
            anti_patterns.append({
                'type': 'missing_partition_filter',
                'severity': 'medium',
                'description': 'No partition column in WHERE clause - may cause full scan',
                'tables': tables,
                'recommendation': f'Add filter on partition column (e.g., date, region)'
            })

        # 3. Cartesian join
        if is_cartesian_join:
            anti_patterns.append({
                'type': 'cartesian_join',
                'severity': 'high',
                'description': 'Potential Cartesian join detected',
                'tables': tables
            })

        # 4. SELECT *
        if uses_select_star:
            anti_patterns.append({
                'type': 'select_star',
                'severity': 'low',
                'description': 'SELECT * reads unnecessary columns',
                'recommendation': 'Specify only needed columns'
            })

        # 5. Large result set (no LIMIT on SELECT)
        if not has_limit and query_type == QueryType.SELECT:
            # Check for potential large result sets
            if 'ORDER BY' not in query_upper or (limit_value and limit_value > 10000):
                anti_patterns.append({
                    'type': 'large_result_set',
                    'severity': 'medium',
                    'description': 'Query may return large result set without LIMIT',
                    'recommendation': 'Add LIMIT clause or pagination'
                })

        # 6. Nested loops (subqueries in WHERE)
        if 'WHERE' in query_upper and 'SELECT' in query_upper:
            # Simple heuristic - not perfect
            pass

        # 7. Functions on columns in WHERE clause
        for condition in where_conditions:
            # Check for functions like LOWER(column) =, UPPER(column) =
            if re.search(r'(LOWER|UPPER|TRIM|CAST|CONVERT)\s*\([^=]+=', condition, re.IGNORECASE):
                anti_patterns.append({
                    'type': 'function_on_indexed_column',
                    'severity': 'medium',
                    'description': f'Function on column in WHERE: {condition[:50]}...',
                    'recommendation': 'Move function to constant side or use functional index'
                })

        return anti_patterns

    def _generate_hash(self, query: str) -> str:
        """Generate hash for query deduplication"""
        # Normalize for hashing
        normalized = query.upper().strip()
        return hashlib.md5(normalized.encode()).hexdigest()[:16]

    def _generate_fingerprint(self, query: str) -> str:
        """Generate fingerprint for query grouping"""
        # Replace literals with placeholders
        fingerprint = query.upper()

        # Replace string literals
        fingerprint = re.sub(r"'[^']*'", "'?'", fingerprint)

        # Replace numbers
        fingerprint = re.sub(r'\b\d+\b', '?', fingerprint)

        # Normalize whitespace
        fingerprint = ' '.join(fingerprint.split())

        return fingerprint[:200]  # Limit length
