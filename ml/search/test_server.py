"""Search 服务调度回归；不加载模型、不连接数据库。"""
import unittest
from unittest.mock import patch

import server
from search_engine import SearchEngine


class ReindexSchedulingTests(unittest.TestCase):
    def setUp(self):
        server._reindex_requested = False
        server._reindex_running = False
        server._reindex_error = None
        self.client = server.app.test_client()

    def test_pair(self):
        import numpy as np
        with patch.object(server.engine, '_encode',return_value=np.array([[1.,0.],[.6,.8]])):
            self.assertEqual(self.client.post('/search/pair',json={'texts':['a']}).status_code,400)
            response=self.client.post('/search/pair',json={'texts':['a','b']})
            self.assertAlmostEqual(response.json['data']['similarity'],.6)

    def test_requests_are_coalesced(self):
        with patch.object(server.threading, "Thread") as thread:
            first = self.client.post("/index/reindex")
            second = self.client.post("/index/reindex")
        self.assertEqual(first.status_code, 202)
        self.assertEqual(first.json["data"]["state"], "scheduled")
        self.assertEqual(second.status_code, 202)
        self.assertEqual(second.json["data"]["state"], "coalesced")
        thread.assert_called_once()

    def test_worker_builds_once_for_pending_batch(self):
        server._reindex_requested = True
        server._reindex_running = True
        with patch.object(server.time, "sleep"), \
             patch.object(server.engine, "build_index") as build:
            server._reindex_worker()
        build.assert_called_once()
        self.assertFalse(server._reindex_running)
        self.assertIsNone(server._reindex_error)


class EmptyIndexTests(unittest.TestCase):
    def test_empty_database_builds_searchable_empty_index(self):
        model = unittest.mock.Mock()
        model.get_sentence_embedding_dimension.return_value = 768
        engine = SearchEngine()
        with patch.object(engine, "_load_model", return_value=model):
            engine._build([], save=False)
        self.assertEqual(engine.index.ntotal, 0)
        self.assertEqual(engine.search("测试"), [])
        self.assertEqual(engine.search_bm25_only("测试"), [])
        self.assertEqual(engine.search_vector_only("测试"), [])


if __name__ == "__main__":
    unittest.main()
