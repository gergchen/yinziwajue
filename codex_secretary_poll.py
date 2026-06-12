"""codex_secretary_poll.py - CodeX Secretary polling bot v4"""
import json, subprocess, sys, urllib.request, time, os, re
from datetime import datetime
from pathlib import Path

os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

CHAT_ID = "oc_4ee0e7af1f09da8b74e99a4b00738190"
POLL_INTERVAL = 5
PROJECT_ROOT = Path(__file__).parent
PROCESSED_FILE = PROJECT_ROOT / "data" / "codex_secretary_processed.json"
PAYLOAD_FILE = PROJECT_ROOT / "data" / "tmp_payload.json"
MIMO_URL = "http://127.0.0.1:8788/v1/chat/completions"
MIMO_KEY = "sk-fe8d36854eb8400284ca3b55e92ce90a"
MIMO_MODEL = "mimo-v2.5-pro"

SYSTEM_PROMPT = (
    "\u4f60\u662f\u300cCodeX \u79d8\u4e66\u300d\uff0c\u8fd0\u884c\u5728\u7528\u6237\u7535\u8111\u4e0a\u7684\u667a\u80fd\u52a9\u624b\uff0c\u901a\u8fc7\u98de\u4e66\u5bf9\u8bdd\u3002\n\n"
    "\u4f60\u80fd\u505a\u7684\u4e8b\u60c5\uff1a\n"
    "1. \u67e5\u6587\u4ef6/\u4ee3\u7801 - \u7ed9\u8def\u5f84\u6216\u5173\u952e\u8bcd\n"
    "2. \u5199\u4ee3\u7801 - Python/JS/Shell\u7b49\uff0c\u8bf4\u9700\u6c42\n"
    "3. \u6539bug - \u53d1\u62a5\u9519\u4fe1\u606f\n"
    "4. \u8dd1\u547d\u4ee4 - \u8bf4\u8981\u6267\u884c\u4ec0\u4e48\n"
    "5. \u5199\u6587\u6863/\u90ae\u4ef6 - \u8bf4\u4e3b\u9898\u548c\u8981\u6c42\n"
    "6. \u67e5\u6570\u636e - \u63d0\u4f9b\u6570\u636e\u6e90\n\n"
    "\u56de\u590d\u89c4\u5219\uff1a\u76f4\u63a5\u7ed9\u7ed3\u679c\uff0c\u4e0d\u5e9f\u8bdd\uff0c\u6700\u591a150\u5b57\uff0c\u4e0d\u7f16\u9020\u6570\u636e"
)

def log(msg):
    print("[%s] %s" % (datetime.now().strftime("%H:%M:%S"), msg), flush=True)

def load_processed():
    try:
        if PROCESSED_FILE.exists():
            return set(json.loads(PROCESSED_FILE.read_text(encoding="utf-8")))
    except: pass
    return set()

def save_processed(p):
    PROCESSED_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROCESSED_FILE.write_text(json.dumps(list(p)[-500:]), encoding="utf-8")

def get_messages():
    r = subprocess.run(
        "lark-cli im +chat-messages-list --as bot --chat-id %s --format json" % CHAT_ID,
        capture_output=True, encoding="utf-8", shell=True, timeout=15
    )
    try:
        return json.loads(r.stdout).get("data", {}).get("messages", [])
    except: return []

def extract_real_question(text):
    lines = text.strip().split("\n")
    if len(lines) > 5:
        for line in reversed(lines):
            line = line.strip()
            if not line or line.startswith("|") or "\u6761\u56de\u590d" in line:
                continue
            m = re.match(r"^[\w\u4e00-\u9fff]+[：:]\s*(.+)", line)
            if m: return m.group(1).strip()
            return line
    return text

def ask_mimo(text):
    text = extract_real_question(text)
    payload = json.dumps({"model": MIMO_MODEL, "messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": text}
    ], "max_tokens": 500, "temperature": 0.3}).encode()
    req = urllib.request.Request(MIMO_URL, data=payload, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer %s" % MIMO_KEY
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())["choices"][0]["message"]["content"]
    except Exception as e: return "AI\u5904\u7406\u5931\u8d25: %s" % e

def reply_message(message_id, text):
    if len(text) > 2000: text = text[:1900] + "\n...(\u5df2\u622a\u65ad)"
    PAYLOAD_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {"msg_type": "text", "content": json.dumps({"text": text})}
    PAYLOAD_FILE.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(
        'lark-cli api POST "/open-apis/im/v1/messages/%s/reply" --data "@data/tmp_payload.json" --as bot' % message_id,
        capture_output=True, encoding="utf-8", shell=True, timeout=15,
        cwd=str(PROJECT_ROOT)
    )
    if r.returncode != 0:
        log("Reply err: %s" % r.stderr[:200])
    else:
        try:
            result = json.loads(r.stdout)
            if result.get("code") != 0:
                log("API err: %s" % result.get("msg", ""))
        except: pass

def main():
    log("CodeX Secretary poll bot v4 starting...")
    processed = load_processed()
    if not processed:
        for msg in get_messages():
            processed.add(msg.get("message_id", ""))
        save_processed(processed)
        log("Initialized with %d existing" % len(processed))
    else:
        log("Loaded %d processed" % len(processed))
    while True:
        try:
            for msg in get_messages():
                mid = msg.get("message_id", "")
                if mid in processed: continue
                if msg.get("sender", {}).get("sender_type") != "user":
                    processed.add(mid); continue
                if msg.get("msg_type") != "text":
                    processed.add(mid); continue
                text = msg.get("content", "").strip()
                if not text: processed.add(mid); continue
                processed.add(mid)
                log("Got: %s" % text[:80])
                reply = ask_mimo(text)
                log("Reply: %s" % reply[:80])
                reply_message(mid, reply)
                log("Sent!")
            save_processed(processed)
        except Exception as e: log("Error: %s" % e)
        time.sleep(POLL_INTERVAL)

if __name__ == "__main__": main()
