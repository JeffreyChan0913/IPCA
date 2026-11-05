import inspect
import json

import config
from etl import materialize, parquet, signature


def reconcile_events(connection, paths):
    union=' UNION ALL '.join(f'SELECT * FROM {parquet(path)}' for path in paths)
    connection.execute(f'''CREATE OR REPLACE TEMP VIEW repair_tape AS
        SELECT DISTINCT * EXCLUDE(feed),
            hash(bond_id,execution_date,execution_time,sequence,status,asof_cd,
                 price,volume_text,original_sequence,original_report_date,
                 original_execution_date,original_execution_time,original_price,
                 original_volume_text,side,orig_side) AS event_id,
            CASE WHEN status IN ('T','M','G') THEN 'new'
                 WHEN status IN ('C','N','H') THEN 'cancel'
                 WHEN status IN ('W','O','I') THEN 'correct' ELSE 'unknown' END AS action
        FROM ({union})''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE repair_report_metadata AS
        SELECT event_id,max(report_date) AS canonical_report_date,
            count(DISTINCT report_date) AS report_versions
        FROM repair_tape WHERE action IN ('new','correct') GROUP BY event_id''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE repair_nodes AS
        SELECT DISTINCT tape.* EXCLUDE(report_date),metadata.canonical_report_date AS report_date,
            metadata.report_versions
        FROM repair_tape tape JOIN repair_report_metadata metadata USING(event_id)
        WHERE action IN ('new','correct')
          AND coalesce(asof_cd,'') NOT IN ('R','X','D') AND bond_id IS NOT NULL
          AND execution_date IS NOT NULL AND sequence IS NOT NULL''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE repair_mutations AS
        SELECT DISTINCT * EXCLUDE(report_date),max(report_date) OVER (PARTITION BY event_id) AS report_date FROM repair_tape
        WHERE action IN ('cancel','correct') OR asof_cd='R' ''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE repair_potential AS
        SELECT DISTINCT mutation.event_id AS mutation_id,node.event_id AS original_id,
            node.bond_id,node.execution_date
        FROM repair_mutations mutation JOIN repair_nodes node
          ON mutation.bond_id=node.bond_id AND mutation.original_sequence=node.sequence
        WHERE mutation.original_sequence IS NOT NULL AND mutation.event_id<>node.event_id
          AND CASE WHEN mutation.original_report_date IS NOT NULL AND node.report_date IS NOT NULL
              THEN mutation.original_report_date=node.report_date
              ELSE coalesce(mutation.original_execution_date,mutation.execution_date)=node.execution_date END
          AND (mutation.report_date IS NULL OR node.report_date IS NULL OR node.report_date<=mutation.report_date)
        UNION
        SELECT DISTINCT mutation.event_id,node.event_id,node.bond_id,node.execution_date
        FROM repair_mutations mutation JOIN repair_nodes node
          ON mutation.bond_id=node.bond_id
          AND coalesce(mutation.original_execution_date,mutation.execution_date)=node.execution_date
          AND coalesce(mutation.original_price,mutation.price)=node.price
          AND coalesce(mutation.original_volume_text,mutation.volume_text)=node.volume_text
        WHERE mutation.asof_cd='R' AND mutation.original_sequence IS NULL
          AND mutation.event_id<>node.event_id''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE repair_candidates AS
        SELECT DISTINCT potential.*
        FROM repair_potential potential JOIN repair_mutations mutation ON potential.mutation_id=mutation.event_id
          JOIN repair_nodes node ON potential.original_id=node.event_id
        WHERE (mutation.original_execution_date IS NULL OR mutation.original_execution_date=node.execution_date)
          AND (mutation.original_execution_time IS NULL OR mutation.original_execution_time=node.execution_time)
          AND (mutation.original_price IS NULL OR abs(mutation.original_price-node.price)<0.000001)
          AND (mutation.original_volume_text IS NULL OR mutation.original_volume_text=node.volume_text)
          AND (mutation.action<>'cancel' OR (
              abs(coalesce(mutation.original_price,mutation.price)-node.price)<0.000001
              AND coalesce(mutation.original_volume_text,mutation.volume_text)=node.volume_text
              AND coalesce(mutation.original_execution_time,mutation.execution_time)=node.execution_time))
          AND (mutation.asof_cd IS DISTINCT FROM 'R' OR (
              coalesce(mutation.original_execution_time,mutation.execution_time)=node.execution_time
              AND coalesce(mutation.orig_side,mutation.side) IS NOT DISTINCT FROM node.side))''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE repair_counts AS
        SELECT mutation.event_id,mutation.bond_id,mutation.execution_date,
            mutation.original_execution_date,mutation.status,mutation.asof_cd,
            count(DISTINCT candidates.original_id) AS matches
        FROM repair_mutations mutation LEFT JOIN repair_candidates candidates
          ON mutation.event_id=candidates.mutation_id GROUP BY ALL''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE repair_day_quarantine AS
        SELECT bond_id,execution_date FROM repair_counts WHERE matches<>1
        UNION SELECT bond_id,original_execution_date FROM repair_counts WHERE matches<>1
        UNION SELECT potential.bond_id,potential.execution_date FROM repair_potential potential
          JOIN repair_counts counts ON potential.mutation_id=counts.event_id WHERE counts.matches<>1
        UNION SELECT bond_id,execution_date FROM repair_tape
          WHERE action='unknown' OR asof_cd IN ('X','D')
        UNION SELECT bond_id,execution_date FROM repair_nodes WHERE report_versions>1''')
    connection.execute('''CREATE OR REPLACE TEMP TABLE repair_superseded AS
        SELECT DISTINCT original_id FROM repair_candidates candidates JOIN repair_counts counts
          ON candidates.mutation_id=counts.event_id WHERE counts.matches=1''')
    audit=connection.execute('''SELECT status,asof_cd,matches,count(*) AS events FROM repair_counts
          GROUP BY ALL ORDER BY events DESC''').fetchdf()
    audit.to_csv(config.RESULTS/'trace_matching_detail.csv',index=False)
    counts=dict(connection.execute('''SELECT 'input_rows',count(*) FROM repair_tape UNION ALL
        SELECT 'distinct_mutations',count(DISTINCT event_id) FROM repair_mutations UNION ALL
        SELECT 'resolved_mutations',count(*) FROM repair_counts WHERE matches=1 UNION ALL
        SELECT 'unmatched_mutations',count(*) FROM repair_counts WHERE matches=0 UNION ALL
        SELECT 'ambiguous_mutations',count(*) FROM repair_counts WHERE matches>1 UNION ALL
        SELECT 'quarantined_bond_days',count(*) FROM repair_day_quarantine WHERE execution_date IS NOT NULL UNION ALL
        SELECT 'superseded_event_ids',count(*) FROM repair_superseded''').fetchall())
    (config.RESULTS/'trace_cleaning_audit.json').write_text(json.dumps(counts,indent=2))
    for name,query in [
        ('trace_unresolved_mutations','SELECT * FROM repair_counts WHERE matches<>1'),
        ('trace_quarantined_days','SELECT * FROM repair_day_quarantine WHERE execution_date IS NOT NULL'),
        ('trace_resolved_pairs','SELECT candidates.* FROM repair_candidates candidates JOIN repair_counts counts ON candidates.mutation_id=counts.event_id WHERE counts.matches=1')]:
        materialize(connection,name,query,paths,inspect.getsource(reconcile_events))
    query='''SELECT DISTINCT node.* EXCLUDE(action)
        FROM repair_nodes node
        WHERE node.event_id NOT IN (SELECT original_id FROM repair_superseded)
          AND NOT EXISTS (SELECT 1 FROM repair_day_quarantine quarantine
              WHERE node.bond_id=quarantine.bond_id AND node.execution_date=quarantine.execution_date)
          AND (node.action='new' OR node.event_id IN (SELECT event_id FROM repair_counts WHERE matches=1))
          AND node.price>0 AND node.price<1000
          AND coalesce(node.spcl_trd_fl,'') NOT IN ('Y','S')
          AND coalesce(node.sale_cndtn_cd,'') IN ('','@')
          AND coalesce(node.sale_cndtn2_cd,'') IN ('','@')'''
    return materialize(connection,'trace_clean_event_scope',query,paths,inspect.getsource(reconcile_events))


