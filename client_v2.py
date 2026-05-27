#!/usr/bin/env python3
"""GuestLecture v7 客户端 — 本地ASR(0延迟) + 服务端Qwen7B翻译"""
import json, os, sys, time, threading, asyncio
os.environ["TQDM_DISABLE"] = "1"
import numpy as np
import sounddevice as sd
from flask import Flask, send_from_directory, make_response
import websocket
import websockets
from funasr import AutoModel

SERVER_WS = "ws://39.106.76.68:8765/stream"
SAMPLE_RATE = 16000
PORT = 5000
WS_PORT = 5005

# ========== 本地 ASR 模型 ==========
print("[加载] 本地 Paraformer-zh (高精度) + VAD + 标点 ...")
asr_model = AutoModel(
    model="iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
    vad_model="iic/speech_fsmn_vad_zh-cn-16k-common-pytorch",
    punc_model="iic/punc_ct-transformer_zh-cn-common-vocab272727-pytorch",
    disable_update=True,
    device="cpu")
print("[加载] 本地 Paraformer OK")

# ========== 加载词库 (客户端本地关键词匹配) ==========
CULTURAL_TERMS = {}
term_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cultural_terms.json')
if os.path.exists(term_path):
    with open(term_path, "r", encoding="utf-8") as f:
        CULTURAL_TERMS = json.load(f)
    print(f"[词库] {len(CULTURAL_TERMS)} 词 (客户端)")
else:
    print("[词库] 未找到 cultural_terms.json")

def find_terms_local(text):
    """在客户端本地匹配文化词，不依赖服务端"""
    m = []
    for t, i in CULTURAL_TERMS.items():
        if t in text:
            tr = i.get("translation", "")
            if "OMIT" in tr:
                continue
            m.append({"term": t, "translation": tr,
                      "explanation": i.get("explanation", "")})
    return m

# ========== WebSocket 到服务器 ==========
ws_server = None
ws_lock = threading.Lock()

# ========== 浏览器 WebSocket (asyncio) ==========
browser_clients = set()
bloop = None

async def browser_handler(websocket):
    browser_clients.add(websocket)
    print(f"[WS-H] 浏览器连接 ({len(browser_clients)} 在线)", flush=True)
    try:
        async for _ in websocket:
            pass
    finally:
        browser_clients.discard(websocket)
        print(f"[WS-H] 浏览器断开 ({len(browser_clients)} 在线)", flush=True)

async def browser_server():
    global bloop
    bloop = asyncio.get_running_loop()
    for attempt in range(6):
        try:
            async with websockets.serve(browser_handler, "0.0.0.0", WS_PORT,
                                        reuse_address=True):
                print(f"[WS-H] 浏览器WS绑定端口{WS_PORT}成功", flush=True)
                await asyncio.Future()
        except (OSError, asyncio.TimeoutError) as e:
            print(f"[WS-H] 端口{WS_PORT}绑定失败(尝试{attempt+1}/6): {e}", flush=True)
            if attempt < 5:
                wait = 1.2 ** attempt
                print(f"[WS-H] {wait:.1f}s后重试...", flush=True)
                await asyncio.sleep(wait)
            else:
                raise

def broadcast(msg):
    global browser_clients, bloop
    data = json.dumps(msg, ensure_ascii=False)
    n = len(browser_clients)
    print(f"[BC] clients={n} msg_keys={list(msg.keys())}", flush=True)
    for ws in list(browser_clients):
        try:
            asyncio.run_coroutine_threadsafe(ws.send(data), bloop)
        except Exception as e:
            print(f"[BC-ERR] {e}", flush=True)

app = Flask(__name__)

# ========== 翻译请求 ==========
trans_id = 0
last_translate_time = 0
MIN_TRANSLATE_INTERVAL = 0  # 不跳过任何句子，全部发送

def send_translate(chinese):
    global trans_id, last_translate_time
    now = time.time()
    if now - last_translate_time < MIN_TRANSLATE_INTERVAL:
        print(f"[跳过] 距上次发送仅{now - last_translate_time:.1f}s，跳过: {chinese[:20]}...", flush=True)
        return
    last_translate_time = now
    trans_id += 1
    # 实际发送时才建占位卡片，确保翻译回来有地方更新
    broadcast({"chinese": chinese, "translation": "..."})
    with ws_lock:
        try:
            if ws_server and ws_server.sock and ws_server.sock.connected:
                ws_server.send(json.dumps({
                    "type": "translate",
                    "id": str(trans_id),
                    "chinese": chinese,
                }, ensure_ascii=False))
        except: pass

# ========== 服务端消息 ==========
stream_buf = ""

def on_message(ws, raw):
    global stream_buf
    try:
        msg = json.loads(raw)
        t = msg.get("type", "")

        if t == "eng_start":
            stream_buf = ""
            kw = msg.get("keywords", [])
            print(f"[KW-IN] 收到keywords: {kw}", flush=True)
            if kw:
                broadcast({"keywords": kw})
                print(f"[KW-IN] 已broadcast", flush=True)

        elif t == "eng_tok":
            stream_buf += msg.get("token", "")
            broadcast({
                "chinese": msg.get("chinese", ""),
                "translation": stream_buf,
                "keywords": msg.get("keywords", []),
            })

        elif t == "eng_end":
            final = msg.get("english", "")
            if final:
                broadcast({
                    "chinese": msg.get("chinese", ""),
                    "translation": final,
                    "keywords": msg.get("keywords", []),
                })
            print(f"[英文] {final}")
            stream_buf = ""

    except Exception as e:
        print(f"[msg] {e}")

