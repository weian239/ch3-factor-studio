"""Loopback web app for CH-3 attribution. Uploaded records stay in memory."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import argparse
import json
import math
import mimetypes
import logging
from paths import RESOURCE_ROOT, workspace, VERSION
from factor_store import factor_status, import_factors, restore_demo

from engine import analyse, convert_upload, preview
from ai_analysis import build_evidence, ask_model, configure, model_status

ROOT = RESOURCE_ROOT
logging.basicConfig(filename=workspace()/"server.log", level=logging.INFO, format="%(asctime)s %(message)s")


def clean(value):
    if isinstance(value,float) and not math.isfinite(value):
        return None
    if isinstance(value,dict):
        return {k:clean(v) for k,v in value.items()}
    if isinstance(value,list):
        return [clean(x) for x in value]
    return value


class Handler(BaseHTTPRequestHandler):
    def valid_host(self):
        return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def json_response(self,code,obj):
        raw=json.dumps(clean(obj),ensure_ascii=False,allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.valid_host():
            return self.json_response(403,{"error":"仅允许本机地址访问。"})
        path=urlparse(self.path).path
        known={"/":"static/index.html","/app.js":"static/app.js","/style.css":"static/style.css",
               "/ai.js":"static/ai.js", "/factors.js":"static/factors.js", "/api/demo":"data/demo.json","/favicon.ico":None}
        if path=="/api/factors/status":
            return self.json_response(200,factor_status())
        if path=="/api/ai/status":
            return self.json_response(200,model_status())
        if path=="/api/health":
            return self.json_response(200,{"status":"ok","app":"ch3-factor-studio","version":VERSION})
        if path not in known:
            return self.json_response(404,{"error":"未找到页面。"})
        if known[path] is None:
            self.send_response(204)
            self.end_headers()
            return
        content=ROOT/known[path]
        raw=content.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type",mimetypes.guess_type(content.name)[0]+"; charset=utf-8")
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-cache")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if not self.valid_host():
            return self.json_response(403,{"error":"仅允许本机地址访问。"})
        if self.headers.get("Origin") not in (None,"http://"+self.headers.get("Host","")):
            return self.json_response(403,{"error":"仅允许本地页面发起分析。"})
        routes={"/api/preview":preview,"/api/import":convert_upload,"/api/analyse":analyse,
                "/api/ai/evidence":build_evidence,"/api/ai/review":ask_model,"/api/ai/config":configure,
                "/api/factors/import":import_factors,"/api/factors/restore":restore_demo}
        action=routes.get(urlparse(self.path).path)
        if not action:
            return self.json_response(404,{"error":"未找到接口。"})
        try:
            length=int(self.headers.get("Content-Length","0"))
            if length<=0 or length>15_000_000:
                raise ValueError("请求为空或超过15MB，请缩减文件。")
            payload=json.loads(self.rfile.read(length))
            if not isinstance(payload,dict):
                raise ValueError("请求数据格式无效。")
            self.json_response(200,action(payload))
        except (ValueError,KeyError,TypeError) as exc:
            self.json_response(400,{"error":str(exc)})
        except Exception:
            logging.exception("Analysis failed")
            self.json_response(500,{"error":"计算未完成，详细原因已记录在本地 server.log。"})

    def log_message(self, fmt, *args):
        logging.info(fmt, *args)


def make_server(port=8768):
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8768)
    args=parser.parse_args()
    server=make_server(args.port)
    print(f"CH-3 attribution ready at http://127.0.0.1:{args.port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


if __name__=="__main__":main()