def filter_branching_events(connection,base,pairs):
    query=f'''WITH RECURSIVE roots AS (
        SELECT original_id FROM {parquet(pairs)} GROUP BY original_id
            HAVING count(DISTINCT mutation_id)>1
        ), affected(event_id) AS (
        SELECT original_id FROM roots
        UNION SELECT pairs.mutation_id FROM {parquet(pairs)} pairs JOIN affected
            ON pairs.original_id=affected.event_id
        ) SELECT DISTINCT clean.bond_id,clean.execution_date
            FROM {parquet(base)} clean JOIN affected ON clean.event_id=affected.event_id
        UNION SELECT DISTINCT pairs.bond_id,pairs.execution_date
            FROM {parquet(pairs)} pairs JOIN affected ON pairs.original_id=affected.event_id'''
    days=materialize(connection,'trace_branch_quarantined_days',query,[base,pairs],inspect.getsource(filter_branching_events))
    output=materialize(connection,'trace_clean_event_scope_final',f'''SELECT * FROM {parquet(base)} clean
        WHERE NOT EXISTS (SELECT 1 FROM {parquet(days)} days
            WHERE clean.bond_id=days.bond_id AND clean.execution_date=days.execution_date)''',
        [base,days],inspect.getsource(filter_branching_events))
    audit=json.loads((config.RESULTS/'trace_cleaning_audit.json').read_text())
    audit['branch_quarantined_bond_days']=connection.execute(f'SELECT count(*) FROM {parquet(days)}').fetchone()[0]
    audit['final_trade_rows']=connection.execute(f'SELECT count(*) FROM {parquet(output)}').fetchone()[0]
    (config.RESULTS/'trace_cleaning_audit.json').write_text(json.dumps(audit,indent=2))
    return output


def clean_trace_event_scope(connection, paths):
    checkpoint=config.PROCESSED/'event_reconciliation.checkpoint.json'
    output=config.PROCESSED/'trace_clean_event_scope.parquet'
    digest=signature(paths,inspect.getsource(reconcile_events))
    if checkpoint.exists() and output.exists() and json.loads(checkpoint.read_text())['signature']==digest:
        print('Event-scope reconciliation: checkpoint reused',flush=True)
    else:
        output=reconcile_events(connection,paths)
        checkpoint.write_text(json.dumps(dict(signature=digest),indent=2))
    return filter_branching_events(connection,output,config.PROCESSED/'trace_resolved_pairs.parquet')
