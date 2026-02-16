#!/usr/bin/env python3
"""
Demo script that loads demo data, runs analysis, and shows recommendations
"""
import json
import sys
import os
from datetime import datetime
from typing import Dict, Any, List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../..'))


def load_demo_data() -> Dict[str, Any]:
    """Load demo data from JSON files"""
    demo_dir = os.path.dirname(__file__)

    with open(os.path.join(demo_dir, 'query_logs.json')) as f:
        queries = json.load(f)

    with open(os.path.join(demo_dir, 'table_metadata.json')) as f:
        tables = json.load(f)

    with open(os.path.join(demo_dir, 'daily_costs.json')) as f:
        daily_costs = json.load(f)

    with open(os.path.join(demo_dir, 'optimization_recommendations.json')) as f:
        recommendations = json.load(f)

    return {
        'query_logs': queries,
        'table_metadata': tables,
        'daily_costs': daily_costs,
        'optimization_recommendations': recommendations
    }


def calculate_metrics(data: Dict[str, Any]) -> Dict[str, Any]:
    """Calculate cost metrics from demo data"""
    queries = data['query_logs']
    tables = data['table_metadata']

    total_cost = sum(q.get('estimated_cost', 0) for q in queries)
    total_queries = len(queries)

    # Cost by warehouse
    by_warehouse = {}
    for q in queries:
        wh = q.get('warehouse_name', 'UNKNOWN')
        by_warehouse[wh] = by_warehouse.get(wh, 0) + q.get('estimated_cost', 0)

    # Cost by user
    by_user = {}
    for q in queries:
        user = q.get('user_name', 'UNKNOWN')
        by_user[user] = by_user.get(user, 0) + q.get('estimated_cost', 0)

    # Cost by team
    by_team = {}
    for q in queries:
        team = q.get('team', 'UNKNOWN')
        by_team[team] = by_team.get(team, 0) + q.get('estimated_cost', 0)

    # Cold tables
    from datetime import datetime, timedelta
    now = datetime(2024, 1, 31)
    cold_tables = []
    for t in tables:
        last_accessed = datetime.fromisoformat(t['last_accessed'])
        days_since = (now - last_accessed).days
        if days_since > 90:
            cold_tables.append({
                'table': f"{t['schema_name']}.{t['table_name']}",
                'days_since_access': days_since,
                'size_gb': t['size_gb']
            })

    return {
        'total_cost': total_cost,
        'total_queries': total_queries,
        'avg_cost_per_query': total_cost / total_queries if total_queries > 0 else 0,
        'cost_by_warehouse': by_warehouse,
        'cost_by_user': by_user,
        'cost_by_team': by_team,
        'cold_tables': cold_tables,
    }


def run_analysis(data: Dict[str, Any]) -> Dict[str, Any]:
    """Run analysis on demo data"""
    from src.analyzers.cost_analyzer import CostAnalyzer
    from src.analyzers.pattern_analyzer import PatternAnalyzer

    analyzer = CostAnalyzer()
    pattern = PatternAnalyzer()

    queries = data['query_logs']
    tables = data['table_metadata']

    # Analyze costs
    cost_metrics = analyzer.analyze_costs(queries)

    # Get pattern summary
    pattern_summary = pattern.get_summary_report(queries)

    # Find expensive queries
    expensive = sorted(queries, key=lambda q: q.get('estimated_cost', 0), reverse=True)[:20]

    # Find frequent queries
    query_counts = {}
    for q in queries:
        text = q['query_text'][:100]  # Normalize
        query_counts[text] = query_counts.get(text, 0) + 1

    frequent = sorted(query_counts.items(), key=lambda x: x[1], reverse=True)[:20]

    return {
        'cost_metrics': cost_metrics,
        'pattern_summary': pattern_summary,
        'expensive_queries': expensive,
        'frequent_queries': frequent,
    }


