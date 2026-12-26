"""Auxiliary lexical expert and unchanged production semantic baseline."""
import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from threadpoolctl import threadpool_limits
from train import data, targets, BASE, OUT


def baseline(texts):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(str(BASE/'encoder'), local_files_only=True)
    x = model.encode(texts, normalize_embeddings=True, batch_size=48, show_progress_bar=False)
    return joblib.load(BASE/'topic.joblib').decision_function(x)


if __name__ == '__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    if (OUT/'selected.json').exists() or (OUT/'lexical.joblib').exists():
        raise FileExistsError('Choose a new experiment directory before refitting')
    h, c, dev, val = data()
    texts = [r['text'] for r in dev+val]
    with threadpool_limits(2):
        np.save(OUT/'lr.npy', baseline(texts))
        clf = make_pipeline(TfidfVectorizer(analyzer='char', ngram_range=(1,3), min_df=3,
                                            sublinear_tf=True, max_features=65000),
                            LogisticRegression(C=6, max_iter=300, solver='saga',random_state=42))
        clf.fit([r['text'] for r in h+c],targets(h+c),
                logisticregression__sample_weight=np.r_[np.full(len(h),2.),np.ones(len(c))])
        joblib.dump(clf, OUT/'lexical.joblib')
        np.save(OUT/'lexical.npy',clf.decision_function(texts))
        print('OK')
