import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import state_store as store

def blob(content):
    header = f'blob {len(content)}'.encode() + bytes(1)
    return {
        'content': base64.encodebytes(content).decode(),
        'encoding': 'base64',
        'sha': hashlib.sha1(header + content).hexdigest(),
    }


class DurableStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=str(Path(self.tmp.name)/'seen.json')
        self.p=patch.object(store,'PATH',self.path);self.p.start();self.addCleanup(self.p.stop)
        self.content=json.dumps({'version':2,'feeds':{}}).encode()

    def test_restore_validates_then_writes(self):
        with patch.object(store,'request',return_value=blob(self.content)):store.main('restore')
        self.assertEqual(Path(self.path).read_bytes(),self.content)

    def test_corrupt_restore_preserves_local(self):
        Path(self.path).write_bytes(self.content)
        with patch.object(store,'request',return_value=blob(b'{}')):
            with self.assertRaises(ValueError):store.main('restore')
        self.assertEqual(Path(self.path).read_bytes(),self.content)

    def test_unchanged_state_does_not_commit(self):
        Path(self.path).write_bytes(self.content)
        with patch.object(store,'request',return_value=blob(self.content)) as req:store.main('save')
        self.assertEqual(req.call_count,1)

    def test_large_blob_restores_without_inline_content(self):
        large = json.dumps({'version':2, 'feeds':{}, 'padding':'x'*(1024**2)}).encode()
        response = blob(large)
        meta = {'sha':response['sha'], 'encoding':'none', 'content':''}
        with patch.object(store,'request',side_effect=[meta,response]) as req:
            store.main('restore')
        self.assertEqual(req.call_args.args, ('/git/blobs/'+response['sha'],))
        self.assertEqual(Path(self.path).read_bytes(),large)

    def test_save_uses_pinned_blob_and_guarded_write(self):
        Path(self.path).write_bytes(self.content)
        remote = blob(b'{"version":2,"feeds":{"old":{}}}')
        meta = {'sha':remote['sha'], 'encoding':'none', 'content':''}
        with patch.object(store,'request',side_effect=[meta,remote,{},{}]) as req:
            store.main('save')
        self.assertEqual(req.call_args_list[1].args,('/git/blobs/'+remote['sha'],))
        _, method, payload = req.call_args.args
        self.assertEqual(method,'PUT')
        self.assertEqual(payload['sha'],remote['sha'])
        self.assertEqual(base64.b64decode(payload['content']),self.content)

    def test_checksum_mismatch_preserves_local(self):
        Path(self.path).write_bytes(self.content)
        invalid = {**blob(self.content), 'sha':'0'*40}
        with patch.object(store,'request',return_value=invalid):
            with self.assertRaisesRegex(ValueError,'checksum mismatch'):
                store.main('restore')
        self.assertEqual(Path(self.path).read_bytes(),self.content)
