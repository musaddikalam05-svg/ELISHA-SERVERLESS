"""Read main without checkout, inventory its complete tree and Phase 1 contracts."""
import ast
import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REF='origin/main'
def show(path):
    return subprocess.check_output(['git','show',REF+':'+path],cwd=ROOT).decode()
def tree(path=''):
    return subprocess.check_output(['git','ls-tree','-r','--name-only',REF]+([path] if path else []),cwd=ROOT,text=True).splitlines()
def phase1(path):
    return path in ['app.py','bot.py','CLAUDE.md','app/config/owners.py','app/config/settings.py','app/db/base.py','app/db/session.py','app/db/quiz_bot_schema.json','app/db/shared_qb_schema.json'] or path.startswith(('app/models/','app/repositories/'))
def audit():
    files=tree()
    facts={}
    models={}
    for f in files:
        if not phase1(f):continue
        s=show(f)
        info={'sha256':hashlib.sha256(s.encode()).hexdigest(),'lines':len(s.splitlines()),'commands':[],'callbacks':[],'functions':[],'keyboards':[],'message_calls':[],'rbac_calls':[],'side_effects':[],'calls':[]}
        if f.endswith('.py'):
            t=ast.parse(s)
            for node in ast.walk(t):
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    info['functions'].append({'name':node.name,'line':node.lineno,'end':node.end_lineno,'signature':ast.unparse(node.args)})
                if isinstance(node,ast.Call):
                    name=ast.unparse(node.func)
                    item={'line':node.lineno,'end':node.end_lineno,'call':ast.unparse(node)}
                    info['calls'].append(item)
                    if name.endswith(('InlineKeyboardButton','InlineKeyboardMarkup')):info['keyboards'].append(item)
                    if any(x in name for x in ['send_message','reply_text','edit_text','edit_message','reply_document','send_document']):info['message_calls'].append(item)
                    if any(x in name for x in ['owner','authorized','privileged','get_chat_member']):info['rbac_calls'].append(item)
                    if any(x in name for x in ['execute','flush','delete','insert','send_','reply_','create_task','run_polling','run_elisha','start_','register_','os.kill','run_path']):info['side_effects'].append(item)
                    if 'CommandHandler' in name or 'CallbackQueryHandler' in name:
                        info['callbacks' if 'Callback' in name else 'commands'].append({'line':node.lineno,'call':ast.unparse(node)})
            for cls in [n for n in ast.walk(t) if isinstance(n,ast.ClassDef)]:
                tab=next((n.value.value for n in cls.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='__tablename__' for x in n.targets)),None)
                if not tab:continue
                fields={}
                for n in cls.body:
                    if isinstance(n,ast.AnnAssign) and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=='mapped_column':
                        fields[n.target.id]={'declaration':ast.unparse(n.value),'annotation':ast.unparse(n.annotation),'line':n.lineno,
                          'kwargs':{kw.arg:ast.unparse(kw.value) for kw in n.value.keywords},
                          'args':[ast.unparse(a) for a in n.value.args]}
                models[tab]={'file':f,'class':cls.name,'fields':fields}
        facts[f]=info
    conn=sqlite3.connect(':memory:')
    tables={}
    for source in ['app/db/quiz_bot_schema.json','app/db/shared_qb_schema.json']:
        for item in json.loads(show(source)):
            if item['type']!='table' or item['name'].startswith('sqlite_'):continue
            conn.execute(item['sql'])
            name=item['name']
            cols=[dict(zip(['cid','name','type','notnull','default','pk'],r)) for r in conn.execute('PRAGMA table_info("'+name+'")')]
            indexes=[]
            for idx in conn.execute('PRAGMA index_list("'+name+'")').fetchall():
                indexes.append({'name':idx[1],'unique':bool(idx[2]),'columns':[x[2] for x in conn.execute('PRAGMA index_info("'+idx[1]+'")')]})
            tables[name]={'source':source,'ddl':item['sql'],'columns':cols,'indexes':indexes}
    for source in ['app/db/quiz_bot_schema.json','app/db/shared_qb_schema.json']:
        for item in json.loads(show(source)):
            if item['type']=='index' and item.get('sql'):
                conn.execute(item['sql'])
    for name,table in tables.items():
        table['indexes']=[]
        for idx in conn.execute('PRAGMA index_list("'+name+'")').fetchall():
            table['indexes'].append({'name':idx[1],'unique':bool(idx[2]),'columns':[x[2] for x in conn.execute('PRAGMA index_info("'+idx[1]+'")')]})
    result={'reference':subprocess.check_output(['git','rev-parse',REF],cwd=ROOT,text=True).strip(),'files':facts,'models':models,'tables':tables}
    (ROOT/'docs/phase1-reference.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

if __name__=='__main__':
    r=audit()
    print('Phase 1 files',len(r['files']),'model tables',len(r['models']),'snapshot tables',len(r['tables']))
    print('Source lines',sum(f['lines'] for f in r['files'].values()))
