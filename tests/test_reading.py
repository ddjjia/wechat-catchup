import json
from pathlib import Path
import tempfile
import time
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bridge import Store, Error
from mcp_server import call, TOOLS, READING_URI

def check_errors(fn):
    try: fn()
    except Error: pass
    else: raise AssertionError('expected rejection')

with tempfile.TemporaryDirectory() as temp:
    path=Path(temp)/'test.sqlite3'
    groups={'groups':['A','B']}
    s=Store(path,groups)
    s.db.executemany('INSERT INTO cached_rooms VALUES(?,?,?,?,0)',[(g,g,int(time.time()),0) for g in groups['groups']])
    def add(k,t,text):
        m=dict(reference=k,type='普通文本',time='2026-10-01T00:00:00-07:00',sender='甲',timestamp=t,text=text,voice_transcript='')
        s.db.execute('INSERT OR REPLACE INTO cached_messages VALUES(?,?,?,?,?,NULL)',('A',k,text,t,json.dumps(m)))
    for i,k in enumerate('abcdef'):add(k,i,'一'*1100)
    s.db.commit()
    p=s.next_reading('A'); pid=p['page_id']; assert p['state']=='draft'
    check_errors(lambda:s.mark_reading_read(pid))
    t=[dict(title='主题',body='一份简短的讨论。',references=['a'])]
    check_errors(lambda:s.publish_reading(pid,t,'b'))
    for n in range(1,p['source_batches']+1):s.reading_sources(pid,n)
    check_errors(lambda:s.publish_reading(pid,[dict(t[0],body='X'*1200)],'b'))
    check_errors(lambda:s.publish_reading(pid,[dict(t[0],references=['c'])],'b'))
    got=s.publish_reading(pid,t,'b'); assert len(got['sources'])==1 and got['count']==2
    assert s.reading_status()['confirmed_count']==0
    s.close()
    s=Store(path,groups)
    assert s.next_reading()['page_id']==pid and s.show_reading(pid)==got
    add('x',0,'迟到的消息'); add('b',1,'修订后的文字'); s.db.commit()
    s.mark_reading_read(pid); s.mark_reading_read(pid)
    assert s.reading_status()['remaining']==6
    p2=s.next_reading(); assert p2['page_id']!=pid
    batch=s.reading_sources(p2['page_id'],1)['messages']
    assert [b['reference'] for b in batch][:2]==['x','b']
    s.mark_reading_read(pid); assert s.next_reading()['page_id']==p2['page_id']
    assert s.next_reading('B')['state']=='caught_up' and s.reading_status()['group']=='B'
    denied=Store(path,{'groups':['B']})
    for action in (lambda:denied.show_reading(pid),lambda:denied.mark_reading_read(pid),lambda:denied.next_reading('A')):
        check_errors(action)
    assert s.db.execute('SELECT count(*) FROM cursors').fetchone()[0]==0
    assert s.db.execute('SELECT count(*) FROM runs').fetchone()[0]==0
    assert all(x.get('_meta',{}).get('ui',{}).get('resourceUri')==READING_URI for x in TOOLS if x['name'] in ('publish_reading','show_reading'))
print('PASS: personal reading, partial coverage, persistence, late/changed messages, permissions, retries, format, isolation')
