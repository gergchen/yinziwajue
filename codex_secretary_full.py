"""codex_secretary_full.py - CodeX Secretary: full-featured Feishu AI assistant
Capabilities: shell commands, file read/write/search, Python execution, git, web fetch
Powered by MiMo v2.5-pro with function calling
"""
import json, subprocess, sys, os, re, time, urllib.request, urllib.error, glob as globmod
from datetime import datetime
from pathlib import Path

os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

# === Config ===
CHAT_ID = "oc_4ee0e7af1f09da8b74e99a4b00738190"
POLL_INTERVAL = 5
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
PROCESSED_FILE = DATA_DIR / "codex_secretary_processed.json"
PAYLOAD_FILE = DATA_DIR / "tmp_payload.json"
LOG_FILE = PROJECT_ROOT / "logs" / "codex_secretary.log"
MIMO_URL = "http://127.0.0.1:8788/v1/chat/completions"
MIMO_KEY = "sk-fe8d36854eb8400284ca3b55e92ce90a"
MIMO_MODEL = "mimo-v2.5-pro"
MAX_TOOL_OUTPUT = 3000
TOOL_TIMEOUT = 30
WORK_DIR = str(PROJECT_ROOT.parent.parent)  # D:\claude

SYSTEM_PROMPT = """你是「CodeX 秘书」，运行在用户 Windows 电脑上的全功能 AI 助手，通过飞书对话。

你拥有以下工具，可以真正执行操作：
- run_shell: 执行 PowerShell 命令（查文件、装软件、跑脚本等）
- read_file: 读取文件内容
- write_file: 写入/创建文件
- search_files: 按模式搜索文件
- search_in_files: 在文件中搜索文本（grep）
- run_python: 执行 Python 代码
- git操作: 查看状态、diff、log等

规则：
1. 用户需要你做事时，直接调用工具执行，不要只说"你可以做xxx"
2. 先给结论/结果，再解释
3. 输出简洁，超过2000字会截断
4. 不编造数据，工具返回什么就报告什么
5. 危险操作（删除文件、格式化等）前要确认
6. Windows 系统，shell 用 PowerShell 语法"""

# === Tools ===
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Execute a PowerShell command on Windows. Returns stdout+stderr. Use for: file ops, system info, install packages, run scripts, git commands, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "PowerShell command to execute"}
                },
                "required": ["command"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a text file. Returns first 500 lines.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path (absolute or relative to work dir)"},
                    "encoding": {"type": "string", "description": "File encoding", "default": "utf-8"}
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file. Creates parent dirs if needed.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path"},
                    "content": {"type": "string", "description": "Content to write"}
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Find files matching a glob pattern. Returns matching paths.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Glob pattern, e.g. '*.py' or '**/*.json'"},
                    "directory": {"type": "string", "description": "Root directory to search in", "default": "."}
                },
                "required": ["pattern"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_in_files",
            "description": "Search for text inside files (like grep). Returns matching lines with file paths.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Text to search for"},
                    "directory": {"type": "string", "description": "Directory to search in", "default": "."},
                    "pattern": {"type": "string", "description": "File pattern filter, e.g. '*.py'", "default": "*"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Execute Python code and return output. Use for data processing, calculations, analysis.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Python code to execute"}
                },
                "required": ["code"]
            }
        }
    }
]