def on_error(ws, e):
    print(f"[WS] err: {e}")

def on_close(ws, s, m):
    print("[WS] 断开，5s重连...")
    time.sleep(5)
    connect_ws()

def on_open(ws):
    print("[WS] 已连接")

def connect_ws():
    global ws_server
    with ws_lock:
        if ws_server:
            try: ws_server.close()
            except: pass
        ws_server = websocket.WebSocketApp(
            SERVER_WS, on_message=on_message,
            on_error=on_error, on_close=on_close, on_open=on_open)
    threading.Thread(target=ws_server.run_forever, daemon=True).start()

# ========== 本地 ASR ==========
audio_buf = b''
alock = threading.Lock()
sent_texts = {}
last_partial = ""
asr_busy = False
ASR_CTX = 16000 * 2 * 6       # 6s 窗口
PROCESS_INTERVAL = 0.4        # 0.4s 轮询
MAX_BUF = 16000 * 2 * 12

def is_dup(text):
    text = text.strip()
    if len(text) < 2:
        return True
    now = time.time()
    for old, ts in list(sent_texts.items()):
        if now - ts > 10.0:
            del sent_texts[old]
        elif text == old:
            return True
        elif len(text) < len(old) and text in old:
            return True
        elif len(old) < len(text) and old in text:
            del sent_texts[old]
            return False
    return False

def asr_worker():
    global last_partial, asr_busy
    while True:
        time.sleep(PROCESS_INTERVAL)

        if asr_busy:
            continue

        with alock:
            if len(audio_buf) < SAMPLE_RATE * 2 * 0.4:
                continue
            buf = audio_buf[-ASR_CTX:] if len(audio_buf) > ASR_CTX else audio_buf[:]

        asr_busy = True
        audio_np = np.frombuffer(buf, dtype=np.int16).astype(np.float32) / 32768.0

        try:
            r = asr_model.generate(input=audio_np,
                                   sentence_timestamp=False)
        except Exception as e:
            print(f"[ASR-ERR] {e}")
            asr_busy = False
            continue
        asr_busy = False

        if not r:
            continue

        texts = [x["text"].strip() for x in r
                 if "text" in x and x["text"].strip()]
        if not texts:
            continue

        completed = texts[:-1]
        current = texts[-1] if texts else ""

        for text in completed:
            if is_dup(text):
                continue
            sent_texts[text] = time.time()
            kw = find_terms_local(text)
            broadcast({"chinese": text, "keywords": kw})
            if kw:
                print(f"[KW-本地] {[k['term'] for k in kw]}", flush=True)
            print(f"[ASR] {text}")
            last_partial = ""
            send_translate(text)

        if current and len(current.strip()) >= 1:
            cur = current.strip()
            if cur[-1] in "。！？":
                if not is_dup(cur):
                    sent_texts[cur] = time.time()
                    kw = find_terms_local(cur)
                    broadcast({"chinese": cur, "keywords": kw})
                    if kw:
                        print(f"[KW-本地] {[k['term'] for k in kw]}", flush=True)
                    print(f"[ASR] {cur}")
                    last_partial = ""
                    send_translate(cur)
            elif cur != last_partial:
                last_partial = cur
                kw_partial = find_terms_local(cur)
                broadcast({"chinese": cur, "partial": True, "keywords": kw_partial})
                if kw_partial:
                    print(f"[KW-本地→] {[k['term'] for k in kw_partial]}", flush=True)
                print(f"[ASR→] {cur}")

# ========== 录音 ==========
def audio_loop():
    global audio_buf
    print("[录音] 16kHz int16 → 本地ASR")
    chunk = int(SAMPLE_RATE * 0.3)

    st = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype='int16',
                        blocksize=chunk)
    st.start()
    while True:
        data, _ = st.read(chunk)
        with alock:
            audio_buf += data.tobytes()
            if len(audio_buf) > MAX_BUF:
                audio_buf = audio_buf[-MAX_BUF:]

@app.route('/')
def index():
    resp = make_response(send_from_directory(
        os.path.dirname(os.path.abspath(__file__)), 'index.html'))
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = '0'
    return resp

if __name__ == '__main__':
    print("=" * 50)
    print(f"  v7 本地ASR → {SERVER_WS}  web→localhost:{PORT} (WS:{WS_PORT})")
    print("=" * 50)
    connect_ws()
    time.sleep(1)
    threading.Thread(target=asr_worker, daemon=True).start()
    threading.Thread(target=audio_loop, daemon=True).start()
    # asyncio 浏览器 WebSocket 服务
    threading.Thread(target=lambda: asyncio.run(browser_server()), daemon=True).start()
    app.run(host='0.0.0.0', port=PORT, debug=False)
