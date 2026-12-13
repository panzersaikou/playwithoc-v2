"""Local-only HTTP application. Start with python -m storygraph.server."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import argparse
import json
import os
import secrets
import sys

from .engine import analyze
from .fixtures import get_scenario, scenarios
from .llm import Model, ModelUnavailable, load_env
from .model import ValidationError, validate_story
from .service import Service
from .store import ConflictError, Store

ROOT = Path(__file__).resolve().parent.parent


def make_handler(service, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Do not log request bodies, author instructions or model credentials.
            sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

        def send_json(self, data, status=200):
            body = json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                path = urlparse(self.path).path
                if path == "/api/config":
                    return self.send_json({"token":token, "model":service.model.status()})
                if path == "/api/scenarios":
                    return self.send_json(scenarios())
                if path == "/api/projects":
                    return self.send_json(service.store.list())
                parts = path.strip("/").split("/")
                if len(parts)==3 and parts[:2]==["api","projects"]:
                    return self.send_json(service.workspace(parts[2]))
                if path in ("/","/app.js","/view.js","/style.css"):
                    file = ROOT / "web" / ({"/":"index.html"}.get(path,path.lstrip("/")))
                    body = file.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type",{".html":"text/html; charset=utf-8", ".js":"text/javascript; charset=utf-8", ".css":"text/css; charset=utf-8"}[file.suffix])
                    self.send_header("Content-Length",str(len(body)))
                    self.send_header("X-Content-Type-Options","nosniff")
                    self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_json({"error":"Not found"},404)
            except KeyError as e:
                self.send_json({"error":str(e)},404)
            except Exception:
                self.send_json({"error":"Could not load workspace"},500)

        def do_POST(self):
            if not secrets.compare_digest(self.headers.get("X-Workspace-Token",""),token):
                return self.send_json({"error":"Missing workspace token; reload this page"},403)
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc != self.headers.get("Host"):
                return self.send_json({"error":"Cross-origin writes are not allowed"},403)
            try:
                length = int(self.headers.get("Content-Length","0"))
                if not 0 < length <= 2_000_000:
                    return self.send_json({"error":"Request must be 1 byte to 2 MB"},413)
                data = json.loads(self.rfile.read(length))
                if not isinstance(data,dict):
                    raise ValidationError("Request must be an object")
                path = urlparse(self.path).path
                if path == "/api/projects":
                    if "scenario_id" in data:
                        scenario = get_scenario(data["scenario_id"])
                        if scenario is None:
                            raise KeyError("Unknown scenario")
                        return self.send_json(service.store.create(scenario["story"]),201)
                    if "story" in data:
                        return self.send_json(service.store.create(validate_story(data["story"])),201)
                    return self.send_json(service.create(data.get("title","新故事")),201)
                parts = path.strip("/").split("/")
                if len(parts) != 4 or parts[:2] != ["api","projects"]:
                    return self.send_json({"error":"Not found"},404)
                pid,action = parts[2:]
                operations = {"preview":service.preview,"propose":service.propose,"rewrite":service.rewrite,
                              "commit":service.commit,"generate":service.generate,"annotate":service.annotate,
                              "locations":service.add_location,"search":service.search,
                              "confirm-locations":service.assign_locations,"extract-points":service.enrich}
                if action in operations:
                    return self.send_json(operations[action](pid,data))
                if action == "branch":
                    return self.send_json(service.store.branch(pid,data.get("version")),201)
                if action == "restore":
                    return self.send_json(service.store.restore(pid,data["restore_version"],data["version"]))
                return self.send_json({"error":"Not found"},404)
            except ConflictError as e:
                self.send_json({"error":str(e)},409)
            except (ValidationError,ValueError,TypeError) as e:
                self.send_json({"error":str(e)},400)
            except KeyError as e:
                self.send_json({"error":"Unknown resource or missing field: " + str(e)},400)
            except ModelUnavailable as e:
                self.send_json({"error":str(e)},503)
            except Exception:
                self.send_json({"error":"Operation failed; no candidate was committed. Check the local console."},500)
                import traceback
                traceback.print_exc()
    return Handler


def main():
    load_env(ROOT / ".env")
    load_env(ROOT / "backend_new/.env")
    parser = argparse.ArgumentParser(description="PlayWithOC v2 local event graph lab")
    parser.add_argument("--port",type=int,default=int(os.getenv("PLAYWITHOC_PORT","8020")))
    parser.add_argument("--db",default=str(ROOT/"data"/"workspace.sqlite3"))
    args = parser.parse_args()
    service = Service(Store(args.db),Model())
    server = ThreadingHTTPServer(("127.0.0.1",args.port),make_handler(service,secrets.token_urlsafe(32)))
    print(f"PlayWithOC v2: http://127.0.0.1:{args.port}",flush=True)
    print("LLM configured:",service.model.configured,flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
