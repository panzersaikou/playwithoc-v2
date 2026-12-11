"""Run the inherited Flask APIs and event graph workspace on one local server."""
import argparse
import importlib.util
import os
from pathlib import Path
import secrets
import sys
from urllib.parse import urlparse

from .fixtures import get_scenario, scenarios
from .legacy import LegacyBridge, WORKSPACE_LOCK
from .llm import Model, ModelUnavailable
from .model import ValidationError, validate_story
from .service import Service
from .store import Store, ConflictError

ROOT = Path(__file__).resolve().parents[1]


def mount_graph(app, service, bridge):
    from flask import g, jsonify, request, send_from_directory
    token = secrets.token_urlsafe(32)
    app.extensions['storygraph'] = {'service': service, 'bridge': bridge, 'token': token}

    @app.before_request
    def graph_write_guard():
        WORKSPACE_LOCK.acquire()
        g.graph_lock_acquired = True
        if request.path.startswith(('/api/projects', '/api/legacy/')) and request.method == 'POST':
            if not secrets.compare_digest(request.headers.get('X-Workspace-Token', ''), token):
                return jsonify(error='Missing workspace token; reload this page'), 403
            origin = request.headers.get('Origin')
            if origin and urlparse(origin).netloc != request.host:
                return jsonify(error='Cross-origin writes are not allowed'), 403
            if not request.content_length or request.content_length > 2_000_000:
                return jsonify(error='Request must be 1 byte to 2 MB'), 413

    @app.teardown_request
    def unlock_workspace(_error):
        # Includes inherited writes, so a graph apply cannot interleave with a beat generation.
        if g.pop('graph_lock_acquired', False):
            WORKSPACE_LOCK.release()

    def run(action):
        try:
            return jsonify(action())
        except ConflictError as exc:
            return jsonify(error=str(exc)), 409
        except (ValidationError, ValueError, KeyError) as exc:
            return jsonify(error=str(exc)), 400
        except ModelUnavailable as exc:
            return jsonify(error=str(exc)), 503

    @app.get('/graph/')
    def graph_workspace():
        return send_from_directory(ROOT / 'web', 'index.html')

    @app.get('/app.js')
    def graph_js():
        return send_from_directory(ROOT / 'web', 'app.js')

    @app.get('/style.css')
    def graph_css():
        return send_from_directory(ROOT / 'web', 'style.css')

    @app.get('/api/config')
    def graph_config():
        return jsonify(token=token, model=service.model.status(), legacy={'enabled': True})

    @app.get('/api/scenarios')
    def graph_scenarios():
        return jsonify(scenarios())

    @app.get('/api/legacy/episodes')
    def legacy_episodes():
        return run(bridge.episodes)

    @app.post('/api/legacy/import')
    def legacy_import():
        d = request.get_json() or {}
        return run(lambda: bridge.import_episode(d['saga_id'], d['episode_id'], d.get('branch_id', 'main')))

    @app.get('/api/projects')
    def graph_projects():
        return jsonify(service.store.list())

    @app.post('/api/projects')
    def graph_create():
        def action():
            d = request.get_json() or {}
            if 'scenario_id' in d:
                s = get_scenario(d['scenario_id'])
                if not s:
                    raise ValueError('Unknown scenario')
                return service.store.create(s['story'])
            if 'story' in d:
                return service.store.create(validate_story(d['story']))
            return service.create(d.get('title', '新故事'))
        return run(action)

    @app.get('/api/projects/<pid>')
    def graph_project(pid):
        return run(lambda: service.workspace(pid))

    @app.post('/api/projects/<pid>/<operation>')
    def graph_operation(pid, operation):
        def action():
            d = request.get_json() or {}
            methods = {'preview': service.preview, 'propose': service.propose,
                       'rewrite': service.rewrite, 'commit': service.commit,
                       'generate': service.generate, 'annotate': service.annotate}
            if operation in methods:
                return methods[operation](pid, d)
            if operation == 'publish':
                return bridge.publish(pid, d['version'])
            if operation == 'branch':
                return service.store.branch(pid, d.get('version'))
            if operation == 'restore':
                return service.store.restore(pid, d['restore_version'], d['version'])
            raise ValueError('Unknown graph operation')
        return run(action)
    return app


def create_app():
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
    load_dotenv(ROOT / 'backend_new/.env')
    sys.path.insert(0, str(ROOT / 'backend_new'))
    spec = importlib.util.spec_from_file_location('playwithoc_inherited_app', ROOT / 'backend_new/app.py')
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    store = Store(os.getenv('GRAPH_DB_PATH', str(ROOT / 'data/workspace.sqlite3')))
    return mount_graph(legacy.app, Service(store, Model()), LegacyBridge(legacy.SAGA_ROOT, store))


def main():
    p = argparse.ArgumentParser(description='Original PlayWithOC APIs plus event graph extensions')
    p.add_argument('--port', type=int, default=5001)
    args = p.parse_args()
    app = create_app()
    print(f'Graph workspace: http://127.0.0.1:{args.port}/graph/')
    app.run(host='127.0.0.1', port=args.port, debug=False, threaded=True)


if __name__ == '__main__':
    main()
