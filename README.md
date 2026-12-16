# AI 額度 iPhone 桌面小工具

在 iPhone 主畫面上直接看到 **Claude、Codex、Antigravity** 三個 AI 的額度：已用百分比、5 小時／每週額度、什麼時候重置，用到 80% 會變色提醒。

```
┌───────────────────────────────┐
│ AI 額度                    ⟳  │
│ Claude    Codex    Antigravity │
│ 11%       79%      13%         │
│ ▰▱▱▱▱     ▰▰▰▰▱    ▰▱▱▱▱      │
│ 3小時後   週五重置  週日重置    │
└───────────────────────────────┘
```

> ⚠️ 這是個人分享的非官方工具，與 Anthropic、OpenAI、Google 皆無關。請先讀完下方〈[警語與風險](#️-警語與風險)〉再使用。

---

## 運作原理

iPhone 小工具沒辦法自己讀到 AI 的額度，所以由**電腦負責查、Gist 負責轉交、手機負責顯示**：

```
Windows 電腦 (usage_push.py，每 5 分鐘)
   ├─ Claude      ← Claude Code 登入資料 + Anthropic 用量端點
   ├─ Codex       ← Codex CLI 內建 app-server
   └─ Antigravity ← 官方 Antigravity CLI：agy /usage
          │
          ▼  上傳 usage.json
   GitHub Gist（建議用 Secret gist）
          │
          ▼  每 15～60 分鐘讀一次
   iPhone 主畫面上的 Claude 小工具
```

三個查詢都**不會送出任何對話、不會消耗額度**。

---

## 需求與限制

### 手機端（Claude App 小工具）

| 項目 | 需求 |
|---|---|
| 系統版本 | **iOS / iPadOS 26.4 以上** |
| Claude App | **App Store 最新版**（舊版沒有小工具功能，更新後要開「新對話」才會出現） |
| 方案 | 小工具製作目前是 **Beta 功能**，開放給 Claude **Pro、Max、Ultra** 方案；Free 方案可能看不到 |
| 製作方式 | 小工具是在 **Claude App 的對話裡請 Claude 做出來**的，不是安裝 App；別人做好的小工具無法直接匯入，你要用本專案的程式碼請 Claude 幫你做一個 |

Claude 手機版小工具的已知限制：

- **更新頻率由 iOS 決定**：程式設定 15 分鐘，實際大約 15～60 分鐘才會更新一次。想馬上看，按小工具右上角的 ⟳。
- **不能推播通知**：額度用完不會跳通知，只會在小工具上變紅色。
- **染色／透明主畫面**：iOS 會把背景拿掉、只留單色文字，看不到彩色背景。
- **超大尺寸**：只有部分裝置與 iOS 27 以上才有，iPad 沒有這個尺寸。
- **第一次使用**要在卡片上按「允許」，讓小工具連到 `gist.githubusercontent.com`。
- 小工具只能讀**公開網址**，沒辦法讀你電腦或手機裡的檔案，所以才需要 Gist 轉交。

### 電腦端

| 項目 | 需求 |
|---|---|
| 系統 | Windows 10 / 11（程式用到 Windows 專屬設定，Mac／Linux 需自行修改） |
| Python | 3.10 以上，並安裝 `requests` |
| Claude | 已安裝並登入 **Claude Code**（Pro / Max 訂閱帳號） |
| Codex | 已安裝並用 ChatGPT 帳號登入 **Codex CLI** |
| Antigravity | 已安裝並登入 **Antigravity CLI（`agy`）** |
| 電腦要開著 | 關機時資料不會更新，小工具會顯示「電腦 X 前更新」 |

不需要三個都有：缺哪個，小工具上那一格就顯示「尚未接上」。

---

## 安裝步驟

### 1. 建立 Gist

1. 到 <https://gist.github.com> 建立新 Gist。
2. 檔名填 `usage.json`，內容打 `{}`。
3. 按 **Create secret gist**（建議用 Secret，不會被搜尋到，見〈警語〉）。
4. 記下網址最後那串英數字，這是 **Gist ID**。

### 2. 建立只能改 Gist 的 token

1. 到 GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate new token。
2. Account permissions 裡只把 **Gists** 設為 **Read and write**，其他都不要給。
3. 產生後立刻複製。**不要貼到任何地方，也不要寫進程式或 commit。**

### 3. 在電腦設定環境變數

PowerShell：

```powershell
setx GIST_ID "你的GistID"
setx GITHUB_TOKEN "你的token"
```

設定完**關掉 PowerShell 重開**才會生效。

### 4. 安裝三個 CLI 並登入

- Claude Code：開一次 `claude` 並登入。
- Codex CLI：開一次 `codex` 並用 ChatGPT 帳號登入。
- Antigravity CLI：

  ```powershell
  irm https://antigravity.google/cli/install.ps1 | iex
  ```

  重開 PowerShell，輸入 `agy` 用 Google 帳號登入，完成後 `/exit`。

### 5. 試跑上傳程式

```powershell
pip install requests
python pc\usage_push.py --once
```

看到類似這行就成功了：

```
11:27:39 已上傳： Claude 5 小時 11%, 每週 9% | Codex 5 小時 0%, 每週 79% | Antigravity Gemini 每週 12.5%, ...
```

再到你的 Gist 頁面重新整理，確認內容已更新。資料格式可參考 [`docs/usage.example.json`](docs/usage.example.json)。

### 6. 開機自動在背景執行

把下面的路徑換成你放 `usage_push.py` 的位置：

```powershell
$s = (New-Object -ComObject WScript.Shell).CreateShortcut("$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\usage_push.lnk")
$s.TargetPath = (Get-Command pythonw).Source
$s.Arguments = 'C:\你的路徑\usage_push.py'
$s.Save()
Start-Process pythonw C:\你的路徑\usage_push.py
```

要停止：工作管理員結束 `pythonw.exe`，並刪除「啟動」資料夾裡的捷徑。

### 7. 在 Claude App 做出小工具

1. 打開 [`widget/widget.js`](widget/widget.js)，把第 2 行網址裡的 `<你的GitHub帳號>` 和 `<你的GistID>` 換成你自己的。
2. 在 iPhone 的 Claude App 開一個**新對話**，上傳這個 `widget.js`，跟 Claude 說：

   > 請用這份程式碼幫我做一個 iPhone 桌面小工具，資料來源是我的 Gist。

3. 做好後：主畫面長按 → 編輯 → 加入小工具 → 選 **Claude** → 選尺寸 → 長按小工具 →「編輯小工具」選「AI 額度」。
4. 卡片出現「允許」時按允許。

> Claude 在製作時會自動檢查版面，可能會微調程式碼，這是正常的。

### 8.（選用）在 Apple Watch 錶面上看

Claude App 的小工具不支援 Apple Watch；能讀 JSON 的錶面 App 不是要付費，就是要 watchOS 10 以上。這裡用 **Apple 內建的「行事曆」** 繞過去：電腦每 5 分鐘把額度寫成 iCloud 行事曆裡的「一個正在進行的活動」，錶面上的「行事曆」複雜功能就會直接顯示它。

```
11:08 更新 C32 X79 A25
```

- C = Claude、X = Codex、A = Antigravity，數字是該 AI 用最多的那一項（%）
- 前面的時間是**資料時間**（錶面自動顯示活動開始時間；iPhone 開「24 小時制」就不會有「上午／下午」）
- 點一下會打開活動，備註裡有完整的 5 小時／每週數字
- **免費、不用裝任何 App**，Series 3（watchOS 8）實測可用；iCloud 推送，約 1～5 分鐘跟上電腦

**設定步驟：**

1. 到 <https://account.apple.com> →「登入與安全性」→「**App 專用密碼**」→ 產生一組，名稱填「AI 額度」。
2. 在電腦設定環境變數，設定完重開 PowerShell：

   ```powershell
   setx ICLOUD_USER "你的AppleID@email"
   setx ICLOUD_APP_PASSWORD "xxxx-xxxx-xxxx-xxxx"
   pip install caldav
   ```

3. 執行 `python usage_push.py --once`，看到「**iCloud 行事曆已更新**」就成功了。程式會自動在 iCloud 建立一個叫「AI 額度」的行事曆，裡面永遠只有一個活動，不會越寫越多。
4. 手錶換一個有「長條」複雜功能的錶面，例如「**實用**」（下方那一條）或「**模組化**」（中間大格），選「**行事曆**」。最方便的設定方式：iPhone「Watch」App →「錶面圖庫」。
5. 如果 iPhone 行事曆裡看不到，到行事曆列表確認 iCloud 底下的「AI 額度」有打勾。

**沒設定 `ICLOUD_USER`／`ICLOUD_APP_PASSWORD` 就不會碰 iCloud**，手機小工具照常運作。不想用了：刪掉這兩個環境變數，再到 iPhone 行事曆刪除「AI 額度」行事曆即可。

<details>
<summary>其他方式：不用 App 專用密碼</summary>

- **訂閱行事曆**：上傳程式也會在 Gist 放一份 `ai-quota.ics`。iPhone「設定 → App → 行事曆 → 行事曆帳號 → 加入帳號 → 已訂閱的行事曆」填 `https://gist.githubusercontent.com/<你的GitHub帳號>/<你的GistID>/raw/ai-quota.ics`。不用密碼，但多久重抓由 iOS 決定，實測常慢 30～60 分鐘。
- **捷徑**：Gist 也有一份 `watch.txt`。iPhone「捷徑」做一個「URL → 取得 URL 內容 → 顯示結果」的捷徑，打開「在 Apple Watch 上顯示」，再放到錶面複雜功能。要點一下才會抓最新數字。

</details>

---

## 常見問題

| 狀況 | 原因與處理 |
|---|---|
| 小工具上出現錯誤訊息 | 先在電腦執行 `python usage_push.py --once`，看是哪一個 AI 失敗、錯誤訊息是什麼，再對照下面幾列處理 |
| 某個 AI 顯示「—」或錯誤 | 多半是登入過期：Claude 開一次 Claude Code；Antigravity 在終端機打 `agy` 重新登入；Codex 開一次 `codex` |
| Antigravity 顯示「需要登入 agy」 | agy 的登入過期了。為了不讓電腦一直跳出瀏覽器，背景程式失敗一次後就會停止呼叫 agy。處理：在終端機打 `agy` 完成登入後 `/exit`，再執行一次 `python usage_push.py --once`，成功後背景就會自動恢復 |
| 顯示「電腦 X 前更新」 | 電腦關機、睡眠或背景程式沒在跑 |
| 數字跟電腦上差幾分鐘 | Gist raw 網址有約 5 分鐘快取，加上 iOS 更新間隔 |
| Claude 顯示「已重置」但沒有新數字 | 用量端點暫時被限流（HTTP 429），稍後會恢復 |

---

## ⚠️ 警語與風險

**使用本專案即表示你理解並自行承擔以下風險。本專案以「現狀」提供，不提供任何保證。**

1. **非官方工具**
   本專案與 Anthropic、OpenAI、Google 無任何關係，也未經其認可。Claude、Codex、Antigravity 為各公司的商標，本專案未使用其 logo。

2. **使用非公開的 API，可能隨時失效**
   - Claude 的用量查詢使用 `api.anthropic.com/api/oauth/usage`，這**不是官方公開文件化的 API**，Anthropic 改版就可能失效，也曾出現持續回傳 429 限流的情況。
   - Codex 的 `app-server` 查詢同樣可能因 CLI 更新而改變。
   - 使用非公開端點是否符合各服務的使用條款，請**自行確認**。若有疑慮，請只使用官方提供的方式查看額度。

3. **程式會讀取你的登入資料**
   上傳程式會在**你自己的電腦上**讀取 Claude Code 的登入憑證（`~/.claude/.credentials.json`），只用來向 Anthropic 查詢用量，**不會上傳到 Gist 或任何其他地方**。請只在你自己信任的電腦上執行，並在使用前自行閱讀原始碼。

4. **GitHub token 保管**
   - token 請只給 **Gists 讀寫權限**，並設定到期日。
   - **絕對不要**把 token 寫進程式、截圖、貼到社群或 commit 到 GitHub。外流請立刻到 GitHub 撤銷。

5. **額度資料會放在網路上**
   - Gist 的內容是**知道網址的人都看得到**的。Secret gist 不會被搜尋到，但不是加密的私人資料。
   - 內容只有百分比與重置時間，不含帳號或 token，但仍代表你的使用習慣。不想被看到就不要分享 Gist 網址。

6. **資料可能不準或延遲**
   小工具顯示的數字可能延遲 5～60 分鐘，或因查詢失敗而停在舊資料。**請以各服務官方介面顯示的額度為準**，不要只依賴本工具判斷是否會超量。

7. **Apple ID 的 App 專用密碼（只有用手錶功能才需要）**
   - App 專用密碼可以存取你 iCloud 的**行事曆、聯絡人等資料**，權限比 GitHub token 大。只存在你自己電腦的環境變數裡，程式只用它改寫「AI 額度」這一個行事曆。
   - **絕對不要**分享或 commit。不用了、或懷疑外流，請立刻到 account.apple.com 撤銷。
   - 不想冒這個風險，就用上面「其他方式」裡的訂閱行事曆或捷徑。

8. **背景程式**
   上傳程式會開機自動在背景常駐執行，並定期啟動 `codex`、`agy` 子程序。如果電腦效能或資安政策（例如公司電腦）不允許，請不要安裝。

---

## 檔案結構

```
.
├── README.md              本教學
├── pc/usage_push.py       電腦端：查額度並上傳到 Gist（選用：寫入 iCloud 行事曆給手錶）
├── widget/widget.js       手機端：小工具程式碼（需換成你的 Gist 網址）
├── docs/usage.example.json  Gist 資料格式範例
└── .gitignore             避免把金鑰推上 GitHub
```
