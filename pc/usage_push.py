"""
AI 額度上傳器：把 Claude、Codex、Antigravity 的額度，每 5 分鐘上傳到 GitHub Gist，給 iPhone 桌面小工具讀。

需要的環境變數（不要把值寫進程式）：
  GITHUB_TOKEN  只勾 Gists「Read and write」權限的 Fine-grained token
  GIST_ID       你的 Gist 網址最後那串英數字

  python usage_push.py            一直跑（開機自動跑的就是這個）
  python usage_push.py --once     只上傳一次，看結果

資料來源：
  Claude     ：Claude Code 的登入資料 + Anthropic 用量端點（非官方公開 API，可能失效）
  Codex      ：Codex CLI 內建的 app-server（account/rateLimits/read）
  Antigravity：官方 Antigravity CLI 的 `agy -p /usage --output-format json`
三者都不送任何對話，不會消耗額度。

（選用）Apple Watch 錶面：直接寫進 iCloud 行事曆，iCloud 會推送到 iPhone 和手錶，約 1～5 分鐘。
  需要再設定兩個環境變數，並 pip install caldav：
  ICLOUD_USER          你的 Apple ID（email）
  ICLOUD_APP_PASSWORD  在 account.apple.com 產生的「App 專用密碼」（不是你的 Apple ID 密碼）
  沒設定這兩個就不會碰 iCloud。
"""
import datetime, json, os, queue, shutil, subprocess, sys, threading, time
from pathlib import Path

import requests

GIST_ID = os.environ.get("GIST_ID", "")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
EVERY = 300          # 每幾秒上傳一次
SLOW_EVERY = 600     # Claude、Codex、Antigravity 每 10 分鐘才真的查一次：避免被限流，也少開子程序
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def kill_tree(proc):
    """關掉子程序「連同它自己開的所有子程序」。只用 proc.kill() 會留下孫程序，越積越多、吃光記憶體。"""
    if proc.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
        else:
            proc.kill()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        try:
            if pipe:
                pipe.close()
        except Exception:
            pass
_cache = {}


def iso_to_epoch(s):
    if not s:
        return None
    try:
        return int(datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def cached(key, every, fetch):
    """每 every 秒最多真的查一次；查失敗時沿用上次成功的結果。"""
    c = _cache.setdefault(key, {"t": 0, "value": None})
    if c["value"] and time.time() - c["t"] < every:
        return c["value"], None
    try:
        value = fetch()
        c.update(t=time.time(), value=value)
        return value, None
    except Exception as e:
        return c["value"], str(e)[:100]


def entry(name, key, every, fetch):
    value, err = cached(key, every, fetch)
    return value or {"name": name, "updated": None, "windows": [], "error": err}


# ---------------- Claude ----------------
CLAUDE_LABELS = [("five_hour", "5 小時"), ("seven_day", "每週"),
                 ("seven_day_opus", "每週 Opus"), ("seven_day_sonnet", "每週 Sonnet")]


def claude():
    cred = json.loads((Path.home() / ".claude" / ".credentials.json").read_text(encoding="utf-8"))
    oauth = cred.get("claudeAiOauth") or {}
    token = oauth.get("accessToken")  # 只在本機使用，只送給 Anthropic，不會上傳到 Gist
    if not token:
        raise RuntimeError("找不到 Claude Code 登入資料，請先登入 Claude Code")
    if oauth.get("expiresAt") and oauth["expiresAt"] / 1000 < time.time():
        raise RuntimeError("Claude 登入已過期，開一次 Claude Code 就會續期")
    r = requests.get("https://api.anthropic.com/api/oauth/usage", timeout=15, headers={
        "Authorization": f"Bearer {token}", "anthropic-beta": "oauth-2025-04-20"})
    if r.status_code != 200:
        raise RuntimeError(f"Claude 用量查詢失敗 HTTP {r.status_code}")
    data = r.json()
    windows = [{"name": label, "used": round(p["utilization"], 1), "reset": iso_to_epoch(p.get("resets_at"))}
               for key, label in CLAUDE_LABELS
               if isinstance(p := data.get(key), dict) and isinstance(p.get("utilization"), (int, float))]
    if not windows:
        raise RuntimeError("Claude 用量回傳沒有資料")
    return {"name": "Claude", "updated": int(time.time()), "windows": windows, "error": None}


# ---------------- Codex ----------------
def codex_exe():
    found = shutil.which("codex")
    if found:
        return found
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    for d in (local / "Programs/OpenAI/Codex/bin", local / "OpenAI/Codex/bin"):
        bins = list(d.glob("codex.exe")) + list(d.glob("*/codex.exe"))
        if bins:
            return str(max(bins, key=lambda p: p.stat().st_mtime))
    raise RuntimeError("找不到 codex，請確認 Codex CLI 已安裝並登入")


def codex():
    proc = subprocess.Popen([codex_exe(), "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    inbox = queue.Queue()

    def reader():
        for line in proc.stdout:
            try:
                inbox.put(json.loads(line))
            except json.JSONDecodeError:
                pass
        inbox.put(None)

    threading.Thread(target=reader, daemon=True).start()

    def send(msg):
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()

    def wait(req_id, limit=15):
        end = time.monotonic() + limit
        while True:
            msg = inbox.get(timeout=max(0.1, end - time.monotonic()))
            if msg is None:
                raise RuntimeError("Codex app-server 已結束")
            if isinstance(msg, dict) and msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError("Codex 無法取得額度（請確認已用 ChatGPT 帳號登入 Codex CLI）")
                return msg.get("result") or {}

    try:
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "ai_quota_widget", "title": "AI Quota Widget", "version": "1.0.0"}}})
        wait(1)
        send({"method": "initialized"})
        send({"id": 2, "method": "account/rateLimits/read"})
        result = wait(2)
    finally:
        kill_tree(proc)

    names = {300: "5 小時", 1440: "每日", 10080: "每週"}
    group = result.get("rateLimits") or {}
    windows = []
    for slot in ("primary", "secondary"):
        d = group.get(slot) or {}
        if isinstance(d.get("usedPercent"), (int, float)):
            mins = d.get("windowDurationMins")
            windows.append({"name": names.get(mins, f"{mins} 分鐘" if mins else slot),
                            "used": d["usedPercent"], "reset": d.get("resetsAt")})
    if not windows:
        raise RuntimeError("Codex 回傳沒有額度資料")
    return {"name": "Codex", "updated": int(time.time()), "windows": windows, "error": None}


