"""Measure the local lazy HTTP path with fresh workers and synthetic inputs."""
import os
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter

from lazy_server import Runtime, create_app, worker


class Probe:
    def __init__(self, pipe, name):
        self.pipe = pipe
        self.name = name
        self.recv = pipe.recv

    def send(self, data):
        if isinstance(data, tuple):
            import server
            import torch
            if self.name == 'search':
                model = server.engine.model
            elif self.name == 'topic':
                model = sys.modules['fusion_classifier']._sem_model
            else:
                model = server.model
            device = next(model.parameters()).device
            if device.type == 'cuda':
                torch.cuda.synchronize()
            data = (device.type, *data[1:])
        self.pipe.send(data)


def measured(name, pipe):
    worker(name, Probe(pipe, name))


def run(name, device):
    os.environ['CUDA_VISIBLE_DEVICES'] = '0' if device == 'cuda' else '-1'
    rt = Runtime(name, 300, measured)
    with tempfile.TemporaryDirectory() as tmp:
        rt.dirty = Path(tmp) / 'unused'
        client = create_app(rt).test_client()
        path, body = ('/search', {'q':'校园考试'}) if name == 'search' else (
            '/predict', {'text':'今天的考试很顺利，我很开心，努力复习终于有了回报。'})
        times = []
        try:
            for _ in range(6):
                start = perf_counter()
                response = client.post(path, json=body)
                times.append(perf_counter() - start)
                if response.status_code != 200 or response.data.decode() != device:
                    raise RuntimeError('Unexpected status or device: %s' % response.status_code)
            print('RESULT', name, device, round(times[0], 3),
                  round(median(times[1:])*1000, 2), flush=True)
        finally:
            rt.stop()


if __name__ == '__main__':
    for item in sys.argv[1:]:
        run(*item.split(':'))
