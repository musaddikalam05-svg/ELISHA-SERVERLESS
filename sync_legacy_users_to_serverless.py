#!/usr/bin/env python3
"""Read-only SQLite exporter and Owner-authenticated JSON importer. No third-party packages."""
import argparse
import datetime as dt
import json
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path

OWNER = 8949872235
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
PROFILE = 'user_id username first_name last_name daily_goal theme has_pass pass_expires_at is_locked app_points streak_days best_streak selected_avatar custom_display_name'.split()
BOT = 'id username first_name last_name points correct_count attempt_count'.split()

def stamp(value):
    if isinstance(value, (int, float)):
        return float(value) / (1000 if value > 10**12 else 1)
    if not value:
        return 0
    try:
        t = dt.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return (t if t.tzinfo else t.replace(tzinfo=IST)).timestamp()
    except ValueError:
        return 0

def rows(con, table):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return []
    return (dict(r) for r in con.execute('SELECT * FROM "' + table + '"'))

def decoded(value, default):
    if value in (None, ''):
        return default
    return json.loads(value) if isinstance(value, str) else value

def export_db(path, bot=False):
    con = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    skipped = 0
    with con:
        for r in rows(con, 'users' if bot else 'miniapp_users'):
            record = {k: r[k] for k in (BOT if bot else PROFILE) if k in r and r[k] is not None}
            record['updated_at'] = stamp(r.get('updated_at') or r.get('created_at'))
            if not record['updated_at']:
                skipped += 1
                continue
            yield {'kind': 'bot_user' if bot else 'profile', 'record': record}
        if bot:
            return
        for r in rows(con, 'saved_questions'):
            yield {'kind': 'saved', 'record': {'user_id': r['user_id'], 'question_id': r['question_id'], 'created_at': stamp(r.get('created_at'))}}
        for r in rows(con, 'practice_sessions'):
            value = dict(r)
            for old, new in [('question_ids_json','question_ids'),('answers_json','answers'),('subjects_json','subjects'),('chapters_json','chapters')]:
                value[new] = decoded(r.get(old), {} if new == 'answers' else [])
                value.pop(old, None)
            value['count'] = r.get('total_questions', 0)
            timestamp = stamp(r.get('finished_at') or r.get('started_at'))
            if not timestamp:
                skipped += 1
                continue
            yield {'kind': 'session', 'record': {'session_id': 'legacy_' + str(r['user_id']) + '_' + str(r['id']), 'user_id': r['user_id'], 'status': 'finished', 'payload_json': json.dumps(value, ensure_ascii=False), 'updated_at': timestamp}}
        stats = {}
        for r in rows(con, 'user_answers'):
            uid = int(r['user_id'])
            st = stats.setdefault(uid, {'total': 0, 'correct': 0, 'todayDay': '', 'todayCount': 0, 'bySubj': {}, 'mistakes': [], 'recent': []})
            correct = int(bool(r.get('is_correct')))
            st['total'] += 1
            st['correct'] += correct
            subject = st['bySubj'].setdefault(str(r.get('subject') or 'General'), {'tot': 0, 'cor': 0})
            subject['tot'] += 1
            subject['cor'] += correct
            date = str(r.get('answered_at') or r.get('created_at') or '')[:10]
            if date > st['todayDay']:
                st['todayDay'], st['todayCount'] = date, 1
            elif date == st['todayDay']:
                st['todayCount'] += 1
            qid = r.get('question_id')
            if qid and not correct and qid not in st['mistakes'] and len(st['mistakes']) < 100:
                st['mistakes'].append(qid)
        for uid, value in stats.items():
            yield {'kind': 'stats', 'record': {'user_id': uid, 'value': value}}
        for r in rows(con, 'study_plans'):
            plan = decoded(r['plan_json'], {})
            if isinstance(plan, list):
                plan = {'tasks': plan}
            plan['tasks'] = plan.get('tasks', plan.get('blocks', []))
            plan['tasks'] = [task if isinstance(task, dict) else {'title': str(task)} for task in plan['tasks']]
            for i, task in enumerate(plan['tasks']):
                task.setdefault('id', str(i + 1))
                task.setdefault('done', False)
            yield {'kind': 'plan', 'record': {'user_id': r['user_id'], 'value': plan}}
    con.close()
    if skipped:
        print(f'Skipped {skipped} records without trustworthy source timestamps.')

def batches(entries):
    current = []
    for entry in entries:
        candidate = current + [entry]
        size = len(json.dumps({'entries': candidate}, ensure_ascii=False).encode())
        if current and (len(candidate) > 50 or size > 55000):
            yield current
            current = []
        if len(json.dumps(entry, ensure_ascii=False).encode()) > 54000:
            raise ValueError('One legacy record exceeds the batch limit. Split or reduce that record before importing.')
        current.append(entry)
    if current:
        yield current

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--bot-db', type=Path)
    parser.add_argument('--init-data-file', type=Path, help='Fresh Telegram WebApp.initData for Owner 8949872235')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    entries = list(export_db(args.db.expanduser()))
    if args.bot_db:
        entries.extend(export_db(args.bot_db.expanduser(), bot=True))
    print('Records by kind', {k: sum(e['kind'] == k for e in entries) for k in sorted({e['kind'] for e in entries})})
    if args.dry_run:
        print('Dry run. No data sent.')
        return
    if not args.init_data_file:
        parser.error('--init-data-file is required unless --dry-run is used')
    init_data = args.init_data_file.expanduser().read_text().strip()
    from urllib.parse import parse_qs
    user = json.loads(parse_qs(init_data).get('user', ['{}'])[0])
    if user.get('id') != OWNER:
        parser.error('The initData file must belong to Owner 8949872235')
    applied = skipped = 0
    for batch in batches(entries):
        payload = json.dumps({'route': '/api/owner/import-legacy-users', 'method': 'POST', 'body': {'entries': batch}}).encode()
        req = urllib.request.Request('https://app8974448018.tgcloud.ai/api/api', data=payload,
                                     headers={'Content-Type': 'application/json', 'X-Telegram-Init-Data': init_data}, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                value = json.load(res)
        except urllib.error.HTTPError as exc:
            raise SystemExit(f'Import stopped with HTTP {exc.code}. Verify deployment and refresh Owner initData. Reruns preserve imported/newer records.') from None
        # Some platform transports wrap endpoint results.
        if isinstance(value.get('result'), dict):
            value = value['result']
        if value.get('ok') is not True:
            raise SystemExit('Import stopped: ' + str(value.get('error', 'Unexpected endpoint response')))
        applied += value['applied']
        skipped += value['skipped']
        print(f'Applied {applied}, preserved {skipped}')
if __name__ == '__main__':
    main()
