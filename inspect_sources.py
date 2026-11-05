import hashlib
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pyarrow.parquet as pq

import config


def inspect_sources():
    external=config.ROOT/'external'
    sources=[
        ('stage1_osbap_0k_volume_2025','https://openbondassetpricing.com/wp-content/uploads/2025/12/stage1_osbap_0k_volume_2025.zip'),
        ('main_panel_2025','https://openbondassetpricing.com/wp-content/uploads/2026/01/osbap_main_data_2025_public_beta.zip'),
    ]
    records=[]
    for name,url in sources:
        path=external/f'{name}.parquet'
        digest=hashlib.sha256()
        with path.open('rb') as handle:
            for block in iter(lambda:handle.read(8*1024*1024),b''):
                digest.update(block)
        parquet=pq.ParquetFile(path)
        records.append(dict(url=url,file=str(path),bytes=path.stat().st_size,
            sha256=digest.hexdigest(),rows=parquet.metadata.num_rows,columns=parquet.schema_arrow.names))
    (external/'source_manifest.json').write_text(json.dumps(dict(
        inspected_at=datetime.now(ZoneInfo('America/New_York')).isoformat(),sources=records,
        vintage='2025 published beta archives; do not substitute current GitHub schema for actual file headers',
        restrictions='Monthly public ratings are IG/HY bands, not original agency ratings; proprietary gvkey/permco may be redacted'),indent=2))
    print([(record['file'],record['rows']) for record in records])


if __name__=='__main__':
    inspect_sources()
