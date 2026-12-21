"""Lightweight HTTP listener. Only spawned workers import ML dependencies."""
import multiprocessing as mp
import os
from pathlib import Path
import sys
import threading
import time

from flask import Flask, request, Response
from model_metrics import register_metrics

ROOT = Path(__file__).resolve().parent
PORTS = dict(sentiment=5051, topic=5052, reply=5053, search=5054)


def worker(name, pipe):
    folder = ROOT / name
    os.chdir(folder)
    sys.path.insert(0, str(folder))
    if name in ('search', 'topic'):
        os.environ.setdefault('OMP_NUM_THREADS', '1')
        os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
    import server
    if name == 'search':
        try:
            server.engine.load_index()
        except Exception:
            server.engine.build_index()
        server.engine._load_model()
        version = server.MODEL_VERSION
    elif name == 'topic':
        server.warmup()
        version = server.MODEL_VERSION
    else:
        server.load_model()
        version = server.version() if name == 'reply' else server.MODEL_VERSION
    pipe.send(version)
    with server.app.test_client() as client:
        while True:
            try:
                path, body, rebuild = pipe.recv()
            except EOFError:
                return
            if rebuild:
                server.engine.build_index()
            res = client.post(path, data=body, content_type='application/json')
            pipe.send((res.data, res.status_code, res.content_type))


class Runtime:
    def __init__(self, name, idle, target=worker):
        self.name, self.idle, self.target = name, idle, target
        self.lock = threading.Lock()
        self.proc = self.pipe = None
        self.version = 'standby'
        self.last = 0
        self.dirty = ROOT.parent / '.tmp' / 'search-rebuild.pending'

    def stop(self):
        if self.pipe:
            self.pipe.close()
        if self.proc and self.proc.pid:
            if self.proc.is_alive():
                self.proc.terminate()
            self.proc.join()
        self.proc = self.pipe = None

    def expire(self):
        with self.lock:
            if self.proc and time.monotonic() - self.last >= self.idle:
                self.stop()

    def receive(self):
        if not self.pipe.poll(120):
            raise TimeoutError('Model worker timed out')
        return self.pipe.recv()

    def warm(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            self.dispatch(None, None)
        finally:
            self.lock.release()

    def call(self, path, body):
        with self.lock:
            return self.dispatch(path, body)

    def dispatch(self, path, body):
        try:
            if not self.proc or not self.proc.is_alive():
                self.stop()
                ctx = mp.get_context('spawn')
                self.pipe, child = ctx.Pipe()
                self.proc = ctx.Process(target=self.target, args=(self.name, child), daemon=True)
                try:
                    self.proc.start()
                finally:
                    child.close()
                self.version = self.receive()
            if path is None:
                return
            rebuild = self.name == 'search' and path != '/search/pair' and self.dirty.exists()
            self.pipe.send((path, body, rebuild))
            result = self.receive()
            if result[1] >= 500:
                self.stop()
            elif rebuild:
                self.dirty.unlink(missing_ok=True)
            return result
        except Exception:
            self.stop()
            raise
        finally:
            self.last = time.monotonic()


def create_app(rt):
    app = Flask(__name__)
    register_metrics(app, lambda: rt.version, lambda: rt.proc)

    @app.get('/health')
    def health():
        return dict(code=0, data=dict(status='up', service=rt.name, version=rt.version,
                                      idle_seconds=rt.idle, loaded=rt.proc is not None))

    @app.post('/internal/warm')
    def warm():
        threading.Thread(target=rt.warm, daemon=True).start()
        return dict(accepted=True), 202

    def predict():
        if not isinstance(request.get_json(), dict):
            return dict(msg='Expected JSON object'), 400
        try:
            data, status, mime = rt.call(request.path, request.get_data())
            return Response(data, status=status, content_type=mime)
        except Exception:
            app.logger.exception('Model worker failed')
            return dict(msg='Model unavailable'), 503

    if rt.name == 'search':
        @app.post('/index/reindex')
        def invalidate():
            with rt.lock:
                rt.dirty.parent.mkdir(exist_ok=True)
                rt.dirty.touch()
            return dict(code=0, data=dict(accepted=True, state='queued')), 202

        for path in ('/search', '/search/vector', '/search/bm25', '/search/pair'):
            app.add_url_rule(path, view_func=predict, methods=['POST'])
    else:
        app.add_url_rule('/predict', view_func=predict, methods=['POST'])
    return app


if __name__ == '__main__':
    name = sys.argv[1]
    runtime = Runtime(name, max(1, int(os.getenv('EMPATHIA_MODEL_IDLE_SECONDS', '600'))))
    def sweep():
        while True:
            time.sleep(min(runtime.idle, 5))
            runtime.expire()
    threading.Thread(target=sweep, daemon=True).start()
    create_app(runtime).run(host=os.getenv('ML_SERVICE_HOST', '127.0.0.1'), port=PORTS[name],
                            debug=False, use_reloader=False)
