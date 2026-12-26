import unittest
import numpy as np
from sklearn.metrics import f1_score
from ensemble import combine, measure, objective, compare
from train import data, targets, LABELS


class TopicTests(unittest.TestCase):
    def test_splits(self):
        groups = data()
        self.assertEqual(list(map(len,groups)),[1200,12060,300,1340])
        for g in groups:
            self.assertEqual(set(targets(g)),set(range(len(LABELS))))
        self.assertFalse({x['id'] for x in groups[1]} & {x['id'] for x in groups[3]})

    def test_macro(self):
        rng = np.random.default_rng(4)
        y = np.tile(np.arange(12),10)
        p = rng.dirichlet(np.ones(12),len(y))
        self.assertAlmostEqual(measure(y,p)['macro_f1'],f1_score(y,p.argmax(1),average='macro'))
        self.assertAlmostEqual(objective(compare(y,np.eye(12)[y],24)),1.)

    def test_gate_and_rerank(self):
        rng = np.random.default_rng(10)
        probs = {k:rng.dirichlet(np.ones(12),50) for k in 'ab'}
        weights = dict(a=.75,b=.25)
        avg = combine(probs,weights,'mean')
        for mode in ('mean','gate','log','top3'):
            out = combine(probs,weights,mode)
            np.testing.assert_allclose(out.sum(1),1.)
            self.assertTrue(np.all(out>=0))
            if mode=='top3':
                self.assertTrue((avg.argsort(1)[:,-3:]==out.argmax(1)[:,None]).any(1).all())


if __name__=='__main__':
    unittest.main()
