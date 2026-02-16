# Cost Optimization Engine Architecture

## System Overview

The Cost Optimization Engine is a comprehensive solution for analyzing, monitoring, and optimizing Snowflake database costs through intelligent recommendations and automated policy enforcement.

```mermaid
graph TB
    subgraph Data Sources
        SF[Snowflake]
    end

    subgraph Collection Layer
        QC[Query Collector]
        WC[Warehouse Metering]
        TM[Table Metadata]
    end

    subgraph Analysis Layer
        QP[Query Parser]
        CA[Cost Analyzer]
        PA[Pattern Analyzer]
    end

    subgraph Recommendation Layer
        PR[Partitioning]
        CR[Clustering]
        WS[Warehouse Sizer]
        LR[Lifecycle]
        MVR[Materialized View]
    end

    subgraph Automation Layer
        PE[Policy Engine]
        LA[Lifecycle Automator]
    end

    subgraph API Layer
        API[FastAPI REST]
    end

    subgraph UI Layer
        Dashboard[React Dashboard]
    end

    SF --> QC
    SF --> WC
    SF --> TM

    QC --> QP
    WC --> CA
    TM --> PA

    QP --> PR
    QP --> CR
    QP --> WS
    QP --> LR
    QP --> MVR

    PR --> PE
    CR --> PE
    WS --> PE
    LR --> LA
    MVR --> PE

    PE --> API
    LA --> API

    API --> Dashboard
```

## Component Details

### Collection Layer

| Component | Description |
|-----------|-------------|
| `QueryCollector` | Collects query history from Snowflake's INFORMATION_SCHEMA |
| `WarehouseMetering` | Tracks warehouse credit consumption |
| `TableMetadata` | Retrieves table statistics and storage info |

### Analysis Layer

| Component | Description |
|-----------|-------------|
| `QueryParser` | Parses SQL, identifies anti-patterns |
| `CostAnalyzer` | Calculates costs, detects anomalies |
| `PatternAnalyzer` | Groups similar queries, identifies trends |

### Recommendation Layer

| Component | Description |
|-----------|-------------|
| `PartitioningRecommender` | Recommends table partitioning strategies |
| `ClusteringRecommender` | Suggests clustering keys |
| `WarehouseSizer` | Right-sizes warehouse resources |
| `LifecycleRecommender` | Identifies cold data for tiering |
| `MaterializedViewRecommender` | Finds opportunities for materialized views |

### Automation Layer

| Component | Description |
|-----------|-------------|
| `PolicyEngine` | Executes recommendations with approval workflow |
| `LifecycleAutomator` | Automates storage tiering based on policies |

## Data Flow

1. **Collection**: Data is collected from Snowflake using incremental queries
2. **Enrichment**: Query costs are calculated based on warehouse pricing
3. **Analysis**: Queries are parsed and analyzed for patterns
4. **Recommendation**: Specialized recommenders generate optimization suggestions
5. **Approval**: Policy engine evaluates and approves low-risk changes
6. **Execution**: Changes are applied (or scheduled for Airflow)
7. **Monitoring**: Results are tracked and reported via API/Dashboard
