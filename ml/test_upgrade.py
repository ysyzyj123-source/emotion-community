"""隔离回归，不加载模型、联网或写入业务数据。"""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from prepare_upgrade import load, check
from search.ranking import reciprocal_scores


def service():
    # 使用真实 Flask 服务逻辑，只替换本机不可用的原生神经网络依赖。
    spec = importlib.util.spec_from_file_location("sentiment_test", Path(__file__).parent/"sentiment/server.py")
    mod = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {k: MagicMock() for k in ("torch", "transformers", "model")}):
        spec.loader.exec_module(mod)
    return mod


class UpgradeTests(unittest.TestCase):
    def test_data(self):
        for name, last in (("reply","test"), ("sentiment","gold")):
            tr,dev,test = [load(f"upgrade/{name}_{p}") for p in ("train","val",last)]
            check([tr,dev,test])
            if name == "sentiment":
                self.assertEqual({r["emergency"] for r in dev}, {0,1,2})
                self.assertTrue(all(r["valence_loss_mask"] == int(r.get("valence") is not None) for r in tr))

    def test_augmented(self):
        from prepare_upgrade import check_reply
        parts = [load("upgrade/reply_"+p) for p in ("augmented","val","test")]
        check_reply(parts)
        extra = [r for r in parts[0] if r["source"]=="weak_composed"]
        from reply.augmentation import training_weights
        weights = training_weights(parts[0])
        self.assertAlmostEqual(sum(weights),len(weights))
        self.assertAlmostEqual(sum(w for r,w in zip(parts[0], weights)
                                   if r["source"]=="weak_composed"), len(weights)/2)
        self.assertEqual(len(extra), 3000)
        self.assertEqual(len({r["text"] for r in extra}), 3000)
        by_context = {}
        for r in extra:
            by_context.setdefault(r["context"], set()).add(r["label"])
        self.assertEqual(len(by_context), 1000)
        self.assertTrue(all(len(v)==3 for v in by_context.values()))
        parts[1][0]["context"] = extra[0]["context"]
        with self.assertRaises(ValueError):
            check_reply(parts)

    def test_threshold_ignores_test_labels(self):
        from reply.baseline import compare
        tr,dev,test = [load("upgrade/reply_"+p) for p in ("train","val","test")]
        threshold = compare(tr,dev,test)[-1]["threshold"]
        changed = [dict(r,label="攻击") for r in test]
        self.assertEqual(threshold, compare(tr,dev,changed)[-1]["threshold"])

    def test_leakage(self):
        with self.assertRaises(ValueError):
            check([[{"text":"Ａ!"}], [{"text":"a"}]])

    def test_shared_search_ranking(self):
        from search.ranking import rank_hits
        docs = [dict(post_id=i,title="",content="例子",category="生活",created_ts=0,
                     created_at="",comment_count=0) for i in range(3)]
        def run(mode):
            return rank_hits(docs,{0:.9,1:.8},{1:1.,2:.5},mode,"例子",10,lambda s,q:s,0)
        self.assertEqual([d["post_id"] for d in run("vector")],[0,1])
        self.assertEqual(run("hybrid")[0]["post_id"],1)
        self.assertEqual(run("rrf")[0]["post_id"],1)

    def test_risk_metrics(self):
        from probe_risk import summary
        d=summary([0,1,1,2],[0,0,1,1],["正常","关注","紧急"])
        self.assertEqual(d["matrix"],[[1,0,0],[1,1,0],[0,1,0]])
        self.assertEqual(d["metrics"]["紧急"]["recall"],0)
        self.assertEqual(d["accuracy"],.5)

    def test_ranking(self):
        s = reciprocal_scores({1:.95,2:.84,3:.84},{2:1,3:1})
        self.assertEqual(s[2],s[3])
        self.assertGreater(s[2],s[1])
        self.assertEqual(reciprocal_scores({},{}),{})

    def test_short_and_long(self):
        mod = service()
        self.assertFalse(mod.clean_and_detect("想死")[1])
        self.assertFalse(mod.clean_and_detect("今天上课"*100)[1])
        self.assertIsNone(mod.infer("!!!")["emergency_confidence"])

    def test_independent_risk(self):
        mod = service()
        tensor = MagicMock()
        tensor.__len__.return_value = 3
        mod.tokenizer = MagicMock(return_value={"input_ids":tensor})
        mod.model = MagicMock()
        mod.torch.cat.return_value.softmax.return_value.tolist.return_value = [
            [.9,.08,.02], [.1,.2,.7], [.4,.5,.1]]
        mod.torch.cat.return_value.softmax.return_value.mean.return_value = [.95,.03,.02]
        mod.torch.cat.return_value.mean.return_value.item.return_value = -6.
        mod.torch.argmax.return_value = 0
        mod.llm_recheck = MagicMock(return_value="中性")
        mod.log_correction = MagicMock()
        out = mod.infer("长文本测试"*70, allow_llm=True)
        self.assertTrue(mod.tokenizer.call_args.kwargs["return_overflowing_tokens"])
        self.assertEqual(out["risk_window"],1)
        self.assertEqual(out["sentiment"],"中性")
        self.assertEqual(out["emergency"],"紧急")
        self.assertEqual(out["emergency_confidence"],.7)


class MaintenanceTests(unittest.TestCase):
    def test_topic_batch_deduplication(self):
        from topic.update_lda import batch
        source = MagicMock()
        source.read_text.return_value = '{"text":"测试"}\n{"text":"测 试"}'
        seen=set()
        self.assertEqual(list(batch([source],seen)),["测试"])
        self.assertEqual(list(batch([source],seen)),[])

    def test_calibration_keeps_ties(self):
        from calibrate import choose
        split=([0,1,2],[[1,0,0],[0,1,0],[0,0,1]])
        self.assertEqual(choose(split,split,True)["policy"],(.4,.5))
        self.assertEqual(choose(split,split,False)["policy"],(0,0))


if __name__ == "__main__":
    unittest.main()
