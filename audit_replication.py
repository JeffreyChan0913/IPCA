"""Inspect existing checkpoints without rebuilding data or relabelling proxies."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb

import config
from features import CHARACTERISTICS


ALTERNATIVES = {
    'credit_excess_return': ['credit_excess_return_osbap', 'credit_excess_return_proxy'],
    'duration': ['duration_proxy'],
    'spread': ['spread_proxy'],
    'rating': ['rating_band_only', 'grade'],
    'book_leverage': ['book_leverage_no_minority_proxy'],
    'market_leverage': ['market_leverage_no_minority_proxy'],
    'distance_to_default': ['naive_distance_to_default_proxy'],
    'spread_to_d2d': ['spread_to_d2d_proxy'],
    'value_at_risk': ['value_at_risk_proxy'],
}


def inspect_panel(connection, path):
    columns = [row[0] for row in connection.execute(
        'DESCRIBE SELECT * FROM read_parquet(?)', [str(path)]).fetchall()]
    required = ['credit_excess_return'] + CHARACTERISTICS
    numeric = [name for name in required if name in columns]
    numeric += [name for names in ALTERNATIVES.values() for name in names
                if name in columns and name not in numeric and name != 'grade']
    numeric = list(dict.fromkeys(numeric))
    expressions = [f'count(*) FILTER (WHERE isfinite("{name}")) AS "{name}"'
                   for name in numeric]
    complete = ' AND '.join(f'isfinite("{name}")' if name in columns else 'false'
                            for name in CHARACTERISTICS)
    query = ('SELECT count(*) AS rows, min(date) AS first_month, max(date) AS last_month, '
             f'count(*) FILTER (WHERE {complete}) AS complete_characteristic_rows, '
             + ', '.join(expressions) + ' FROM read_parquet(?)')
    cursor = connection.execute(query, [str(path)])
    values = dict(zip([item[0] for item in cursor.description], cursor.fetchone()))
    result = {name: values.pop(name) for name in
              ['rows', 'first_month', 'last_month', 'complete_characteristic_rows']}
    result['first_month'] = str(result['first_month'])
    result['last_month'] = str(result['last_month'])
    result['finite_counts'] = values
    result['absent_columns'] = [name for name in required if name not in columns]
    result['entirely_missing_characteristics'] = [name for name in CHARACTERISTICS
                                                if values.get(name, 0) == 0]
    result['alternative_counts'] = {
        name: {alternative: values[alternative] for alternative in alternatives
               if alternative in values}
        for name, alternatives in ALTERNATIVES.items()}
    return result


def audit_project(root=config.ROOT):
    root = Path(root)
    with duckdb.connect() as connection:
        connection.execute("SET memory_limit='2GB'")
        connection.execute('SET threads=2')
        panels = {}
        for revision in ['osbap_stable', 'repair_v2']:
            path = root / 'data' / revision / 'characteristics_unlagged.parquet'
            panels[revision] = inspect_panel(connection, path) if path.exists() else {'status': 'absent'}
    statuses = {}
    for revision in ['paper', 'author_code']:
        path = root / 'results' / revision / 'run_status.json'
        saved = json.loads(path.read_text()) if path.exists() else {}
        statuses[revision] = {'status': saved.get('status', 'not_run'),
                              'canonical_input_present': (root / 'data' / 'paper_input.parquet').exists()}
    return {'audited_at_utc': datetime.now(timezone.utc).isoformat(),
            'scope': 'Existing files only; finite counts do not certify feature definitions',
            'panels': panels, 'strict_runs': statuses,
            'verified_benchmark_input_present': (root / 'data' / 'paper_factors.parquet').exists()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    text = json.dumps(audit_project(), indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + '\n')
    else:
        print(text)
