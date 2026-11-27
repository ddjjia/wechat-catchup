import sys,tempfile,json,sqlite3,threading,time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import bridge
from mcp_server import call
class Source:
 def get(self,path,**kw):return {'chatrooms':[{'m_nsNickName':'测试群','m_nsUsrName':'id@chatroom','md5':'room'}]}
 def resolve_group(self,g):return self.get('')['chatrooms'][0]
 def messages(self,*a):yield 'one',{'createTime':1700000000,'content':'测试消息','name':'测试者'}
with tempfile.TemporaryDirectory() as tmp:
 bridge.CONFIG=Path(tmp)/'config.json';bridge.CONFIG.write_text(json.dumps({'groups':[],'sync_interval_seconds':300}))
 a=bridge.Store(Path(tmp)/'db');b=bridge.Store(Path(tmp)/'db');source=Source()
 assert a.list_groups(source=source)['groups'][0]['authorized']==False
 a.authorize_group('id@chatroom',source)
 assert b.sync('测试群',source)['cached_count']==1
 j=b.prepare_summary('测试群','init'); batch=b.read_batch(j['job_id'],1);ref=batch['messages'][0]['reference']
 before={t:a.db.execute('SELECT * FROM '+t).fetchall() for t in ['cached_messages','summary_jobs','cursors']}
 a.revoke_group('测试群')
 for f in [lambda:b.sync('测试群',source),lambda:b.status('测试群'),lambda:b.read_batch(j['job_id'],1),lambda:b.save_batch(j['job_id'],1,batch['batch_hash'],'['+ref+']',[ref]),lambda:b.commit_summary(j['job_id']),lambda:b.get_summary('测试群')]:
  try:f()
  except bridge.Error:pass
  else:raise AssertionError('revoked access allowed')
 assert before=={t:a.db.execute('SELECT * FROM '+t).fetchall() for t in before}
 a.authorize_group('id@chatroom',source)
 assert b.prepare_summary('测试群','init')['job_id']==j['job_id']
 b.save_batch(j['job_id'],1,batch['batch_hash'],'测试发言 ['+ref+']',[ref]);b.commit_summary(j['job_id'])
 assert b.prepare_summary('测试群','catchup')['count']==0
 before={t:a.db.execute('SELECT * FROM '+t).fetchall() for t in ['runs','batches','cursors']}
 a.revoke_group('测试群');a.revoke_group('测试群');a.authorize_group('id@chatroom',source)
 assert before=={t:a.db.execute('SELECT * FROM '+t).fetchall() for t in before}
 assert b.get_summary('测试群')['run']['count']==1
 for args in [{'offset':-1},{'limit':101},{'limit':True}]:
  try:call(a,{'name':'list_groups','arguments':args})
  except bridge.Error:pass
  else:raise AssertionError('invalid pagination accepted')
 print('PASS: dynamic authorization across live Stores; revoke blocks sync/read/staged jobs/commit; retention; reauthorize resumes init; commit/catchup; idempotency; pagination validation')
