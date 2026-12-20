import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lazy_server import Runtime, create_app, PORTS


def fake(name, pipe):
    pipe.send('test')
    while True:
        try:
            path, body, rebuild = pipe.recv()
        except EOFError:
            return
        pipe.send((str((os.getpid(), rebuild)).encode(), 200, 'text/plain'))


class Lifecycle(unittest.TestCase):
    def test_standby(self):
        for name in PORTS:
            rt = Runtime(name, 300, fake)
            client = create_app(rt).test_client()
            self.assertFalse(client.get('/health').json['data']['loaded'])
            self.assertEqual(client.get('/internal/metrics').status_code, 200)
            self.assertIsNone(rt.proc)

    def test_reuse_and_reload(self):
        rt = Runtime('reply', 300, fake)
        self.addCleanup(rt.stop)
        with ThreadPoolExecutor(4) as pool:
            replies = list(pool.map(lambda _: rt.call('/predict', b'{}')[0], range(4)))
        self.assertEqual(len(set(replies)), 1)
        old = rt.proc
        rt.expire()
        self.assertTrue(old.is_alive())
        rt.last -= 301
        rt.expire()
        self.assertFalse(old.is_alive())
        rt.call('/predict', b'{}')
        self.assertIsNot(old, rt.proc)

    def test_warm_reuses_worker_until_ten_minutes(self):
        rt = Runtime('reply', 600, fake)
        self.addCleanup(rt.stop)
        rt.warm()
        old = rt.proc
        rt.warm()
        rt.call('/predict', b'{}')
        self.assertIs(old, rt.proc)
        rt.last -= 590
        rt.expire()
        self.assertTrue(old.is_alive())
        rt.last -= 11
        rt.expire()
        self.assertFalse(old.is_alive())

    def test_index_is_deferred(self):
        rt = Runtime('search', 300, fake)
        self.addCleanup(rt.stop)
        with tempfile.TemporaryDirectory() as folder:
            rt.dirty = Path(folder) / 'dirty'
            client = create_app(rt).test_client()
            for _ in range(2):
                self.assertEqual(client.post('/index/reindex').status_code, 202)
            self.assertIsNone(rt.proc)
            self.assertIn(b'True', client.post('/search', json={}).data)
            self.assertIn(b'False', client.post('/search', json={}).data)


if __name__ == '__main__':
    unittest.main()
