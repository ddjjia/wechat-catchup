import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bridge import Store, Error

GROUP='周末徒步示例群'
class Source:
    rows=[]
    def resolve_group(self, group):
        return {'md5':'room','m_nsNickName':group}
    def messages(self, group, start,end):
        for item in sorted(self.rows,key=lambda x:(x['createTime'],x['serverId'])):
            yield 'server:'+item['serverId'], item

def msg(i,ts,text='测试文本'):
    return dict(serverId=str(i),createTime=ts,content=text,name='测试发言者',type='文本')
def save_all(store,job):
    for b in job['batches']:
        data=store.read_batch(job['job_id'],b['number'])
        ref=data['messages'][0]['reference']
        store.save_batch(job['job_id'],b['number'],data['batch_hash'],'发言者提出问题 ['+ref+']',[ref])

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'ledger.sqlite3'
    s=Store(path, config={'groups':[GROUP]})
    source=Source()
    source.rows=[msg(i,1700000000+i,'消息'*300) for i in range(1,80)]
    assert s.sync(GROUP,source)['cached_count']==79
    assert s.db.execute('SELECT count(*) FROM runs').fetchone()[0]==0
    assert s.db.execute('SELECT count(*) FROM cursors').fetchone()[0]==0
    job=s.prepare_summary(GROUP,'init')
    assert len(job['batches'])>1
    try: s.commit_summary(job['job_id'])
    except Error: pass
    else: assert False
    first=s.read_batch(job['job_id'],1)
    ref=first['messages'][0]['reference']
    try:s.save_batch(job['job_id'],1,first['batch_hash'],'bad',['fake'])
    except Error:pass
    else:assert False
    s.save_batch(job['job_id'],1,first['batch_hash'],'讨论 ['+ref+']',[ref])
    assert s.db.execute('SELECT count(*) FROM cursors').fetchone()[0]==0
    s.close()
    s=Store(path, config={'groups':[GROUP]})
    assert s.prepare_summary(GROUP,'init')['job_id']==job['job_id']
    source.rows += [msg(99,1600000000,'后来迁入的旧消息'),msg(100,1700000100)]
    s.sync(GROUP,source)
    save_all(s,job)
    done=s.commit_summary(job['job_id'])
    assert s.commit_summary(job['job_id'])==done
    assert s.status(GROUP)['pending_count']==2
    job2=s.prepare_summary(GROUP)
    save_all(s,job2);s.commit_summary(job2['job_id'])
    assert s.status(GROUP)['pending_count']==0
    assert s.prepare_summary(GROUP)['status']=='no_pending_messages'
    source.rows[0]['content']='更正后的消息'
    s.sync(GROUP,source)
    assert s.status(GROUP)['pending_count']==1
    job3=s.prepare_summary(GROUP)
    save_all(s,job3)
    source.rows[0]['content']='总结时再次更正'
    s.sync(GROUP,source)
    s.commit_summary(job3['job_id'])
    assert s.status(GROUP)['pending_count']==1
    before=s.db.execute('SELECT * FROM cursors').fetchall()
    s.unread(GROUP)
    assert s.db.execute('SELECT * FROM cursors').fetchall()==before
    s.cancel_summary(s.prepare_summary(GROUP)['job_id'])
    assert s.status(GROUP)['pending_count']==1
    try:s.sync('未授权群',source)
    except Error:pass
    else:assert False
    s.close()
    # Migration from legacy successful history preserves covered records.
    s=Store(Path(tmp)/'legacy.sqlite3', config={'groups':[GROUP]})
    with s.db:
        s.db.execute("INSERT INTO runs VALUES (1,'room',?,'init',1700000002,1700000001,1700000002,2)",(GROUP,))
    source.rows=[msg(1,1700000001),msg(2,1700000002),msg(0,1600000000)]
    assert s.sync(GROUP,source)['pending_count']==1
    s.close()
requests=[
 {'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-06-18'}},
 {'jsonrpc':'2.0','method':'notifications/initialized'},
 {'jsonrpc':'2.0','id':2,'method':'tools/list'},
 {'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'unread','arguments':{'group':GROUP}}},
 {'jsonrpc':'2.0','id':4,'method':'tools/call','params':{'name':'status','arguments':{'group':'forbidden'}}}
]
with tempfile.TemporaryDirectory() as tmp:
    service = Path(tmp)
    for name in ("wechat-catchup", "bridge.py", "reading.py", "mcp_server.py"):
        shutil.copy2(ROOT / name, service / name)
    (service / "config.json").write_text(json.dumps({"groups": [GROUP]}))
    result = subprocess.run(
        [sys.executable, "-B", str(service / "mcp_server.py")],
        input="\n".join(json.dumps(r) for r in requests) + "\n",
        text=True, capture_output=True, check=True,
    )
responses=[json.loads(line) for line in result.stdout.splitlines()]
assert len(responses)==4
assert {'list_groups','authorize_group','revoke_group'}.issubset({t['name'] for t in responses[1]['result']['tools']})
assert responses[2]['result']['structuredContent']['status']=='unsupported'
assert responses[3]['result']['isError']
print('PASS: sync isolation; multipart staging; failure leaves cursor; resume; idempotent commit; concurrent sync; backfilled history; changed messages; unread; allowlist; legacy migration; MCP initialize/list/call.')
