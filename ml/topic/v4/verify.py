"""Check saved model predictions and validation scores before opening the holdouts."""
import json
import numpy as np
import torch
from train import data, targets, OUT
from ensemble import Predictor, compare, objective

if __name__ == '__main__':
    torch.set_num_threads(4)
    model = Predictor()
    _,_,dev,val = data()
    rows = dev + val
    p = model.probabilities([x['text'] for x in rows])
    y = targets(rows)
    scores = compare(y,p,len(dev))
    print('reloaded',scores,flush=True)
    if abs(objective(scores)-model.config['score']) > .001:
        raise RuntimeError('Reloaded selection differs from validation cache')
    for i in (0,300,740):
        single = model.probabilities([rows[i]['text']])[0]
        print('batch/single probability difference',i,float(np.abs(p[i]-single).max()))
        assert p[i].argmax()==single.argmax()
    (OUT/'reload.json').write_text(json.dumps(scores,indent=2),'utf8')
