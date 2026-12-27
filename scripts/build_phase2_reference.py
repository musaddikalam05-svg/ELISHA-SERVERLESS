"""Read and inventory every Phase 2 source from the pinned main ref."""
import ast
import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path
from build_phase1_reference import ROOT, REF, show

EXPLICIT=['app/handlers/bot_access.py','app/services/premium_ui_engine_v102.py','app/services/settings_rbac_pro.py']
def audit():
    rows=json.loads((ROOT/'docs/30-phase-file-index.json').read_text())
    files=list(dict.fromkeys([r['python_file'] for r in rows if r['phase']==2]+EXPLICIT))
    records={}
    for name in files:
        data=subprocess.check_output(['git','show',REF+':'+name],cwd=ROOT)
        record={'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'lines':len(data.splitlines()),'functions':[],'calls':[],'keyboards':[],'commands':[],'callbacks':[],'message_calls':[],'rbac_calls':[]}
        if name.endswith('.py'):
            text=data.decode()
            tree=ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    record['functions'].append({'name':node.name,'line':node.lineno,'end':node.end_lineno,'signature':ast.unparse(node.args)})
                if isinstance(node,ast.Call):
                    call=ast.unparse(node)
                    item={'line':node.lineno,'end':node.end_lineno,'call':call}
                    record['calls'].append(item)
                    func=ast.unparse(node.func)
                    if 'CommandHandler' in func:record['commands'].append(item)
                    if 'CallbackQueryHandler' in func:record['callbacks'].append(item)
                    if 'InlineKeyboard' in func:record['keyboards'].append(item)
                    if any(t in func for t in ['send_message','reply_text','edit_text','edit_message','reply_photo','send_photo','reply_document','send_document']):record['message_calls'].append(item)
                    if any(t in func for t in ['owner','access','lock','role','admin','authorized']):record['rbac_calls'].append(item)
        elif name.endswith('.db'):
            path=Path('/tmp/elisha-phase2')/name
            con=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
            record['schema']=[dict(zip(['type','name','sql'],r)) for r in con.execute("SELECT type,name,sql FROM sqlite_master WHERE type IN ('table','index') AND name NOT LIKE 'sqlite_%'")]
            con.close()
        records[name]=record
    result={'reference':subprocess.check_output(['git','rev-parse',REF],cwd=ROOT,text=True).strip(),'files':records}
    (ROOT/'docs/phase2-reference.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print(len(records),'files;',sum(r['lines'] for r in records.values()),'source lines;',sum(len(r['keyboards']) for r in records.values()),'keyboard constructions')
if __name__=='__main__':audit()
