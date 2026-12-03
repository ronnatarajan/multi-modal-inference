"""Check the nonliteral subset by eye: clip on the left, its questions on the right, one key per label.

Each question was picked by keyword rules on its text (make_nonliteral.py), without anyone watching the clip.
For each one, watch the clip (with sound), read the cue and VIBE's correct answer, and decide whether the clip
really shows that the cue doesn't mean what it usually means:

  1 keep   it does: sarcasm (mocking smile, sarcastic tone) or a contradiction (sad smile, nervous laugh,
           a frown from concentration, not anger)
  2 drop   it doesn't: the cue means what it usually means, or nothing in the clip goes against it

Unsure: pick the closer one and say why in the note. If VIBE's answer looks wrong for the clip, write
"VIBE wrong" in the note.

Every click is appended to data/nonliteral/labels/review__<name>.jsonl and flushed at once; rerun the same
command to continue (the last label per question wins). Standard library only; doesn't touch the GPU.

    python3 data/nonliteral/review.py --name <your name>                 # all 105 questions
    python3 data/nonliteral/review.py --name <your name> --clips 1:40    # clips 1-40 in video_ids.txt order
    python3 data/nonliteral/review.py --name <your name> --split dev     # dev | english-heldout | chinese
"""
import argparse
import json
import os
import re
import secrets
import socket
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LABELS = {"keep", "drop"}


def load_questions():
    """Questions grouped by clip, clips in video_ids.txt order. vibe_task.jsonl and selection.jsonl line up."""
    tasks = [json.loads(line) for line in open(HERE / "vibe_task.jsonl")]
    sel = [json.loads(line) for line in open(HERE / "selection.jsonl")]
    assert len(tasks) == len(sel) and all(t["video"] == s["video"] for t, s in zip(tasks, sel))
    clips = {}
    for t, s in zip(tasks, sel):
        clips.setdefault(t["video"], []).append({
            "id": s["vibe_qid"], "split": s["split"], "reasons": s["reasons"], "fact": t["fact"],
            "A": t["inference_A"], "B": t["inference_B"], "answer": t["answer"]})
    order = [v for v in (HERE / "video_ids.txt").read_text().split() if v in clips]
    assert set(order) == set(clips)
    return order, clips