def print_header(title: str):
    """Print formatted header"""
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def print_cost_summary(metrics: Dict[str, Any]):
    """Print cost summary"""
    print(f"\nTotal Monthly Cost: ${metrics['total_cost']:,.2f}")
    print(f"Total Queries: {metrics['total_queries']:,}")
    print(f"Avg Cost/Query: ${metrics['avg_cost_per_query']:.4f}")

    print("\nCost by Warehouse:")
    for wh, cost in sorted(metrics['cost_by_warehouse'].items(), key=lambda x: x[1], reverse=True):
        print(f"  {wh}: ${cost:,.2f}")

    print("\nCost by Team:")
    for team, cost in sorted(metrics['cost_by_team'].items(), key=lambda x: x[1], reverse=True):
        print(f"  {team}: ${cost:,.2f}")


def print_recommendations(recommendations: List[Dict]):
    """Print optimization recommendations"""
    print("\nOptimization Recommendations:")
    print("-" * 60)

    total_savings = 0
    for i, rec in enumerate(recommendations, 1):
        print(f"\n{i}. {rec['type'].upper()}: {rec.get('table_name', 'N/A')}")
        print(f"   Current: {rec.get('current_state', 'N/A')}")
        print(f"   Estimated Savings: ${rec.get('estimated_monthly_savings', 0):,.2f}/month")
        print(f"   Priority: {rec.get('priority_score', 0)}")
        print(f"   Risk: {rec.get('risk', 'unknown')}")
        print(f"   Effort: {rec.get('effort', 'unknown')}")
        total_savings += rec.get('estimated_monthly_savings', 0)

    print(f"\n{'=' * 60}")
    print(f"TOTAL POTENTIAL SAVINGS: ${total_savings:,.2f}/month")
    print(f"{'=' * 60}")


def print_before_after(recommendations: List[Dict], metrics: Dict[str, Any]):
    """Print before/after comparison"""
    print_header("BEFORE/AFTER COMPARISON")

    total_current = metrics['total_cost']
    total_savings = sum(r.get('estimated_monthly_savings', 0) for r in recommendations)
    total_after = total_current - total_savings

    print(f"""
┌─────────────────────────────────────────────────────────┐
│  Metric              │  Before       │  After         │
├─────────────────────────────────────────────────────────┤
│  Monthly Cost         │  ${total_current:>10,.2f}  │  ${total_after:>10,.2f}  │
│  Annual Cost          │  ${total_current*12:>10,.2f}  │  ${total_after*12:>10,.2f}  │
│  Cost Reduction       │       -       │  {(total_savings/total_current)*100:>8.1f}%  │
└─────────────────────────────────────────────────────────┘
    """)


def print_cold_tables(cold_tables: List[Dict]):
    """Print cold table analysis"""
    print_header("COLD TABLES (Not accessed in 90+ days)")

    total_size = sum(t['size_gb'] for t in cold_tables)
    print(f"\nFound {len(cold_tables)} cold tables ({total_size:.1f} GB total):")

    for t in sorted(cold_tables, key=lambda x: x['days_since_access'], reverse=True):
        print(f"  - {t['table']}: {t['days_since_access']} days, {t['size_gb']:.1f} GB")


def main():
    """Main demo execution"""
    print("\n" + "=" * 60)
    print("  COST OPTIMIZATION ENGINE - DEMO")
    print("=" * 60)
    print("\nLoading demo data...")

    data = load_demo_data()
    print(f"  Loaded {len(data['query_logs'])} queries")
    print(f"  Loaded {len(data['table_metadata'])} tables")
    print(f"  Loaded {len(data['optimization_recommendations'])} recommendations")

    # Calculate metrics
    print("\nCalculating metrics...")
    metrics = calculate_metrics(data)

    # Run analysis
    print("\nRunning analysis...")
    analysis = run_analysis(data)

    # Print results
    print_cost_summary(metrics)
    print_cold_tables(metrics['cold_tables'])
    print_recommendations(data['optimization_recommendations'])
    print_before_after(data['optimization_recommendations'], metrics)

    print("\n" + "=" * 60)
    print("  DEMO COMPLETE")
    print("=" * 60 + "\n")


if __name__ == '__main__':
    main()
