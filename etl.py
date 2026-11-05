import hashlib
import json
import time
import inspect
from pathlib import Path

from core import connect, inventory, literal
import config


def open_database():
    config.PROCESSED.mkdir(exist_ok=True)
    config.RESULTS.mkdir(exist_ok=True)
    connection = connect(config.PROCESSED / 'pipeline.duckdb', config.MEMORY, config.THREADS)
    connection.execute('SET enable_progress_bar = false')
    connection.execute('SET temp_directory = ?', [str(config.PROCESSED / 'spill')])
    return connection


def source(filename):
    path = config.RAW / filename
    if not path.is_file():
        raise FileNotFoundError(path)
    return f'read_csv({literal(path)}, all_varchar=true, header=true)'


def signature(paths, version):
    parts = [(str(path), Path(path).stat().st_size, Path(path).stat().st_mtime_ns) for path in paths]
    return hashlib.sha256(json.dumps([parts, version], sort_keys=True).encode()).hexdigest()


def materialize(connection, name, query, dependencies, version='1', directory=None):
    directory=config.PROCESSED if directory is None else Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    output = directory / f'{name}.parquet'
    checkpoint = directory / f'{name}.checkpoint.json'
    digest = signature(dependencies, version + query)
    if output.exists() and checkpoint.exists() and json.loads(checkpoint.read_text())['signature'] == digest:
        print(f'{name}: checkpoint reused', flush=True)
        return output
    started = time.monotonic()
    temporary = output.with_suffix('.partial.parquet')
    connection.execute(f'COPY ({query}) TO {literal(temporary)} (FORMAT PARQUET, COMPRESSION ZSTD)')
    temporary.replace(output)
    metadata = dict(signature=digest, seconds=time.monotonic() - started,
                    rows=connection.execute(f'SELECT count(*) FROM read_parquet({literal(output)})').fetchone()[0])
    temporary_checkpoint = checkpoint.with_suffix('.partial')
    temporary_checkpoint.write_text(json.dumps(metadata, indent=2))
    temporary_checkpoint.replace(checkpoint)
    print(f'{name}: {metadata}', flush=True)
    return output


def parquet(path):
    return f'read_parquet({literal(path)})'


def trace_ingest(connection):
    files = ['trace_btds.csv', 'trace_btds_144a_trades_2003_2020.csv']
    paths = []
    for filename in files:
        header = inventory(config.RAW)['files']
        columns = next(record['columns'] for record in header if Path(record['path']).name == filename)
        original_date = 'try_cast(orig_dis_dt AS DATE)' if 'orig_dis_dt' in columns else 'NULL::DATE'
        query = f'''SELECT DISTINCT
            {literal(filename)} AS feed, cusip_id AS bond_id,
            try_cast(trd_exctn_dt AS DATE) AS execution_date,
            try_cast(trans_dt AS DATE) AS report_date,
            try_cast(trd_exctn_tm AS TIME) AS execution_time,
            msg_seq_nb AS sequence, trc_st AS status, asof_cd,
            try_cast(rptd_pr AS DOUBLE) AS price,
            ascii_rptd_vol_tx AS volume_text,
            try_cast(ascii_rptd_vol_tx AS DOUBLE) AS uncapped_volume,
            try_cast(yld_pt AS DOUBLE) * CASE WHEN yld_sign_cd='-' THEN -1 ELSE 1 END / 100 AS yield,
            orig_msg_seq_nb AS original_sequence, {original_date} AS original_report_date,
            try_cast(orig_trd_exctn_dt AS DATE) AS original_execution_date,
            try_cast(orig_trd_exctn_tm AS TIME) AS original_execution_time,
            try_cast(orig_rptd_pr AS DOUBLE) AS original_price,
            orig_ascii_rptd_vol_tx AS original_volume_text,
            spcl_trd_fl, sale_cndtn_cd, sale_cndtn2_cd,
            diss_rptg_side_cd AS side, orig_side,
            sub_prd_type, bond_sym_id
            FROM {source(filename)}'''
        paths.append(materialize(connection, Path(filename).stem + '_events', query,
                                 [config.RAW / filename], version='btds_projection_v1',directory=config.ROOT/'data'))
    return paths