def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    line = "[%s] %s" % (ts, msg)
    print(line, flush=True)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(str(LOG_FILE), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except: pass

# === Tool Execution ===
def execute_tool(name, args):
    try:
        if name == "run_shell":
            r = subprocess.run(args["command"], capture_output=True, shell=True, timeout=TOOL_TIMEOUT, cwd=WORK_DIR, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
            output = (r.stdout or b"").decode("utf-8", errors="replace") + (r.stderr or b"").decode("utf-8", errors="replace")
            if not output.strip(): output = "(no output, exit code: %d)" % r.returncode
            return output[:MAX_TOOL_OUTPUT]

        elif name == "read_file":
            p = Path(args["path"])
            if not p.is_absolute(): p = Path(WORK_DIR) / p
            enc = args.get("encoding", "utf-8")
            lines = p.read_text(encoding=enc).splitlines()[:500]
            return "\n".join(lines)[:MAX_TOOL_OUTPUT]

        elif name == "write_file":
            p = Path(args["path"])
            if not p.is_absolute(): p = Path(WORK_DIR) / p
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(args["content"], encoding="utf-8")
            return "Written %d bytes to %s" % (len(args["content"]), p)

        elif name == "search_files":
            d = args.get("directory", ".")
            if not Path(d).is_absolute(): d = str(Path(WORK_DIR) / d)
            matches = globmod.glob(str(Path(d) / args["pattern"]), recursive=True)
            return "\n".join(matches[:100])[:MAX_TOOL_OUTPUT] or "(no matches)"

        elif name == "search_in_files":
            d = args.get("directory", ".")
            if not Path(d).is_absolute(): d = str(Path(WORK_DIR) / d)
            pat = args.get("pattern", "*")
            cmd = 'Get-ChildItem -Path "%s" -Recurse -Filter "%s" -File | Select-String -Pattern "%s" | Select-Object -First 50 | ForEach-Object { "$($_.Path):$($_.LineNumber): $($_.Line.Trim())" }' % (
                d, pat, args["query"].replace('"', '`"'))
            r = subprocess.run(cmd, capture_output=True, shell=True, timeout=TOOL_TIMEOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
            return (r.stdout or b"").decode("utf-8", errors="replace")[:MAX_TOOL_OUTPUT] or "(no matches)"

        elif name == "run_python":
            r = subprocess.run([sys.executable, "-c", args["code"]], capture_output=True, timeout=TOOL_TIMEOUT, cwd=WORK_DIR, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
            output = (r.stdout or b"").decode("utf-8", errors="replace") + (r.stderr or b"").decode("utf-8", errors="replace")
            if not output.strip(): output = "(no output)"
            return output[:MAX_TOOL_OUTPUT]

        else:
            return "Unknown tool: %s" % name
    except subprocess.TimeoutExpired:
        return "ERROR: Command timed out after %ds" % TOOL_TIMEOUT
    except Exception as e:
        return "ERROR: %s" % str(e)[:500]

# === MiMo Chat with Tools ===
def chat_with_tools(user_message, history=None):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history[-10:])  # Last 10 messages for context
    messages.append({"role": "user", "content": user_message})

    for _ in range(5):  # Max 5 tool call rounds
        payload = json.dumps({
            "model": MIMO_MODEL, "messages": messages,
            "tools": TOOLS, "tool_choice": "auto",
            "max_tokens": 1500, "temperature": 0.2
        }).encode()
        req = urllib.request.Request(MIMO_URL, data=payload, headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer %s" % MIMO_KEY
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
        except Exception as e:
            return "AI\u5904\u7406\u5931\u8d25: %s" % e

        msg = data["choices"][0]["message"]
        messages.append(msg)

        if not msg.get("tool_calls"):
            return msg.get("content", "(\u65e0\u54cd\u5e94)")

        # Execute tool calls
        for tc in msg["tool_calls"]:
            fn = tc["function"]
            try:
                args = json.loads(fn["arguments"])
            except:
                args = {}
            log("Tool: %s(%s)" % (fn["name"], str(args)[:100]))
            result = execute_tool(fn["name"], args)
            log("Result: %s..." % str(result)[:100])
            messages.append({
                "role": "tool", "tool_call_id": tc["id"],
                "content": result
            })

    return "(\u8fbe\u5230\u6700\u5927\u5de5\u5177\u8c03\u7528\u8f6e\u6b21)"

# === Feishu ===
def load_processed():
    try:
        if PROCESSED_FILE.exists():
            return set(json.loads(PROCESSED_FILE.read_text(encoding="utf-8")))
    except: pass
    return set()

def save_processed(p):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_FILE.write_text(json.dumps(list(p)[-500:]), encoding="utf-8")

def get_messages():
    r = subprocess.run(
        "lark-cli im +chat-messages-list --as bot --chat-id %s --format json" % CHAT_ID,
        capture_output=True, encoding="utf-8", shell=True, timeout=15
    )
    try:
        return json.loads(r.stdout).get("data", {}).get("messages", [])
    except: return []

def reply_message(message_id, text):
    if len(text) > 4000: text = text[:3900] + "\n...(\u5df2\u622a\u65ad)"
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

# === Main ===
def main():
    log("=== CodeX Secretary Full v1 starting ===")
    log("Tools: %s" % ", ".join(t["function"]["name"] for t in TOOLS))
    log("Work dir: %s" % WORK_DIR)

    processed = load_processed()
    if not processed:
        for msg in get_messages():
            processed.add(msg.get("message_id", ""))
        save_processed(processed)
        log("Initialized with %d existing" % len(processed))
    else:
        log("Loaded %d processed" % len(processed))

    # Per-user conversation history
    history = {}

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
                sender = msg.get("sender", {}).get("id", "unknown")
                log("Got [%s]: %s" % (sender[:10], text[:80]))

                reply = chat_with_tools(text, history.get(sender))
                log("Reply: %s" % reply[:100])

                # Update history
                if sender not in history: history[sender] = []
                history[sender].append({"role": "user", "content": text})
                history[sender].append({"role": "assistant", "content": reply})
                if len(history[sender]) > 20: history[sender] = history[sender][-20:]

                reply_message(mid, reply)
                log("Sent!")
            save_processed(processed)
        except Exception as e:
            log("Error: %s" % e)
        time.sleep(POLL_INTERVAL)

if __name__ == "__main__": main()



