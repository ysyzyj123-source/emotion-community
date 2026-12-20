"""Bounded, text-free inference measurements for the local administrator."""
from collections import deque
from threading import Lock
from time import perf_counter
from flask import g, request
try:
    import psutil
except ImportError:
    psutil = None


def register_metrics(app, version, process=None):
    times = deque(maxlen=100)
    lock = Lock()

    @app.before_request
    def timer_start():
        if request.path in ('/predict','/search') and request.method == 'POST':
            g.model_start = perf_counter()

    @app.after_request
    def timer_finish(response):
        if hasattr(g,'model_start') and response.status_code == 200:
            with lock:
                times.append((perf_counter()-g.model_start)*1000)
        return response

    @app.get('/internal/metrics')
    def model_metrics():
        with lock:
            samples = list(times)
        rss = round(psutil.Process().memory_info().rss/1048576) if psutil else None
        child = process() if process else None
        if rss is not None and child and child.pid:
            try:
                rss += round(psutil.Process(child.pid).memory_info().rss/1048576)
            except psutil.Error:
                pass
        return dict(version=version(), rss_mb=rss, samples=len(samples),
                    mean_ms=round(sum(samples)/len(samples),1) if samples else None)