def _reconcile_trace(connection, paths):
    union = ' UNION ALL '.join(f'SELECT * FROM {parquet(path)}' for path in paths)
    connection.execute(f'''CREATE OR REPLACE TEMP VIEW tape AS
        SELECT *, hash(bond_id, execution_date, report_date, execution_time,
                       sequence, status, asof_cd, price, volume_text, original_sequence,
                       original_report_date, original_execution_date, original_price) AS event_id,
        CASE WHEN status IN ('T','C','W') THEN 'legacy'
             WHEN status IN ('M','N','O') THEN 'btds' ELSE '144a' END AS channel
        FROM ({union})''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE mutations AS
        SELECT * FROM tape WHERE status IN ('C','W','N','O','H','I') OR asof_cd='R' ''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE candidate_pairs AS
        SELECT mutation.event_id AS mutation_id, original.event_id AS original_id,
               mutation.bond_id
        FROM mutations mutation JOIN tape original
          ON mutation.bond_id=original.bond_id AND mutation.channel=original.channel
          AND mutation.original_sequence=original.sequence
        WHERE mutation.original_sequence IS NOT NULL
          AND (mutation.original_report_date IS NOT NULL
               OR mutation.original_execution_date IS NOT NULL
               OR (mutation.asof_cd IS NULL AND original.asof_cd IS NULL
                   AND mutation.execution_date=original.execution_date))
          AND (mutation.original_report_date IS NULL OR original.report_date IS NULL
               OR mutation.original_report_date=original.report_date)
          AND original.status IN ('T','W','M','O','G','I')
          AND coalesce(original.asof_cd,'') <> 'R'
          AND original.event_id <> mutation.event_id
          AND (mutation.original_execution_date IS NULL OR mutation.original_execution_date=original.execution_date)
          AND (mutation.original_execution_time IS NULL OR mutation.original_execution_time=original.execution_time)
          AND (mutation.original_price IS NULL OR mutation.original_price=original.price)
          AND (mutation.original_volume_text IS NULL OR mutation.original_volume_text=original.volume_text)
        UNION
        SELECT mutation.event_id,original.event_id,mutation.bond_id
        FROM mutations mutation JOIN tape original
          ON mutation.bond_id=original.bond_id AND mutation.channel=original.channel
          AND mutation.execution_date=original.execution_date
          AND mutation.execution_time=original.execution_time
          AND mutation.price=original.price AND mutation.volume_text=original.volume_text
        WHERE mutation.asof_cd='R' AND mutation.original_sequence IS NULL
          AND mutation.side IS NOT DISTINCT FROM original.side
          AND original.status IN ('T','W','M','O','G','I')
          AND coalesce(original.asof_cd,'') <> 'R'
          AND original.event_id <> mutation.event_id''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE matches AS
        SELECT DISTINCT * FROM candidate_pairs''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE match_counts AS
        SELECT mutation.event_id, mutation.bond_id, count(DISTINCT matches.original_id) AS matches
        FROM mutations mutation LEFT JOIN matches ON mutation.event_id=matches.mutation_id
        GROUP BY ALL''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE quarantined_bonds AS
        SELECT DISTINCT bond_id FROM match_counts WHERE matches<>1
        UNION SELECT DISTINCT bond_id FROM tape
          WHERE status IS NULL OR status NOT IN ('T','C','W','M','N','O','G','H','I')
          OR execution_date IS NULL OR sequence IS NULL
          OR (asof_cd IS NOT NULL AND asof_cd NOT IN ('A','R','D','X'))
        UNION SELECT DISTINCT bond_id FROM tape WHERE asof_cd='X'
        UNION SELECT DISTINCT tape.bond_id FROM tape JOIN matches ON tape.event_id=matches.original_id
            JOIN mutations ON matches.mutation_id=mutations.event_id
            WHERE tape.report_date > mutations.report_date''')
    audit = connection.execute('SELECT status, asof_cd, count(*) AS rows FROM tape GROUP BY ALL ORDER BY rows DESC').fetchdf()
    audit.to_csv(config.RESULTS / 'trace_status_audit.csv', index=False)
    counts = dict(connection.execute('''SELECT 'events', count(*) FROM tape UNION ALL
        SELECT 'mutations', count(*) FROM mutations UNION ALL
        SELECT 'unresolved_mutations', count(*) FROM match_counts WHERE matches<>1 UNION ALL
        SELECT 'quarantined_bonds', count(*) FROM quarantined_bonds''').fetchall())
    (config.RESULTS / 'trace_cleaning_audit.json').write_text(json.dumps(counts, indent=2))
    query = '''SELECT DISTINCT bond_id, execution_date, execution_time, price, yield,
                    volume_text, uncapped_volume, side, sub_prd_type
        FROM tape WHERE status IN ('T','W','M','O','G','I')
          AND coalesce(asof_cd,'') NOT IN ('R','X')
          AND bond_id IS NOT NULL AND price>0 AND price<1000
          AND coalesce(spcl_trd_fl,'') NOT IN ('Y','S')
          AND coalesce(sale_cndtn_cd,'') IN ('','@')
          AND coalesce(sale_cndtn2_cd,'') IN ('','@')
          AND event_id NOT IN (SELECT original_id FROM matches)
          AND bond_id NOT IN (SELECT bond_id FROM quarantined_bonds WHERE bond_id IS NOT NULL)
          AND (status NOT IN ('W','O','I') OR event_id IN
               (SELECT event_id FROM match_counts WHERE matches=1))'''
    return materialize(connection, 'trace_clean_resolved_subset', query, paths, inspect.getsource(_reconcile_trace))


def clean_trace(connection, paths):
    output=config.PROCESSED/'trace_clean_resolved_subset.parquet'
    checkpoint=config.PROCESSED/'trace_reconciliation.checkpoint.json'
    digest=signature(paths,inspect.getsource(_reconcile_trace))
    if output.exists() and checkpoint.exists() and json.loads(checkpoint.read_text())['signature']==digest:
        print('TRACE reconciliation: checkpoint reused',flush=True)
        return output
    output=_reconcile_trace(connection,paths)
    temporary=checkpoint.with_suffix('.partial')
    temporary.write_text(json.dumps(dict(signature=digest),indent=2))
    temporary.replace(checkpoint)
    return output


def bond_months(connection, path):
    query = f'''WITH daily AS (
        SELECT bond_id, execution_date, avg(price) AS clean_price,
            median(yield) AS yield, count(*) AS trade_count,
            sum(uncapped_volume) AS observed_uncapped_volume,
            count(*) FILTER (WHERE uncapped_volume IS NULL) AS capped_or_missing_trades
        FROM {parquet(path)} GROUP BY ALL
        ), monthly AS (
        SELECT *, last_day(execution_date) AS date,
            row_number() OVER (PARTITION BY bond_id,last_day(execution_date) ORDER BY execution_date DESC) AS recency
        FROM daily
        ) SELECT * EXCLUDE(recency) FROM monthly WHERE recency=1
        AND date_diff('day', execution_date, date)<=7
        AND date BETWEEN DATE '{config.START}' AND DATE '{config.END}' '''
    return materialize(connection, 'bond_month_prices', query, [path])
