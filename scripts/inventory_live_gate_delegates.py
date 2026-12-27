"""Inventory actual awaited router delegates. Presence is not audit completion."""
import re
from pathlib import Path
root=Path(__file__).resolve().parents[1]
rows=[]
for path in ['tgcloud/handlers/message.js','tgcloud/handlers/callback_query.js']:
 text=(root/path).read_text()
 imports={}
 for m in re.finditer(r"import\s*\{([^}]+)\}\s*from\s*['\"]([^'\"]+)['\"]",text,re.S):
  for name in m[1].split(','):
   name=name.strip()
   if name:imports[name]=m[2]
 for m in re.finditer(r'await\s+((?:tryConsume|handle)[A-Za-z0-9_]+)\s*\(',text):
  rows.append((path,text[:m.start()].count('\n')+1,m[1],imports.get(m[1],'local/unresolved')))
lines=['# Live router delegate inventory','','Every awaited handle*/tryConsume* call in both root routers is listed. This is a call-site inventory, not proof of Settings classification or complete gate parity. Non-Settings delegates are included to avoid hidden exclusions. All rows require semantic review unless separately documented.','','| Router | Line | Delegate | Import | Gate audit |','|---|---:|---|---|---|']
for path,line,name,imp in rows:lines.append(f'| `{path}` | {line} | `{name}` | `{imp}` | TODO |')
(root/'docs/live-gate-delegates.md').write_text('\n'.join(lines)+'\n')
print(len(rows),'live delegate call sites indexed')
