"""Compare the Node schema fixture with main's SQL snapshot without touching live data."""
import json
from pathlib import Path
from build_phase1_reference import ROOT

reference=json.loads((ROOT/'docs/phase1-reference.json').read_text())
actual={t['name']:t for t in json.loads(Path('/tmp/elisha-phase1-schema-info.json').read_text())}
def norm(value):
    return None if value is None else str(value).strip("'").upper()
drift=[]
for name,table in reference['tables'].items():
    columns={c['name']:c for c in actual[name]['columns']}
    for source in table['columns']:
        col=columns[source['name']]
        differences={}
        if source['notnull']!=col['notnull'] and not source['pk']:
            differences['not_null']=[source['notnull'],col['notnull']]
        if norm(source['default'])!=norm(col['dflt_value']):
            differences['snapshot_default']=[source['default'],col['dflt_value']]
        if bool(source['pk'])!=bool(col['pk']):
            differences['primary_key']=[source['pk'],col['pk']]
        if differences:
            model=reference['models'].get(name,{}).get('fields',{}).get(source['name'],{})
            drift.append({'table':name,'column':source['name'],'differences':differences,'model_default':model.get('kwargs',{}).get('default')})
(ROOT/'docs/phase1-schema-drift.json').write_text(json.dumps(drift,indent=2)+'\n')
print(len(drift),'SQL-snapshot differences, including tested ORM client defaults')