def load_labels(path):
    labels = {}
    if path.exists():
        for line in open(path):
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:  # half-written last line after a hard crash
                continue
            if rec.get("label") is None:
                labels.pop(rec["qid"], None)
            else:
                labels[rec["qid"]] = {"label": rec["label"], "note": rec.get("note", "")}
    return labels


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send_body(self, body, ctype, code=200):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def route(self):
            """Path with the secret prefix stripped, or None. The prefix keeps other cluster users out."""
            path = self.path.split("?")[0]
            prefix = "/" + state["token"]
            if path == prefix:  # no trailing slash: relative URLs would break, so redirect
                self.send_response(301)
                self.send_header("Location", path.split("/")[-1] + "/")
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
                self.send_body(PAGE.encode(), "text/html; charset=utf-8")
            elif path == "/api/state":
                self.send_body(json.dumps({"name": state["name"], "order": state["order"], "clips": state["clips"],
                                           "labels": state["labels"],
                                           "file": str(state["out"].relative_to(ROOT))}).encode(), "application/json")
            elif path.startswith("/video/"):
                self.send_video(path[len("/video/"):])
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def send_video(self, name):
            if name not in state["clips"]:  # only clips in the subset, no path tricks
                return self.send_error(HTTPStatus.NOT_FOUND)
            fp = HERE / "videos" / name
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
                qid, label, note = rec["qid"], rec.get("label"), str(rec.get("note", ""))[:2000]
                if qid not in state["ids"] or (label is not None and label not in LABELS):
                    raise ValueError(f"bad label record: {rec}")
            except Exception as e:
                return self.send_body(json.dumps({"ok": False, "error": str(e)}).encode(), "application/json", 400)
            line = json.dumps({"qid": qid, "video": state["ids"][qid], "label": label, "note": note,
                               "annotator": state["name"], "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
            with state["lock"]:
                with open(state["out"], "a") as f:
                    f.write(line + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                if label is None:
                    state["labels"].pop(qid, None)
                else:
                    state["labels"][qid] = {"label": label, "note": note}
            self.send_body(b'{"ok": true}', "application/json")

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="your name; labels go to labels/review__<name>.jsonl")
    ap.add_argument("--clips", default="", help="only clips A to B in video_ids.txt order, 1-based inclusive, e.g. 1:40")
    ap.add_argument("--split", choices=["dev", "english-heldout", "chinese"], help="only questions from this split")
    ap.add_argument("--port", type=int, default=8578)
    args = ap.parse_args()

    name = re.sub(r"[^A-Za-z0-9_-]", "_", args.name.strip().lower())
    order, clips = load_questions()
    if args.clips:
        a, b = (int(x) for x in args.clips.split(":"))
        order = order[a - 1:b]
    if args.split:
        order = [v for v in order if any(q["split"] == args.split for q in clips[v])]
        clips = {v: [q for q in clips[v] if q["split"] == args.split] for v in order}
    clips = {v: clips[v] for v in order}
    out = HERE / "labels" / f"review__{name}.jsonl"
    out.parent.mkdir(exist_ok=True)
    state = {"name": name, "order": order, "clips": clips, "out": out, "token": secrets.token_urlsafe(9),
             "ids": {q["id"]: v for v, qs in clips.items() for q in qs},
             "labels": load_labels(out), "lock": threading.Lock()}

    for port in range(args.port, args.port + 20):
        try:
            server = ThreadingHTTPServer(("0.0.0.0", port), make_handler(state))
            break
        except OSError:
            continue
    else:
        raise SystemExit(f"no free port in {args.port}-{args.port + 19}")
    done = sum(q in state["labels"] for q in state["ids"])
    print(f"{name}: {done}/{len(state['ids'])} questions on {len(order)} clips already labelled, "
          f"saving to {out.relative_to(ROOT)}")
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
<title>Nonliteral review</title>
<style>
:root{--bg:#f6f6f4;--panel:#fff;--text:#1d1d1b;--muted:#6b6b66;--line:#e2e2dd;--sel:#eef3ff;--selb:#5b7fd6;
--ok:#1f8a4c;--okbg:#e3f4ea;--bad:#c2352b;--badbg:#fbe6e4;--unc:#9a6b00;--uncbg:#fbf1d6;--sar:#7a3db8;--sarbg:#f0e6fa}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--panel:#1f1f1d;--text:#ececea;--muted:#9a9a94;--line:#33332f;
--sel:#232c40;--selb:#7d9ce6;--ok:#5cc78a;--okbg:#1c3326;--bad:#ef7d73;--badbg:#3a1f1c;--unc:#e0b54f;--uncbg:#3a3020;
--sar:#c39af0;--sarbg:#2e2340}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 system-ui,sans-serif}
header{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:10px 16px;border-bottom:1px solid var(--line);background:var(--panel)}
header b{font-size:15px}select,button,input{font:inherit;color:inherit}
select,button{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:5px 10px;cursor:pointer}
button:hover{border-color:var(--selb)}.grow{flex:1}.muted{color:var(--muted)}
#status{font-size:12px;padding:3px 8px;border-radius:10px}#status.ok{background:var(--okbg);color:var(--ok)}
#status.err{background:var(--badbg);color:var(--bad)}
main{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:16px;padding:16px;height:calc(100vh - 56px)}
@media (max-width:900px){main{grid-template-columns:1fr;height:auto}}
.left{display:flex;flex-direction:column;gap:8px;min-height:0}
video{width:100%;max-height:68vh;background:#000;border-radius:8px}
.right{overflow:auto;min-height:0;background:var(--panel);border:1px solid var(--line);border-radius:8px}
.q{padding:12px 14px;border-bottom:1px solid var(--line);border-left:3px solid transparent;cursor:pointer;display:flex;flex-direction:column;gap:6px}
.q.sel{background:var(--sel);border-left-color:var(--selb)}
.cue{font-weight:600}.tag{font-size:11px;color:var(--muted)}
.opt{padding:4px 8px;border-radius:6px;border:1px solid var(--line)}
.opt.right{border-color:var(--ok);background:var(--okbg)}.opt .who{font-size:11px;color:var(--muted);margin-right:6px}
.btns{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.btns button{padding:3px 9px;font-size:13px}
.btns button.on.keep{background:var(--okbg);color:var(--ok);border-color:var(--ok)}
.btns button.on.drop{background:var(--badbg);color:var(--bad);border-color:var(--bad)}
.note{flex:1;min-width:140px;background:transparent;border:1px solid var(--line);border-radius:6px;padding:3px 8px}
.keys{font-size:12px;color:var(--muted)}kbd{border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:0 4px;font-size:11px}
.bar{height:6px;background:var(--line);border-radius:3px;overflow:hidden;width:140px}.bar i{display:block;height:100%;background:var(--ok)}
</style></head><body>
<header><b>Nonliteral review</b><span class="muted" id="who"></span>
<button id="prev">&larr; Clip</button><select id="clip"></select><button id="next">Clip &rarr;</button>
<button id="todo">Next unfinished</button><span class="grow"></span>
<div class="bar"><i id="barfill"></i></div><span id="prog" class="muted"></span><span id="status" class="ok">saved</span></header>
<main><section class="left"><video id="vid" controls loop playsinline></video>
<div class="keys"><kbd>&uarr;</kbd><kbd>&darr;</kbd> question &nbsp; <kbd>1</kbd> keep &nbsp; <kbd>2</kbd> drop &nbsp;
<kbd>0</kbd> clear &nbsp; <kbd>Space</kbd> play/pause &nbsp; <kbd>r</kbd> replay &nbsp; <kbd>n</kbd>/<kbd>p</kbd> next/prev clip</div>
<div class="keys">Turn the sound on. Does the clip really show that the cue doesn't mean what it usually means, as the
<b>green</b> (VIBE's correct) answer says?<br>
<b>Keep</b>: yes, sarcasm (mocking smile, sarcastic tone) or a contradiction (sad smile, nervous laugh, frown from focus).
<b>Drop</b>: no, the cue means what it usually means, or nothing in the clip goes against it.<br>
Unsure: pick the closer one and say why in the note. If VIBE's answer looks wrong, write "VIBE wrong" in the note.</div>
<div class="keys" id="file"></div></section>
<section class="right" id="qs"></section></main>
<script>
const NAMES=["keep","drop"],KEYS={"1":0,"2":1};let S,ci=0,sel=0,pending=0;
const $=id=>document.getElementById(id);
async function load(){S=await (await fetch("api/state")).json();$("who").textContent="· "+S.name;$("file").textContent="Saving to "+S.file;
 ci=Math.max(0,firstTodo());render(true)}
function done(v){return S.clips[v].every(q=>S.labels[q.id])}
function firstTodo(){return S.order.findIndex(v=>!done(v))}
function render(newClip){const v=S.order[ci];
 if(newClip){$("vid").src="video/"+encodeURIComponent(v);sel=Math.max(0,S.clips[v].findIndex(q=>!S.labels[q.id]))}
 $("clip").innerHTML=S.order.map((x,i)=>{const qs=S.clips[x],n=qs.filter(q=>S.labels[q.id]).length;
  return `<option value="${i}"${i==ci?" selected":""}>${n==qs.length?"✓ ":""}${i+1}. ${x} (${n}/${qs.length})</option>`}).join("");
 const all=Object.values(S.clips).flat(),n=all.filter(q=>S.labels[q.id]).length,dc=S.order.filter(done).length;
 $("prog").textContent=`${n}/${all.length} questions · ${dc}/${S.order.length} clips`;$("barfill").style.width=(100*n/all.length)+"%";
 $("qs").innerHTML=S.clips[v].map((q,i)=>{const L=S.labels[q.id]||{};const opt=k=>`<div class="opt${q.answer==k?" right":""}">
   <span class="who">${k}${q.answer==k?" · VIBE correct":""}</span>${esc(q[k])}</div>`;
  return `<div class="q${i==sel?" sel":""}" data-i="${i}">
  <div class="tag">${esc(q.id)} · ${esc(q.split)} · picked for: ${esc(q.reasons.join(", "))}</div>
  <div class="cue">Cue: ${esc(q.fact)}</div>${opt("A")}${opt("B")}<div class="btns">
  ${NAMES.map((l,k)=>`<button class="${l}${L.label==l?" on":""}" data-l="${l}">${k+1} ${l}</button>`).join("")}
  <input class="note" placeholder="note (optional)" value="${esc(L.note||"")}"></div></div>`}).join("");
 const el=document.querySelector(".q.sel");if(el)el.scrollIntoView({block:"nearest"})}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c])}
async function save(id,label,note){const prev=S.labels[id];
 if(label)S.labels[id]={label,note:note??(prev?prev.note:"")};else delete S.labels[id];
 pending++;status();
 for(let t=0;t<5;t++){try{const r=await fetch("api/label",{method:"POST",headers:{"Content-Type":"application/json"},
   body:JSON.stringify({qid:id,label:label||null,note:note??(prev?prev.note:"")})});if((await r.json()).ok){pending--;status();return}}
  catch(e){}await new Promise(r=>setTimeout(r,800*(t+1)))}
 pending--;$("status").className="err";$("status").textContent="NOT SAVED: is the server still running?"}
function status(){$("status").className="ok";$("status").textContent=pending?"saving…":"saved"}
function setLabel(i,l){const q=S.clips[S.order[ci]][i];const cur=S.labels[q.id];save(q.id,cur&&cur.label==l?null:l);
 const n=S.clips[S.order[ci]].length;if(!(cur&&cur.label==l)&&i<n-1)sel=i+1;render(false)}
function go(i){if(i<0||i>=S.order.length)return;ci=i;render(true)}
$("qs").addEventListener("click",e=>{const row=e.target.closest(".q");if(!row)return;const i=+row.dataset.i;
 if(e.target.dataset.l)setLabel(i,e.target.dataset.l);else if(e.target.tagName!="INPUT"){sel=i;render(false)}});
$("qs").addEventListener("change",e=>{if(!e.target.classList.contains("note"))return;const i=+e.target.closest(".q").dataset.i;
 const q=S.clips[S.order[ci]][i],cur=S.labels[q.id];if(!cur){alert("Pick a label first, then add the note.");e.target.value="";return}
 save(q.id,cur.label,e.target.value)});
$("clip").onchange=e=>go(+e.target.value);$("prev").onclick=()=>go(ci-1);$("next").onclick=()=>go(ci+1);
$("todo").onclick=()=>{const i=firstTodo();if(i<0)alert("All clips done!");else go(i)};
document.addEventListener("keydown",e=>{if(e.target.tagName=="INPUT"||e.target.tagName=="SELECT")return;const vid=$("vid"),n=S.clips[S.order[ci]].length;
 if(e.key in KEYS)setLabel(sel,NAMES[KEYS[e.key]]);else if(e.key=="0"){save(S.clips[S.order[ci]][sel].id,null);render(false)}
 else if(e.key=="ArrowDown"){sel=Math.min(n-1,sel+1);render(false)}else if(e.key=="ArrowUp"){sel=Math.max(0,sel-1);render(false)}
 else if(e.key==" "){vid.paused?vid.play():vid.pause()}else if(e.key=="r"){vid.currentTime=0;vid.play()}
 else if(e.key=="n")go(ci+1);else if(e.key=="p")go(ci-1);else return;e.preventDefault()});
window.addEventListener("beforeunload",e=>{if(pending){e.preventDefault();e.returnValue=""}});
load();
</script></body></html>"""

if __name__ == "__main__":
    main()