# ---------------- Antigravity ----------------
def agy_exe():
    found = shutil.which("agy")
    if found:
        return found
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
    if local.is_file():
        return str(local)
    raise RuntimeError("找不到 agy，請先安裝 Antigravity CLI")


# agy 沒登入時會自己打開瀏覽器要你登入。為了不讓背景程式一直開瀏覽器：
# 只要失敗一次，就留下這個記號檔，之後背景執行時完全不再呼叫 agy，
# 直到你手動跑一次 `python usage_push.py --once` 成功為止（成功會自動刪掉記號）。
AGY_NEEDS_LOGIN = Path.home() / ".ai_quota_agy_needs_login"
AGY_LOGIN_HINT = "需要登入 agy"  # 小工具上顯示的字，要短：處理方法見 README 常見問題
INTERACTIVE = "--once" in sys.argv


def antigravity():
    if AGY_NEEDS_LOGIN.exists() and not INTERACTIVE:
        raise RuntimeError(AGY_LOGIN_HINT)  # 背景執行：不碰 agy，不會開瀏覽器
    env = {**os.environ, "AGY_CLI_DISABLE_AUTO_UPDATE": "true"}
    try:
        proc = subprocess.Popen([agy_exe(), "-p", "/usage", "--output-format", "json"], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=env, text=True,
                                encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        try:
            stdout, _ = proc.communicate(timeout=45)
        finally:
            kill_tree(proc)  # 逾時或結束都確實收乾淨
        data = json.loads(stdout)
        if str(data.get("status", "SUCCESS")).upper() != "SUCCESS":
            raise ValueError(data.get("status"))
    except (subprocess.TimeoutExpired, json.JSONDecodeError, ValueError):
        AGY_NEEDS_LOGIN.write_text("agy 需要登入", encoding="utf-8")
        raise RuntimeError(AGY_LOGIN_HINT) from None
    AGY_NEEDS_LOGIN.unlink(missing_ok=True)
    groups = ((data.get("command") or {}).get("data") or {}).get("groups") or []
    short = {"Gemini Models": "Gemini", "Claude and GPT models": "Claude+GPT"}
    win = {"5h": "5 小時", "weekly": "每週"}
    windows = []
    for g in groups:
        gname = short.get(g.get("name"), str(g.get("name") or "模型")[:12])
        for b in g.get("buckets") or []:
            frac = b.get("remaining_fraction")
            if isinstance(frac, (int, float)):
                windows.append({"name": f"{gname} {win.get(b.get('window'), b.get('window') or '')}".strip(),
                                "used": round((1 - frac) * 100, 1), "reset": iso_to_epoch(b.get("reset_time"))})
    if not windows:
        raise RuntimeError("agy 回傳裡沒有額度資料")
    windows.sort(key=lambda w: -w["used"])  # 用最多的排前面
    return {"name": "Antigravity", "updated": int(time.time()), "windows": windows, "error": None}


# ---------------- 行事曆活動的備註文字 ----------------
def watch_text(data):
    """寫在行事曆活動備註裡的完整數字：每個 AI 兩行，手錶小螢幕也放得下。"""
    short = {"5 小時": "5h", "每週": "週"}
    lines = []
    for a in data["ais"]:
        lines.append(a["name"])
        if a["windows"]:
            parts = []
            for w in a["windows"][:2]:
                name = w["name"]
                for k, v in short.items():
                    name = name.replace(k, v)
                parts.append(f"{name.replace(' ', '')} {round(w['used'])}%")
            lines.append(" " + " · ".join(parts))
        else:
            lines.append(" " + str(a["error"] or "沒有資料"))
    lines.append(datetime.datetime.now().strftime("%H:%M") + " 更新")
    return "\n".join(lines)


# ---------------- 行事曆（給 Apple Watch 錶面的「行事曆」複雜功能看） ----------------
CAL_SPAN = 90 * 60  # 活動長度：從現在到 90 分鐘後。電腦關機太久，活動過期就自己消失，不會留著舊數字


def compact(data):
    """C12 X79 A26：每個 AI 取用量最多的那一項百分比。"""
    letters = {"Claude": "C", "Codex": "X", "Antigravity": "A"}
    parts = []
    for a in data["ais"]:
        used = [w["used"] for w in a["windows"]]
        parts.append(letters.get(a["name"], a["name"][:1]) + (str(round(max(used))) if used else "–"))
    return " ".join(parts)


def calendar_ics(data):
    def stamp(t):
        return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    now = int(time.time())
    start = now - now % 60 - 60  # 從 1 分鐘前開始，確保它是「正在進行」的活動
    detail = watch_text(data).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    return "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ai-quota-widget//TW", "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT", "UID:ai-quota-now@ai-quota-widget", f"DTSTAMP:{stamp(now)}", f"SEQUENCE:{now}",
        f"DTSTART:{stamp(start)}", f"DTEND:{stamp(start + CAL_SPAN)}",
        f"SUMMARY:更新 {compact(data)}", f"DESCRIPTION:{detail}", "TRANSP:TRANSPARENT",
        "END:VEVENT", "END:VCALENDAR", ""])


