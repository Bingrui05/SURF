#!/usr/bin/env python3
"""GuestLecture v8 服务端 — 纯翻译 (Qwen2.5-7B)，不做 ASR"""
import os, json, threading, re
from collections import deque, OrderedDict

from flask import Flask, jsonify
from flask_sock import Sock
from transformers import AutoTokenizer, AutoModelForCausalLM, TextIteratorStreamer
import torch
from modelscope import AutoModelForCausalLM as MSModelForCausalLM
from modelscope import AutoTokenizer as MSTokenizer

# ========== 模型 ==========
MODEL_PATH = "/root/.cache/modelscope/hub/models/qwen/Qwen2.5-7B-Instruct"
print("[加载] Qwen2.5-7B ...")
tokenizer = MSTokenizer.from_pretrained(MODEL_PATH, trust_remote_code=True)
llm_model = MSModelForCausalLM.from_pretrained(
    MODEL_PATH, device_map="auto", torch_dtype=torch.float16, trust_remote_code=True)
llm_model.eval()
print("[加载] Qwen2.5-7B OK")

# ========== 词库 ==========
CULTURAL_TERMS = {}
tp = os.path.join(os.path.dirname(__file__), "cultural_terms.json")
if os.path.exists(tp):
    with open(tp, "r", encoding="utf-8") as f:
        CULTURAL_TERMS = json.load(f)
    print(f"[词库] {len(CULTURAL_TERMS)} 词")

translated = OrderedDict()
MAX_HISTORY = 60


def find_terms(text):
    m = []
    for t, i in CULTURAL_TERMS.items():
        if t in text:
            tr = i.get("translation", "")
            if "OMIT" in tr:
                continue  # 脏话仅过滤，不在前端展示
            m.append({"term": t, "translation": tr,
                      "explanation": i.get("explanation", "")})
    return m


def sanitize(text):
    for t, i in CULTURAL_TERMS.items():
        if t in text:
            tr = i.get("translation", "")
            for tag in ["RACIAL SLUR", "DEROGATORY", "LOADED TERM", "OMIT"]:
                if tag in tr:
                    text = text.replace(t, "（不当用语，已过滤）")
                    break
    return text


def term_hint(text):
    h = []
    for t, i in CULTURAL_TERMS.items():
        if t in text:
            h.append(f'"{t}" -> {i.get("explanation", "")}')
    return "\n".join(h) if h else None


def clean_output(text):
    text = text.strip()
    for p in [
        "English:", "Translation:", "翻译:", "英文:",
        "Here is the translation:", "The translation is:",
        "Sure,", "Sure.", "Alright,", "OK,", "Of course,",
    ]:
        if text.lower().startswith(p.lower()):
            text = text[len(p):].strip()
    text = re.sub(r'[一-鿿]+', '', text)
    for marker in [
        "\n\nNote:", "\n\nExplanation:", "\n\n(",
        "\n\n---", "\n\n【", "\nNote:", "\nExplanation:",
        "\n\n(Note", "\n\nHere", "\n\nI hope",
    ]:
        idx = text.find(marker)
        if idx > 0:
            text = text[:idx]
    return text.strip('"\'""''*·•- ')


def build_prompt(chinese_text):
    th = term_hint(chinese_text)
    term_block = f"Cultural hints:\n{th}\n\n" if th else ""
    system = (
        "You are a simultaneous interpreter at a Chinese university guest lecture. "
        "Translate Chinese to English.\n\n"
        "RULES (follow strictly):\n"
        "1. Output ONLY the English - no Chinese, no pinyin, no notes.\n"
        "2. Natural, fluent English for international students.\n"
        "3. For idioms, use the natural English equivalent (NOT literal).\n"
        "4. ONE concise English sentence.\n"
        "5. No parentheses, no explanations, no meta-commentary.\n"
        "6. If input contains censored placeholder like （不当用语，已过滤）, "
        "translate the surrounding content naturally without repeating the profanity. "
        "Never output swear words, slurs, or vulgar language."
    )
    user = f"{term_block}Chinese: {chinese_text}\nEnglish:"
    msgs = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    return tokenizer.apply_chat_template(msgs, tokenize=False,
                                         add_generation_prompt=True)


# ========== 翻译 FIFO ==========
tlock = threading.Lock()
tqueue = deque()
tbusy = False


def do_translate(ws, msg_id, chinese):
    global tbusy
    safe = sanitize(chinese)
    prompt = build_prompt(safe)
    inp = tokenizer([prompt], return_tensors="pt").to(llm_model.device)

    streamer = TextIteratorStreamer(tokenizer, skip_prompt=True,
                                     skip_special_tokens=True)
    gen_kwargs = dict(
        **inp,
        max_new_tokens=128,
        temperature=0.6,
        top_p=0.9,
        do_sample=True,
        repetition_penalty=1.15,
        streamer=streamer,
        eos_token_id=tokenizer.eos_token_id,
        pad_token_id=tokenizer.pad_token_id,
    )

    threading.Thread(target=llm_model.generate, kwargs=gen_kwargs,
                     daemon=True).start()

    keywords = find_terms(chinese)
    if keywords:
        print(f"[KW] 发现: {keywords}", flush=True)
    full = ""
    ws.send(json.dumps({"type": "eng_start", "id": msg_id, "chinese": chinese,
                        "keywords": keywords}, ensure_ascii=False))
    try:
        for tok in streamer:
            if tok.strip() in ("<|im_end|>", "<|endoftext|>", "<|im_start|>"):
                break
            full += tok
            ws.send(json.dumps({"type": "eng_tok", "token": tok,
                                "id": msg_id, "chinese": chinese},
                               ensure_ascii=False))
    except Exception as e:
        print(f"[stream] {e}")

    cleaned = clean_output(full)
    final = cleaned if cleaned else full.strip()
    ws.send(json.dumps({"type": "eng_end", "english": final,
                        "id": msg_id, "chinese": chinese},
                       ensure_ascii=False))
    print(f"[翻译] {final}")

    translated[chinese] = final
    if len(translated) > MAX_HISTORY:
        translated.popitem(last=False)

    with tlock:
        if tqueue:
            nxt_id, nxt = tqueue.popleft()
            threading.Thread(target=do_translate, args=(ws, nxt_id, nxt),
                             daemon=True).start()
        else:
            tbusy = False


# ========== Flask + WebSocket ==========
app = Flask(__name__)
sock = Sock(app)

@sock.route('/stream')
def stream(ws):
    global tbusy
    try:
        while True:
            data = ws.receive()
            if not isinstance(data, str):
                continue
            try:
                msg = json.loads(data)
            except:
                continue

            if msg.get("type") != "translate":
                continue

            chinese = msg.get("chinese", "").strip()
            if not chinese or len(chinese) < 2:
                continue

            msg_id = msg.get("id", "")

            with tlock:
                if tbusy:
                    if chinese not in [x[1] for x in tqueue] and len(tqueue) < 8:
                        tqueue.append((msg_id, chinese))
                else:
                    tbusy = True
                    threading.Thread(target=do_translate,
                                     args=(ws, msg_id, chinese),
                                     daemon=True).start()
    except Exception as e:
        print(f"[WS] 断开: {e}")


@app.route('/test', methods=['GET'])
def test():
    return jsonify({"status": "ok"})


if __name__ == '__main__':
    print("=" * 50)
    print("  GuestLecture v8  翻译服务  ws://0.0.0.0:8765/stream")
    print("  Qwen2.5-7B  |  FIFO翻译队列8")
    print("=" * 50)
    app.run(host='0.0.0.0', port=8765, debug=False)
