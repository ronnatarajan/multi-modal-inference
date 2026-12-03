"""Side-by-side annotation tool: clip on the left, its claims on the right, one click per label.

Every click is appended to labels/<claims file>__<name>.jsonl and flushed to disk immediately, so a crashed browser,
VS Code window or OnDemand session loses at most the click in flight. Restarting picks up where you left off.

Run from anywhere (standard library only, no GPU, does not touch the model in tmux):
    python3 results/annotation/annotate.py --name <your name> --claims results/annotation/baseline_assertions.csv
then open the https://gateway.scholar.rcac.purdue.edu/rnode/... link it prints (OnDemand's proxy to this
node). The link contains a random secret, since the server listens on the cluster network.
"""
import argparse
import csv
import json
import os
import re
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LABELS = {"supported", "contradicted"}


def load_claims(path):
    clips, order = {}, []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            v = row["video"]
            if v not in clips:
                clips[v] = []
                order.append(v)
            clips[v].append({"id": row["assertion_id"], "text": row["assertion"]})
    return order, clips


def load_labels(path):
    labels = {}
    if path.exists():
        for line in open(path):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:  # half-written last line after a hard crash
                continue
            if rec.get("label") is None:
                labels.pop(rec["assertion_id"], None)
            else:
                labels[rec["assertion_id"]] = {"label": rec["label"], "note": rec.get("note", "")}
    return labels


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send_json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def route(self):
            """Path with the secret prefix stripped, or None. The prefix keeps other cluster users out."""
            path = self.path.split("?")[0]
            prefix = "/" + state["token"]
            if path == prefix:  # no trailing slash: relative URLs would break, so redirect
                self.send_response(301)
                self.send_header("Location", self.path.split("?")[0].split("/")[-1] + "/")
                self.end_headers()
                return None
            if not path.startswith(prefix + "/"):
                self.send_error(HTTPStatus.NOT_FOUND)
                return None
            return path[len(prefix):]

        def do_GET(self):
            path = self.route()
            if path is None:
                return
            if path in ("/", "/index.html"):
                body = PAGE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif path == "/api/state":
                self.send_json({"name": state["name"], "order": state["order"], "clips": state["clips"],
                                "review": state["research"] is not None,
                                "labels": state["labels"], "file": str(state["out"].relative_to(ROOT))})
            elif path == "/api/research" and state["research"] is not None:
                self.send_json(state["research"])
            elif path.startswith("/video/"):
                self.send_video(path[len("/video/"):])
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def send_video(self, name):
            if name not in state["clips"]:  # only clips listed in the claims file, no path tricks
                return self.send_error(HTTPStatus.NOT_FOUND)
            fp = state["videos"] / name
            size = fp.stat().st_size
            start, end = 0, size - 1
            m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    start = size - int(m.group(2))
                end = min(end, size - 1)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            with open(fp, "rb") as f:
                f.seek(start)
                left = end - start + 1
                try:
                    while left > 0:
                        chunk = f.read(min(1 << 20, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def do_POST(self):
            path = self.route()
            if path is None:
                return
            if path != "/api/label":
                return self.send_error(HTTPStatus.NOT_FOUND)
            try:
                rec = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                aid, label, note = rec["assertion_id"], rec.get("label"), str(rec.get("note", ""))[:2000]
                if aid not in state["ids"] or (label is not None and label not in LABELS):
                    raise ValueError(f"bad label record: {rec}")
            except Exception as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
            line = json.dumps({"assertion_id": aid, "video": state["ids"][aid], "label": label, "note": note,
                               "annotator": state["name"], "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
            with state["lock"]:
                with open(state["out"], "a") as f:
                    f.write(line + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                if label is None:
                    state["labels"].pop(aid, None)
                else:
                    state["labels"][aid] = {"label": label, "note": note}
            self.send_json({"ok": True})

    return Handler


def main():
    import threading
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="your name; labels go to labels/<claims file>__<name>.jsonl")
    ap.add_argument("--claims", required=True, help="e.g. results/annotation/baseline_assertions.csv")
    ap.add_argument("--research", type=Path, help="Enable results review with matching .research.json")
    ap.add_argument("--videos", default=str(ROOT / "data/test100/videos"))
    ap.add_argument("--port", type=int, default=8577)
    ap.add_argument("--clips", default="", help="only clips A to B in claims-file order, 1-based inclusive, e.g. 1:20")
    args = ap.parse_args()

    name = re.sub(r"[^A-Za-z0-9_-]", "_", args.name.strip().lower())
    claims_path = Path(args.claims)
    order, clips = load_claims(claims_path)
    if args.clips:
        a, b = (int(x) for x in args.clips.split(":"))
        order = order[a - 1:b]
        clips = {v: clips[v] for v in order}
    research = None
    if args.research:
        bundle = json.loads(args.research.read_text())
        if bundle["claims_file"] != claims_path.name:
            ap.error("Research bundle does not match the claims CSV")
        research = {}
        for video in order:
            snapshot = bundle["videos"].get(video)
            if snapshot is None:
                ap.error(f"Research bundle has no snapshot for {video}")
            assertions = [line.strip()[2:].strip() for line in snapshot["final_claims"].splitlines()
                          if line.strip().startswith("- ")]
            if assertions != [claim["text"] for claim in clips[video]]:
                ap.error(f"Research assertions differ from the CSV for {video}")
            research[video] = snapshot["predictions"]
    videos = Path(args.videos)
    missing = [v for v in order if not (videos / v).exists()]
    if missing:
        raise SystemExit(f"{len(missing)} clips missing from {videos}, e.g. {missing[:3]}")
    out = HERE / "labels" / f"{claims_path.stem}__{name}.jsonl"
    out.parent.mkdir(exist_ok=True)
    import secrets
    import socket
    state = {"name": name, "order": order, "clips": clips, "videos": videos, "out": out,
             "token": secrets.token_urlsafe(9),
             "ids": {c["id"]: v for v, cs in clips.items() for c in cs},
             "labels": load_labels(out), "research": research, "lock": threading.Lock()}

    for port in range(args.port, args.port + 20):
        try:
            server = ThreadingHTTPServer(("0.0.0.0", port), make_handler(state))
            break
        except OSError:
            continue
    else:
        raise SystemExit(f"no free port in {args.port}-{args.port + 19}")
    n = sum(len(c) for c in clips.values())
    print(f"{name}: {len(state['labels'])}/{n} claims already labelled, saving to {out.relative_to(ROOT)}")
    tok = state["token"]
    print("Open in your browser (OnDemand session):")
    print(f"  https://gateway.scholar.rcac.purdue.edu/rnode/{socket.getfqdn()}/{port}/{tok}/")
    print(f"  (VS Code Desktop over SSH instead: http://localhost:{port}/{tok}/ after forwarding the port)")
    print("Ctrl+C to stop; every click is already saved.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Claim Annotation</title>
<style>
:root{--bg:#f6f6f4;--panel:#fff;--text:#1d1d1b;--muted:#6b6b66;--line:#e2e2dd;--sel:#eef3ff;--selb:#5b7fd6;
--ok:#1f8a4c;--okbg:#e3f4ea;--bad:#c2352b;--badbg:#fbe6e4;--unc:#9a6b00;--uncbg:#fbf1d6}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--panel:#1f1f1d;--text:#ececea;--muted:#9a9a94;--line:#33332f;
--sel:#232c40;--selb:#7d9ce6;--ok:#5cc78a;--okbg:#1c3326;--bad:#ef7d73;--badbg:#3a1f1c;--unc:#e0b54f;--uncbg:#3a3020}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 system-ui,sans-serif}
header{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:10px 16px;border-bottom:1px solid var(--line);background:var(--panel)}
header b{font-size:15px}select,button,input{font:inherit;color:inherit}
select,button{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:5px 10px;cursor:pointer}
button:hover{border-color:var(--selb)}.grow{flex:1}.muted{color:var(--muted)}
#status{font-size:12px;padding:3px 8px;border-radius:10px}#status.ok{background:var(--okbg);color:var(--ok)}
#status.err{background:var(--badbg);color:var(--bad)}
main{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:16px;padding:16px;height:calc(100vh - 56px)}
@media (max-width:900px){main{grid-template-columns:1fr;height:auto}}
.left{display:flex;flex-direction:column;gap:8px;min-height:0}
video{width:100%;max-height:70vh;background:#000;border-radius:8px}
.right{overflow:auto;min-height:0;background:var(--panel);border:1px solid var(--line);border-radius:8px}
.claim{display:grid;grid-template-columns:auto 1fr;gap:6px 10px;padding:10px 12px;border-bottom:1px solid var(--line);border-left:3px solid transparent;cursor:pointer}
.claim.sel{background:var(--sel);border-left-color:var(--selb)}.num{color:var(--muted);font-variant-numeric:tabular-nums}
.btns{grid-column:2;display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.btns button{padding:3px 9px;font-size:13px}
.btns button.on.supported{background:var(--okbg);color:var(--ok);border-color:var(--ok)}
.btns button.on.contradicted{background:var(--badbg);color:var(--bad);border-color:var(--bad)}.note{flex:1;min-width:120px;background:transparent;border:1px solid var(--line);border-radius:6px;padding:3px 8px}
.keys{font-size:12px;color:var(--muted)}kbd{border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:0 4px;font-size:11px}
.bar{height:6px;background:var(--line);border-radius:3px;overflow:hidden;width:140px}.bar i{display:block;height:100%;background:var(--ok)}
</style></head><body>
<header><b>Claim annotation</b><span class="muted" id="who"></span>
<button id="prev">&larr; Clip</button><select id="clip"></select><button id="next">Clip &rarr;</button>
<button id="todo">Next unfinished</button><span class="grow"></span>
<div class="bar"><i id="barfill"></i></div><span id="prog" class="muted"></span><span id="status" class="ok">saved</span></header>
<main><section class="left"><video id="vid" controls loop playsinline></video>
<div class="keys"><kbd>&uarr;</kbd><kbd>&darr;</kbd> claim &nbsp; <kbd>1</kbd> supported &nbsp; <kbd>2</kbd> contradicted &nbsp;
<kbd>0</kbd> clear &nbsp; <kbd>Space</kbd> play/pause &nbsp; <kbd>r</kbd> replay &nbsp; <kbd>n</kbd>/<kbd>p</kbd> next/prev clip</div>
<div class="keys">Supported = you can see/hear it in the clip. Contradicted = the clip shows otherwise, or it isn't there.</div>
<div class="keys" id="file"></div>
<details id="review" hidden><summary>Review results</summary><div id="research"></div></details></section>
<section class="right" id="claims"></section></main>
<script>
const KEYS={"1":"supported","2":"contradicted"};let S,ci=0,sel=0,pending=0;
const $=id=>document.getElementById(id);
let research;
function showResearch(){
 const panel=$("research");
 panel.replaceChildren();
 for(const row of research?.[S.order[ci]] || []){
  const question=document.createElement("div");
  const heading=document.createElement("h3");
  heading.textContent=row.qid;
  question.append(heading);
  for(const line of [row.fact, "A. "+row.inference_A, "B. "+row.inference_B,
      "Chosen: "+(row.pred ? row.pred+". "+row.chosen_interpretation : "Unparseable"),
      row.reply]){
   const paragraph=document.createElement("p");
   paragraph.textContent=line;
   question.append(paragraph);
  }
  panel.append(question);
 }
}
$("review").addEventListener("toggle",async ()=>{
 if(!$("review").open || !S.review)return;
 research ??= await (await fetch("api/research")).json();
 showResearch();
});
async function load(){S=await (await fetch("api/state")).json();$("who").textContent="· "+S.name;$("file").textContent="Saving to "+S.file;
 $("review").hidden=!S.review;ci=Math.max(0,firstTodo());render(true)}
function done(v){return S.clips[v].every(c=>S.labels[c.id])}
function firstTodo(){return S.order.findIndex(v=>!done(v))}
function render(newClip){const v=S.order[ci];
 if(newClip && $("review").open)showResearch();
 if(newClip){$("vid").src="video/"+encodeURIComponent(v);sel=Math.max(0,S.clips[v].findIndex(c=>!S.labels[c.id]))}
 $("clip").innerHTML=S.order.map((x,i)=>{const cs=S.clips[x],n=cs.filter(c=>S.labels[c.id]).length;
  return `<option value="${i}"${i==ci?" selected":""}>${n==cs.length?"✓ ":""}${x} (${n}/${cs.length})</option>`}).join("");
 const all=Object.values(S.clips).flat(),n=all.filter(c=>S.labels[c.id]).length,dc=S.order.filter(done).length;
 $("prog").textContent=`${n}/${all.length} claims · ${dc}/${S.order.length} clips`;$("barfill").style.width=(100*n/all.length)+"%";
 $("claims").innerHTML=S.clips[v].map((c,i)=>{const L=S.labels[c.id]||{};return `<div class="claim${i==sel?" sel":""}" data-i="${i}">
  <span class="num">${i+1}</span><span>${esc(c.text)}</span><div class="btns">
  ${["supported","contradicted"].map((l,k)=>`<button class="${l}${L.label==l?" on":""}" data-l="${l}">${k+1} ${l}</button>`).join("")}
  <input class="note" placeholder="note (optional)" value="${esc(L.note||"")}"></div></div>`}).join("");
 const el=document.querySelector(".claim.sel");if(el)el.scrollIntoView({block:"nearest"})}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c])}
async function save(id,label,note){const prev=S.labels[id];
 if(label)S.labels[id]={label,note:note??(prev?prev.note:"")};else delete S.labels[id];
 pending++;status();
 for(let t=0;t<5;t++){try{const r=await fetch("api/label",{method:"POST",headers:{"Content-Type":"application/json"},
   body:JSON.stringify({assertion_id:id,label:label||null,note:note??(prev?prev.note:"")})});if((await r.json()).ok){pending--;status();return}}
  catch(e){}await new Promise(r=>setTimeout(r,800*(t+1)))}
 pending--;$("status").className="err";$("status").textContent="NOT SAVED: is the server still running?"}
function status(){$("status").className="ok";$("status").textContent=pending?"saving…":"saved"}
function setLabel(i,l){const c=S.clips[S.order[ci]][i];const cur=S.labels[c.id];save(c.id,cur&&cur.label==l?null:l);
 const n=S.clips[S.order[ci]].length;if(!(cur&&cur.label==l)&&i<n-1)sel=i+1;render(false)}
function go(i){if(i<0||i>=S.order.length)return;ci=i;render(true)}
$("claims").addEventListener("click",e=>{const row=e.target.closest(".claim");if(!row)return;const i=+row.dataset.i;
 if(e.target.dataset.l)setLabel(i,e.target.dataset.l);else if(e.target.tagName!="INPUT"){sel=i;render(false)}});
$("claims").addEventListener("change",e=>{if(!e.target.classList.contains("note"))return;const i=+e.target.closest(".claim").dataset.i;
 const c=S.clips[S.order[ci]][i],cur=S.labels[c.id];if(!cur){alert("Pick a label first, then add the note.");e.target.value="";return}
 save(c.id,cur.label,e.target.value)});
$("clip").onchange=e=>go(+e.target.value);$("prev").onclick=()=>go(ci-1);$("next").onclick=()=>go(ci+1);
$("todo").onclick=()=>{const i=firstTodo();if(i<0)alert("All clips done!");else go(i)};
document.addEventListener("keydown",e=>{if(e.target.tagName=="INPUT"||e.target.tagName=="SELECT")return;const vid=$("vid"),n=S.clips[S.order[ci]].length;
 if(KEYS[e.key])setLabel(sel,KEYS[e.key]);else if(e.key=="0"){save(S.clips[S.order[ci]][sel].id,null);render(false)}
 else if(e.key=="ArrowDown"){sel=Math.min(n-1,sel+1);render(false)}else if(e.key=="ArrowUp"){sel=Math.max(0,sel-1);render(false)}
 else if(e.key==" "){vid.paused?vid.play():vid.pause()}else if(e.key=="r"){vid.currentTime=0;vid.play()}
 else if(e.key=="n")go(ci+1);else if(e.key=="p")go(ci-1);else return;e.preventDefault()});
window.addEventListener("beforeunload",e=>{if(pending){e.preventDefault();e.returnValue=""}});
load();
</script></body></html>"""

if __name__ == "__main__":
    main()