ICLOUD_USER = os.environ.get("ICLOUD_USER", "")
ICLOUD_PASS = os.environ.get("ICLOUD_APP_PASSWORD", "")
ICLOUD_CAL = "AI 額度"  # iCloud 上專門放這個活動的行事曆，沒有會自動建立
ICLOUD_UID = "ai-quota-now@ai-quota-widget"
_icloud = {"cal": None}


def icloud_calendar():
    if _icloud["cal"] is not None:
        return _icloud["cal"]
    import caldav  # pip install caldav
    client = caldav.DAVClient(url="https://caldav.icloud.com", username=ICLOUD_USER, password=ICLOUD_PASS)
    principal = client.principal()
    def name_of(c):
        return c.get_display_name() if hasattr(c, "get_display_name") else c.name
    cal = next((c for c in principal.calendars() if name_of(c) == ICLOUD_CAL), None)
    if cal is None:
        cal = principal.make_calendar(name=ICLOUD_CAL)
    _icloud["cal"] = cal
    return cal


def icloud_push(data):
    """把同一個活動（固定 UID）覆蓋更新，行事曆裡永遠只有一個「C30 X79 A28」。"""
    if not ICLOUD_USER or not ICLOUD_PASS:
        return None
    ics = calendar_ics(data)
    try:
        cal = icloud_calendar()
        try:
            ev = cal.event_by_uid(ICLOUD_UID)
            ev.data = ics
            ev.save()
        except Exception:
            cal.save_event(ics)
        return "iCloud 行事曆已更新"
    except Exception as e:
        _icloud["cal"] = None  # 下次重新連線
        msg = str(e)
        if "401" in msg or "Unauthorized" in msg:
            msg = "Apple ID 或 App 專用密碼不對"
        return "iCloud 行事曆更新失敗：" + msg[:100]


# ---------------- 上傳 ----------------
def push():
    if not GIST_ID or not TOKEN:
        raise RuntimeError("請先設定環境變數 GIST_ID 和 GITHUB_TOKEN")
    data = {"at": int(time.time()), "ais": [
        entry("Claude", "claude", SLOW_EVERY, claude),
        entry("Codex", "codex", SLOW_EVERY, codex),
        entry("Antigravity", "ag", SLOW_EVERY, antigravity),
    ]}
    r = requests.patch(f"https://api.github.com/gists/{GIST_ID}", timeout=15,
                       headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json"},
                       json={"files": {"usage.json": {"content": json.dumps(data, ensure_ascii=False)}}})
    r.raise_for_status()
    summary = " | ".join(
        f"{a['name']} " + (", ".join(f"{w['name']} {w['used']:g}%" for w in a["windows"][:4]) or str(a["error"]))
        for a in data["ais"])
    print(datetime.datetime.now().strftime("%H:%M:%S"), "已上傳：", summary)
    cal_status = icloud_push(data)
    if cal_status:
        print("   ", cal_status)


STARTUP_DELAY = 120  # 開機後先等 2 分鐘，讓網路和登入狀態準備好，避免一開機就查失敗


if __name__ == "__main__":
    once = INTERACTIVE
    if not once:
        time.sleep(STARTUP_DELAY)
    while True:
        try:
            push()
        except Exception as e:
            print("上傳失敗：", e)
        if once:
            break
        time.sleep(EVERY)
