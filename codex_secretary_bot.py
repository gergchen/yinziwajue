"""codex_secretary_bot.py - CodeX Secretary bot using lark-cli events"""
import json, subprocess, sys, urllib.request
from datetime import datetime

MIMO_URL = "http://127.0.0.1:8788/v1/chat/completions"
MIMO_KEY = "sk-fe8d36854eb8400284ca3b55e92ce90a"
MIMO_MODEL = "mimo-v2.5-pro"

SYSTEM_PROMPT = (
    "你是一个智能助手，通过飞书为用户提供帮助。"
    "简洁回答，最多200字。先给结论，再补充说明。"
    "绝对禁止编造数据。"
)

def ask_mimo(text):
    payload = json.dumps({
        "model": MIMO_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "max_tokens": 500,
        "temperature": 0.3,
    }).encode()
    req = urllib.request.Request(MIMO_URL, data=payload, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer %s" % MIMO_KEY,
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        return "⚠️ AI 处理失败: %s" % e

def reply_message(message_id, text):
    if len(text) > 2000:
        text = text[:1900] + "\n...(已截断)"
    cmd = 'lark-cli im +messages-reply --as bot "%s" --text "%s"' % (
        message_id, text.replace('"', '\\"').replace("\n", "\\n")[:500]
    )
    subprocess.run(cmd, capture_output=True, timeout=15, shell=True)

def send_message(user_id, text):
    if len(text) > 2000:
        text = text[:1900] + "\n...(已截断)"
    cmd = 'lark-cli im +messages-send --as bot --user-id "%s" --text "%s"' % (
        user_id, text.replace('"', '\\"').replace("\n", "\\n")[:500]
    )
    subprocess.run(cmd, capture_output=True, timeout=15, shell=True)

def main():
    ts = datetime.now().strftime("%H:%M:%S")
    print("[%s] CodeX Secretary bot starting..." % ts, flush=True)

    proc = subprocess.Popen(
        'lark-cli event consume im.message.receive_v1 --as bot --quiet',
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", shell=True
    )

    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue

        msg = event.get("message", {})
        if msg.get("message_type") != "text":
            continue

        content = msg.get("content", "{}")
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except:
                continue
        user_text = content.get("text", "").strip()
        if not user_text:
            continue

        sender_id = event.get("sender_id", "")
        message_id = msg.get("message_id", "")
        ts = datetime.now().strftime("%H:%M:%S")
        print("[%s] Got: %s" % (ts, user_text[:80]), flush=True)

        reply = ask_mimo(user_text)
        ts = datetime.now().strftime("%H:%M:%S")
        print("[%s] Reply: %s" % (ts, reply[:80]), flush=True)

        if message_id:
            reply_message(message_id, reply)
        elif sender_id:
            send_message(sender_id, reply)

if __name__ == "__main__":
    main()

