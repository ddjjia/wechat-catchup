import sys, tempfile, json, io, urllib.error
from pathlib import Path
from email.message import Message
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import bridge

class Source:
    rows = []
    def resolve_group(self, group): return {'md5': 'room'}
    def messages(self, *args):
        for m in self.rows: yield bridge.legacy.message_key(m), m
    def get(self, *args, **kwargs): return {'contact': {'md5': 'room'}, 'messages': self.rows}
    token = 'fixture'

source = Source()
source.rows = [dict(serverId='1', createTime=1700000000, type='引用消息', content='',
                    name='回复者', contentData={'type':'quote','content':'真实回复',
                    'quotedContent':'原问题', 'quotedSender':'提问者'})]
with tempfile.TemporaryDirectory() as tmp:
    store = bridge.Store(Path(tmp)/'db', config={'groups':['测试群']})
    store.sync('测试群', source)
    job = store.prepare_summary('测试群')
    batch = store.read_batch(job['job_id'], 1)
    assert batch['messages'][0]['text'] == '真实回复\n[引用 提问者]\n原问题'
    ref = batch['messages'][0]['reference']
    store.save_batch(job['job_id'], 1, batch['batch_hash'], '纪要 ['+ref+']', [ref])
    store.commit_summary(job['job_id'])
    before = [tuple(x) for x in store.db.execute('SELECT * FROM cursors')]
    source.rows[0]['contentData']['content'] = '补充后的回复'
    store.sync('测试群', source)
    assert store.status('测试群')['pending_count'] == 1
    assert before == [tuple(x) for x in store.db.execute('SELECT * FROM cursors')]
    source.rows = [dict(serverId=str(i), createTime=1700000000+i, type='图片',
                       contentData={'type':'image'}, media={'url':'/api/v1/media/test'}) for i in range(2,10)]
    store.sync('测试群',source)
    store.cancel_summary(store.prepare_summary('测试群')['job_id'])
    job = store.prepare_summary('测试群')
    bridge.reader = lambda: source
    class Response(io.BytesIO):
        headers = Message()
        headers['Content-Type'] = 'image/png'
    class HTTP:
        fail = False
        def open(self, req, timeout):
            assert req.full_url.startswith('http://127.0.0.1:6131/api/v1/media/')
            if self.fail: raise urllib.error.HTTPError(req.full_url,500,'failed',{},None)
            return Response(b'fixture image bytes')
    source.http = HTTP()
    for item in job['batches']:
        batch = store.read_batch(job['job_id'],item['number'])
        assert len(batch.get('_images',[])) <= 3
        assert all(x['status']=='loaded' for x in batch.get('media_results',[]))
    source.http.fail = True
    batch = store.read_batch(job['job_id'],job['batches'][-1]['number'])
    assert not batch['_images']
    assert all(x['status']=='source_media_error' and x['http_status']==500 for x in batch['media_results'])
    assert before == [tuple(x) for x in store.db.execute('SELECT * FROM cursors')]
    source.rows[-1]['media']['url'] = 'https://example.com/forbidden'
    batch = store.read_batch(job['job_id'],job['batches'][-1]['number'])
    assert batch['media_results'][-1]['status']=='media_unavailable'
    store.close()
assert bridge.message_text({'content':'text'}) == 'text'
assert bridge.message_text({'contentData':{'type':'share','title':'标题','des':'描述','appname':'来源'}}) == '[链接标题] 标题\n[链接描述] 描述\n[来源] 来源'
print('PASS: quote attribution, link metadata, rich-text backfill, cursor retention, bounded image batches, media errors and URL isolation')
