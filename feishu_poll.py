"""feishu_poll.py — Feishu polling-based message receiver
Polls Feishu API every 5 seconds for new messages.
"""
import sys, json, time, urllib.request, urllib.error
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).parent))

PROJECT_ROOT = Path(__file__).parent
USER_CHAT_ID = "oc_bbf77b36b3927bc383c27d6cf4410fea"
USER_OPEN_ID = "ou_4c09d98a7f692b6ee73ebeb476e35b47"
POLL_INTERVAL = 5
MAX_MESSAGE_AGE_SEC = 120  # Only process messages from last 2 minutes
PROCESSED_FILE = PROJECT_ROOT / "data" / "processed_msgs.json"
LOG_FILE = PROJECT_ROOT / "logs" / "feishu_poll.log"


def log(msg):
    from datetime import datetime
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = "[%s] %s" % (ts, msg)
    print(line, flush=True)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(str(LOG_FILE), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except:
        pass


def load_processed():
    try:
        if PROCESSED_FILE.exists():
            return set(json.loads(PROCESSED_FILE.read_text(encoding="utf-8")))
    except:
        pass
    return set()


def save_processed(processed):
    PROCESSED_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROCESSED_FILE.write_text(json.dumps(list(processed)[-500:]), encoding="utf-8")


def get_token():
    import feishu_bot
    return feishu_bot.get_tenant_token()


def get_messages(token, chat_id):
    url = "https://open.feishu.cn/open-apis/im/v1/messages?container_id_type=chat&container_id=%s&page_size=20&sort_type=ByCreateTimeDesc" % chat_id
    req = urllib.request.Request(url, headers={"Authorization": "Bearer %s" % token})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read()).get("data", {}).get("items", [])


def process_message(msg_id, text):
    from feishu_bot import dispatch_tool, ask_mimo, reply_message
    log("Processing: %s" % text[:80])
    
    tool_result = dispatch_tool(text)
    if tool_result:
        reply = tool_result
        log("  Tool -> %s" % reply[:80])
    else:
        reply = ask_mimo(text)
        log("  LLM -> %s" % reply[:80])
    
    reply_message(msg_id, reply)
    log("  Reply sent!")


def main():
    log("=== Feishu Poll Bot Starting ===")
    log("Chat: %s" % USER_CHAT_ID)
    log("Poll interval: %ds" % POLL_INTERVAL)
    
    # Record startup time - only process messages newer than this
    startup_ts = int(time.time() * 1000)  # Feishu uses milliseconds
    log("Startup ts: %d (skip older msgs)" % startup_ts)
    
    processed = load_processed()
    log("Loaded %d processed messages" % len(processed))
    
    token = get_token()
    token_time = time.time()
    
    cycle = 0
    while True:
        try:
            if time.time() - token_time > 1800:
                token = get_token()
                token_time = time.time()
            
            messages = get_messages(token, USER_CHAT_ID)
            new_count = 0
            
            for msg in messages:
                msg_id = msg.get("message_id", "")
                if msg_id in processed:
                    continue
                
                # Skip messages older than bot startup
                try:
                    msg_time = int(msg.get("create_time", "0"))
                except (ValueError, TypeError):
                    msg_time = 0
                if msg_time > 0 and msg_time < startup_ts:
                    processed.add(msg_id)
                    continue
                
                sender_id = msg.get("sender", {}).get("id", "")
                sender_type = msg.get("sender", {}).get("sender_type", "")
                
                # Skip non-user messages (bot's own replies)
                if sender_type != "user":
                    processed.add(msg_id)
                    continue
                
                if msg.get("msg_type") != "text":
                    processed.add(msg_id)
                    continue
                
                try:
                    content = json.loads(msg.get("body", {}).get("content", "{}"))
                    text = content.get("text", "").strip()
                except:
                    text = ""
                
                if not text:
                    processed.add(msg_id)
                    continue
                
                new_count += 1
                processed.add(msg_id)  # Mark BEFORE processing to prevent retry loop
                try:
                    process_message(msg_id, text)
                except Exception as e:
                    log("Process error: %s" % str(e)[:100])
            
            save_processed(processed)
            
            if new_count > 0:
                log("Processed %d new messages" % new_count)
            
            cycle += 1
            if cycle % 60 == 0:
                log("Poll cycle %d, %d total processed" % (cycle, len(processed)))
            
        except Exception as e:
            log("Error: %s" % e)
        
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
