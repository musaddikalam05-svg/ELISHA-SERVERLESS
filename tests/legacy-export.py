import importlib.util
import json
import sqlite3
import tempfile
from pathlib import Path

spec=importlib.util.spec_from_file_location('legacy',Path(__file__).resolve().parents[1]/'sync_legacy_users_to_serverless.py')
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'legacy.db'
    con=sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE miniapp_users(user_id INTEGER, first_name TEXT, app_points INTEGER, streak_days INTEGER, updated_at TEXT);
    INSERT INTO miniapp_users VALUES(42,'Old User',99,7,'2024-01-01T10:00:00+05:30');
    CREATE TABLE saved_questions(user_id INTEGER,question_id INTEGER,created_at TEXT);
    INSERT INTO saved_questions VALUES(42,8,'2024-01-01T10:00:00+05:30');
    CREATE TABLE practice_sessions(id INTEGER,user_id INTEGER,title TEXT,total_questions INTEGER,correct_count INTEGER,question_ids_json TEXT,finished_at TEXT);
    INSERT INTO practice_sessions VALUES(1,42,'Saved quiz',2,1,'[8,9]','2024-01-01T10:00:00+05:30');
    CREATE TABLE user_answers(user_id INTEGER,question_id INTEGER,is_correct INTEGER,subject TEXT,answered_at TEXT);
    INSERT INTO user_answers VALUES(42,8,1,'Physics','2024-01-01T10:00:00+05:30');
    CREATE TABLE study_plans(user_id INTEGER,plan_json TEXT);
    INSERT INTO study_plans VALUES(42,'{"blocks":[{"title":"Revise"}]}');
    """)
    con.close()
    records=list(mod.export_db(path))
    assert len(records)==5
    profile=next(x['record'] for x in records if x['kind']=='profile')
    assert profile['updated_at']==1704083400
    assert profile['app_points']==99 and profile['streak_days']==7
    session=next(x['record'] for x in records if x['kind']=='session')
    assert session['session_id']=='legacy_42_1'
    assert json.loads(session['payload_json'])['question_ids']==[8,9]
    assert next(x['record'] for x in records if x['kind']=='plan')['value']['tasks'][0]['id']=='1'
    assert len(list(mod.batches(records)))==1
    assert sqlite3.connect(path).execute('SELECT app_points FROM miniapp_users').fetchone()[0]==99
print('PASS read-only Python SQLite export, source timestamps, profile/stats/saved/session/plan mapping and batches')
