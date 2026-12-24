"""`haanji record`: a page on this computer only, to record the lines of bench/voice_lines.yaml one after another.
Recordings are saved under data/private/recordings/voices/<speaker>/, which git ignores. Nothing is uploaded."""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from haanji import bench_voices

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Record lines for HaanJi</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{font:18px/1.5 system-ui;max-width:44rem;margin:3rem auto;padding:0 1rem;color:#1d1430}#line{font-size:2rem;min-height:7rem}
button,select{font:inherit;padding:.6rem 1rem;margin:0 .5rem .5rem 0}button[aria-pressed=true]{background:#b3261e;color:#fff}
small{color:#574b6b}@media(prefers-color-scheme:dark){body{background:#17121f;color:#eee}small{color:#bbb}}</style>
<h1>Record lines for HaanJi</h1><p><label>Speaker <select id="who"><option>speaker-1<option>speaker-2<option>speaker-3</select></label>
<label>Language <select id="lang"></select></label></p><p id="line" aria-live="polite"></p>
<p><button id="rec" aria-pressed="false">Start (space)</button><button id="skip">Skip</button><button id="back">Back</button></p>
<p><small id="msg">Say it the way you talk. Press space to start, and space again when you finish. Press Back to record a line again.</small></p>
<audio id="play" controls hidden></audio>
<script>
const $=i=>document.getElementById(i),L=__LINES__;let n=0,rec=null,chunks=[],stream=null;
for(const k in L)$("lang").add(new Option(k));
const show=()=>{const a=L[$("lang").value];$("line").textContent=n<a.length?`${n+1}. ${a[n]}`:"All lines done for this language. Thank you!";$("rec").disabled=n>=a.length};
$("lang").onchange=()=>{n=0;show()};$("who").onchange=()=>{n=0;show()};
$("skip").onclick=()=>{if(!rec){n=Math.min(n+1,L[$("lang").value].length);show()}};$("back").onclick=()=>{if(!rec){n=Math.max(0,n-1);show()}};
async function toggle(){if($("rec").disabled)return;if(rec){rec.stop();return}
 try{stream=stream||await navigator.mediaDevices.getUserMedia({audio:true})}catch(e){$("msg").textContent="The browser did not allow the microphone.";return}
 chunks=[];rec=new MediaRecorder(stream);rec.ondataavailable=e=>chunks.push(e.data);
 rec.onstop=async()=>{const b=new Blob(chunks,{type:"audio/webm"}),at=n;rec=null;$("rec").setAttribute("aria-pressed","false");$("rec").textContent="Start (space)";
  const r=await fetch(`/save/${$("who").value}/${$("lang").value}-${at+1}`,{method:"POST",body:b}).catch(()=>null);
  if(!r||!r.ok){$("msg").textContent="Not saved. Please record this line again.";return}
  $("msg").textContent=`Line ${at+1} saved.`;$("play").hidden=false;$("play").src=URL.createObjectURL(b);n=at+1;show()};
 rec.start();$("rec").setAttribute("aria-pressed","true");$("rec").textContent="Stop (space)"}
$("rec").onclick=toggle;addEventListener("keydown",e=>{if(e.code==="Space"&&!/SELECT|BUTTON/.test(e.target.tagName)){e.preventDefault();toggle()}});show();
</script></html>"""


class Handler(BaseHTTPRequestHandler):
    folder = bench_voices.FOLDER

    def _send(self, code: int, body: bytes = b"", kind: str = "text/plain") -> None:
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _local(self) -> bool:
        """Only this page may save: another website open in the same browser must not write files here."""
        host = f"127.0.0.1:{self.server.server_address[1]}"
        return self.headers.get("Host") == host and self.headers.get("Origin", f"http://{host}") == f"http://{host}"

    def do_GET(self):
        if self.path != "/" or not self._local():
            return self._send(404)
        said = {lang: [t for t, _ in rows] for lang, rows in bench_voices.lines().items()}
        self._send(200, PAGE.replace("__LINES__", json.dumps(said, ensure_ascii=False)).encode(), "text/html")

    def do_POST(self):
        m = re.fullmatch(r"/save/(speaker-[1-3])/([a-z]{2,8}-\d{1,2})", self.path)
        size = int(self.headers.get("Content-Length") or 0)
        if not m or not self._local() or not 0 < size < 5_000_000:
            return self._send(400)
        target = self.folder / m[1] / f"{m[2]}.webm"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.rfile.read(size))
        self._send(200)

    def log_message(self, *args) -> None:
        pass


def serve(port: int = 8765) -> None:
    import webbrowser
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Recording page: http://127.0.0.1:{port}/  (Ctrl+C to stop). Recordings go to {bench_voices.FOLDER}")
    webbrowser.open(f"http://127.0.0.1:{port}/")
    server.serve_forever()
