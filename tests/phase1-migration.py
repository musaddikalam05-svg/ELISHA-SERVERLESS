"""Check Phase 1 ORM migration conversion without opening databases or running the CLI."""
import ast
from datetime import datetime, timezone
from pathlib import Path

root=Path(__file__).resolve().parents[1]
tree=ast.parse((root/'migrate_elisha_to_serverless.py').read_text())
function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='orm_time_fields')
namespace={'datetime':datetime,'timezone':timezone}
exec(compile(ast.Module(body=[function],type_ignores=[]),'orm_time_fields','exec'),namespace)
convert=namespace['orm_time_fields']
assert convert({})=={}
assert convert({'created_at':'2024-01-01 00:00:00','updated_at':'2024-01-01 00:00:00'})=={'createdAt':'2024-01-01 00:00:00','updatedAt':1704067200}
assert convert({'updated_at':'2024-01-01T05:30:00+05:30'})=={'updatedAt':1704067200}
assert convert({'updated_at':0})=={}
text=(root/'migrate_elisha_to_serverless.py').read_text()
assert '"ELISHA_OWNER_ID"' in text and '"ELISHA_OWNER_IDS"' in text
assert '"isApproved": bool(r.get("is_approved", 0))' in text
assert 'r["night_start_minute"] if r.get("night_start_minute") is not None else 1320' in text
print('PASS ORM source timestamps, Owner aliases, safe group approval and midnight-preserving model defaults')
