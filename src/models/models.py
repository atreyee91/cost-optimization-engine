"""
SQLAlchemy ORM Models for Cost Optimization Engine
"""
from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Column, Integer, String, BigInteger, Text, Numeric,
    DateTime, Date, Index, UniqueConstraint, ForeignKey
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class TableMetadata(Base):
    """Model for table metadata in the data warehouse"""
    __tablename__ = 'table_metadata'

    table_id = Column(Integer, primary_key=True)
    table_name = Column(String(255), nullable=False)
    schema_name = Column(String(255), nullable=False)
    row_count = Column(BigInteger, default=0)
    size_bytes = Column(BigInteger, default=0)
    last_accessed = Column(DateTime(timezone=True))
    partition_key = Column(String(255))
    clustering_keys = Column(Text)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint('table_name', 'schema_name', name='uq_table_schema'),
    )

    def __repr__(self):
        return f"<TableMetadata(table_name='{self.table_name}', schema_name='{self.schema_name}')>"


class QueryLog(Base):
    """Model for query execution logs"""
    __tablename__ = 'query_logs'

    query_id = Column(Integer, primary_key=True)
    platform = Column(String(50), nullable=False)
    user_name = Column(String(255), nullable=False)
    query_text = Column(Text, nullable=False)
    execution_time_ms = Column(BigInteger, nullable=False)
    bytes_scanned = Column(BigInteger, default=0)
    credits_used = Column(Numeric(10, 6), default=0)
    estimated_cost = Column(Numeric(10, 6), default=0)
    start_time = Column(DateTime(timezone=True), nullable=False)
    end_time = Column(DateTime(timezone=True), nullable=False)
    warehouse_name = Column(String(255))
    tables_accessed = Column(Text)
    team = Column(String(255))
    project = Column(String(255))
    query_type = Column(String(50))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index('idx_query_logs_user', 'user_name'),
        Index('idx_query_logs_warehouse', 'warehouse_name'),
        Index('idx_query_logs_start_time', 'start_time'),
        Index('idx_query_logs_team', 'team'),
    )

    def __repr__(self):
        return f"<QueryLog(query_id={self.query_id}, user='{self.user_name}', cost={self.estimated_cost})>"

    @property
    def duration_seconds(self) -> float:
        """Calculate query duration in seconds"""
        return self.execution_time_ms / 1000.0


class DailyCost(Base):
    """Model for aggregated daily costs"""
    __tablename__ = 'daily_costs'

    cost_id = Column(Integer, primary_key=True)
    date = Column(Date, nullable=False)
    platform = Column(String(50), nullable=False)
    cost_category = Column(String(100), nullable=False)
    warehouse_name = Column(String(255))
    user_name = Column(String(255))
    team = Column(String(255))
    project = Column(String(255))
    total_cost = Column(Numeric(12, 6), default=0)
    credits_used = Column(Numeric(10, 6), default=0)
    query_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('idx_daily_costs_date', 'date'),
        Index('idx_daily_costs_platform', 'platform'),
        Index('idx_daily_costs_team', 'team'),
    )

    def __repr__(self):
        return f"<DailyCost(date={self.date}, platform='{self.platform}', cost={self.total_cost})>"


class OptimizationRecommendation(Base):
    """Model for cost optimization recommendations"""
    __tablename__ = 'optimization_recommendations'

    recommendation_id = Column(Integer, primary_key=True)
    type = Column(String(100), nullable=False)
    target_object = Column(String(255), nullable=False)
    current_state = Column(Text)
    recommended_state = Column(Text)
    estimated_monthly_savings = Column(Numeric(10, 2), default=0)
    priority_score = Column(Integer, default=0)
    status = Column(String(50), default='pending')
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)
    implemented_at = Column(DateTime(timezone=True))
    implementation_notes = Column(Text)

    __table_args__ = (
        Index('idx_opt_rec_type', 'type'),
        Index('idx_opt_rec_status', 'status'),
        Index('idx_opt_rec_priority', 'priority_score'),
    )

    def __repr__(self):
        return f"<OptimizationRecommendation(type='{self.type}', status='{self.status}', savings={self.estimated_monthly_savings})>"


# Type definitions for clarity
PlatformType = str
QueryType = str
RecommendationStatus = str
RecommendationType = str
