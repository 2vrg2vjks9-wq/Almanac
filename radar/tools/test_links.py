"""Unit test for the dead-link check in task.py (local server, no real sites): python3 radar/tools/test_links.py"""
import sys, json, http.server, threading
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import task
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/gone": self.send_response(404); self.end_headers(); return
        if self.path == "/old-page": self.send_response(302); self.send_header("Location", "/"); self.end_headers(); return
        body = {"/ad": "<title>Fiets</title><p>Deze advertentie is niet meer beschikbaar</p>", "/nf": "<title>Page not found</title>", "/blocked": ""}.get(self.path, "<title>Home</title>ok")
        self.send_response(403 if self.path == "/blocked" else 200); self.end_headers(); self.wfile.write(body.encode())
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
b = "http://127.0.0.1:%d" % s.server_port
r = {p: task.link_state(b + p) for p in ["/", "/gone", "/old-page", "/ad", "/nf", "/blocked"]}
print(r)
assert r == {"/": "ok", "/gone": "dead", "/old-page": "soft", "/ad": "soft", "/nf": "soft", "/blocked": "ok"}
assert task.link_state("http://no-such-host.invalid/x") == "soft"
it, feed, things, gear = {}, {"items": [{"id": "a", "url": b + "/gone"}, {"id": "b", "url": b + "/"}]}, {"ideas": [{"id": "i", "url": b + "/gone"}]}, {"ads": []}
n = task.drop_dead(it, feed, things, gear, urls={b + "/gone"}, ids={"f-b"})
assert n == 3 and feed["items"] == [] and things["ideas"] == [] and len(feed["gone"]) == 2 and feed["gone"][0]["gone"], (n, feed)
print("link tests ok")
