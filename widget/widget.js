// 把下一行的 <你的GitHub帳號> 和 <你的GistID> 換成你自己的。
const URL_ = "https://gist.githubusercontent.com/<你的GitHub帳號>/<你的GistID>/raw/usage.json";
const NAMES = ["Claude", "Codex", "Antigravity"];

const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const FORMATS = new Map(), formatOf = (locale, options) => { const key = locale + JSON.stringify(options); if (!FORMATS.has(key)) FORMATS.set(key, new Intl.DateTimeFormat(locale, options)); return FORMATS.get(key); };
const system = ({ ground = { light: "#FFFFFF", dark: "#1F1F1F" }, well = { light: "#F4F4F4", dark: "#2C2C2C" }, ink = { light: "#1A1A1A", dark: "#EFEFEF" }, gray = { light: "#1A1A1AB3", dark: "#EFEFEFB3" }, accent = ink, muted = { light: "#1A1A1A9E", dark: "#EFEFEF8C" } } = {}) => {
  const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: ink, lineLimit: 1, ...o });
  return { ground, well, ink, gray, accent, muted, t, second: (s, font = 15, o = {}) => t(s, font, "regular", { color: gray, ...o }),
    round: (icon, label, action, args, o = {}) => Button({ action, args }, Icon(icon, { label, font: 17, color: gray, width: 32, height: 32, ...o })),
    root: { containerBackground: { linear: [ground, ground] }, tint: accent, color: ink, lineGap: 3, padding: 4, ...FULL } }; };
const { ink, gray, muted, accent, t, second, round, root } = system({ ground: "#121318", ink: "#FFFFFF", gray: "#FFFFFFB3", muted: "#FFFFFF8C", accent: "#7A9BFF" });
// The background fuses the three: a warm Claude ember at the top left, a Codex green at the top right, an Antigravity blue along the bottom, all deep enough for white words.
const GROUND = { mesh: ["#4A2417", "#1B1519", "#0E3329", "#20161A", "#121318", "#10241F", "#191C44", "#15173A", "#1E1748"] };
// Each AI's meter in its own color; amber and red still mean near the end and used up.
const COLORS = { Claude: "#E8916F", Codex: "#3FCF9F", Antigravity: "#7A9BFF" };
const WARN = "#FFB547", FULLC = "#FF7A7A", TRACK = { color: ink, opacity: 0.14 };
const LEFT = { maxWidth: "infinity", frameAlign: "leading" };

widget = {
  layout: 2,
  initialState: { at: 0, ais: [] },
  refreshMinutes: 15,
  async load(ctx) {
    const r = await fetch(URL_);
    if (!r.ok) throw new Error("HTTP " + r.status + " for usage gist: " + (await r.text()).slice(0, 200));
    const j = await r.json();
    if (!j || !Array.isArray(j.ais)) throw new Error("bad shape for usage gist");
    ctx.state.at = typeof j.at === "number" ? j.at * 1000 : 0;
    ctx.state.ais = j.ais.filter(a => a && a.name).map(a => ({
      name: String(a.name), updated: typeof a.updated === "number" ? a.updated * 1000 : 0, error: a.error ? String(a.error) : "",
      windows: (Array.isArray(a.windows) ? a.windows : []).filter(w => w && typeof w.used === "number").map(w => ({ name: String(w.name || ""), used: w.used, reset: typeof w.reset === "number" ? w.reset * 1000 : 0 })),
    }));
  },
  leftOut: { small: ["refresh"] },
  actions: { async refresh(ctx) { await widget.load(ctx); } },
  render(ctx) {
    const W = ctx.width, H = ctx.height, f = ctx.family, now = ctx.now, cw = W - 40;
    const ago = ms => { const m = Math.max(0, Math.round((now - ms) / 60000)); return m < 60 ? m + " 分鐘前" : m < 1440 ? Math.round(m / 60) + " 小時前" : Math.round(m / 1440) + " 天前"; };
    const until = ms => { const m = Math.round((ms - now) / 60000); return m < 60 ? m + " 分鐘後重置" : m < 1440 ? Math.round(m / 60) + " 小時後重置" : formatOf(ctx.locale, { weekday: "short", timeZone: ctx.timeZone }).format(new Date(ms)) + " 重置"; };
    const at = (ms, wd) => formatOf(ctx.locale, { weekday: wd ? "short" : undefined, hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: ctx.timeZone }).format(new Date(ms));
    // One window: its share, color and words. A window whose reset is past has no known value.
    const win = (w, own) => { const gone = w.reset && w.reset <= now, u = gone ? null : Math.min(100, Math.max(0, w.used));
      return { ...w, u, color: u == null ? muted : u >= 100 ? FULLC : u >= 80 ? WARN : own, pct: u == null ? "—" : Math.round(u) + "%", when: gone ? "已重置" : u >= 100 ? "用完了" : w.reset ? until(w.reset) : "",
        short: gone ? "已重置" : u >= 100 ? "用完了" : w.reset ? until(w.reset).replace(" 重置", "").replace("後重置", "後") : "" }; };
    const ais = NAMES.map(n => ctx.state.ais.find(a => a.name === n) || { name: n, windows: [], error: ctx.state.at ? "尚未接上" : "" }).map(a => {
      const ws = a.windows.map(w => win(w, COLORS[a.name] || accent)), main = ws.reduce((m, w) => (w.u ?? -1) > (m ? m.u ?? -1 : -2) ? w : m, null);
      const old = a.updated && now - a.updated > 6 * 3600000 ? ago(a.updated) + "的資料" : "";
      return { ...a, ws, main, old, note: !main ? (a.error || "等待資料") : main.when };
    });
    const offline = ctx.state.at && now - ctx.state.at > 30 * 60000 ? "電腦 " + ago(ctx.state.at) + "更新" : "";
    // The motif: 1 meter for each window, a capsule that fills with the used share.
    const bar = (w, width, h = 8) => ZStack({ align: "leading", width, height: h, clip: "capsule", label: w ? "已用 " + w.pct : "沒有資料" },
      Capsule({ fill: TRACK, width, height: h }), w && w.u > 0 ? Rectangle({ fill: w.color, width: Math.max(h, width * w.u / 100), height: h, accentable: true }) : null);
    const again = round("arrow-clockwise", "重新整理", "refresh", {}, { frameAlign: "trailing" });
    const base = { ...root, containerBackground: GROUND, align: "leading", spacing: 0 };

    if (f === "small") return VStack({ ...base, spacing: 0, frameAlign: "top" }, ais.map((a, i) => VStack({ align: "leading", spacing: 6, maxWidth: "infinity", padding: { top: i ? 12 : 0 } },
      HStack({ spacing: 4, maxWidth: "infinity" }, t(a.name, 15, "semibold", LEFT), t(a.main ? a.main.pct : "—", 15, "bold", { color: a.main && a.main.u >= 80 ? a.main.color : a.main ? ink : muted, fixedSize: true })),
      bar(a.main, cw))));

    if (f === "medium") { const colW = (cw - 24) / 3;
      return VStack(base, HStack({ height: 32, maxWidth: "infinity" }, t("AI 額度", 15, "semibold", LEFT), offline ? second(offline, 13, { fixedSize: true, color: WARN }) : null, again),
        HStack({ spacing: 12, align: "top" }, ais.map(a => VStack({ align: "leading", spacing: 6, width: colW },
          VStack({ align: "leading", spacing: 0 }, second(a.name, 15, { width: colW, frameAlign: "leading" }),
            t(a.main ? a.main.pct : "—", 28, "bold", { color: a.main && a.main.u >= 80 ? a.main.color : ink, contentTransition: "numericText", accentable: true })),
          bar(a.main, colW), second(a.old ? "舊資料" : a.note, 13, { width: colW, frameAlign: "leading", color: a.old ? WARN : gray }))))); }

    // large and extraLarge: a block for each AI, with a meter for each of its windows.
    const xl = f === "extraLarge", headH = 32, gap = xl ? 16 : 12, blockH = xl ? 80 : 64, leftW = xl ? 110 : 96, rightW = cw - leftW - 12;
    // The left column holds the name and the hero: the most used window. The right one has a meter for each window; the hero's own % is not repeated.
    const line = (w, a) => VStack({ align: "leading", spacing: 4, width: rightW },
      HStack({ spacing: 8, height: 16 }, second(w === a.main ? w.name : w.name + " " + w.pct, 13, LEFT), second(w.short, 13, { fixedSize: true, color: w.u >= 100 ? FULLC : gray })), bar(w, rightW, xl ? 12 : 8));
    const block = a => HStack({ spacing: 12, align: "top", height: blockH, maxWidth: "infinity", frameAlign: "topLeading" },
      VStack({ align: "leading", spacing: 0, width: leftW }, second(a.name, 15, { width: leftW, frameAlign: "leading" }),
        t(a.main ? a.main.pct : "—", 28, "bold", { color: a.main && a.main.u >= 80 ? a.main.color : ink, contentTransition: "numericText", accentable: true })),
      VStack({ align: "leading", spacing: 8, width: rightW }, a.ws.slice(0, 2).map(w => line(w, a)),
        a.ws.length < 2 ? second(a.main && a.main.u >= 100 ? "用完了，等重置吧" : a.old || (!a.ws.length ? a.note : ""), 13, { width: rightW, frameAlign: "leading", color: a.main && a.main.u >= 100 ? FULLC : a.old ? WARN : gray }) : null));
    const head = HStack({ height: headH, maxWidth: "infinity" }, t("AI 額度", 17, "semibold", LEFT), second(offline || (ctx.state.at ? ago(ctx.state.at) + "更新" : "等待電腦上傳"), 13, { fixedSize: true, color: offline ? WARN : gray }), again);
    const body = [head, ais.map((a, i) => VStack({ padding: { top: i ? gap : 8 } }, block(a)))];
    // What comes next: every reset ahead, soonest first. large has the first, extraLarge a list.
    const next = ais.flatMap(a => a.ws.filter(w => w.reset > now).map(w => ({ who: a.name + " · " + w.name, at: w.reset }))).sort((x, y) => x.at - y.at).slice(0, 5);
    if (!xl) return VStack(base, body, Spacer({ minLength: 12 }), HStack({ spacing: 8, height: 22, maxWidth: "infinity" }, t("下次重置", 15, "semibold", { fixedSize: true }),
      second(next[0] ? next[0].who + "  " + at(next[0].at, next[0].at - now > 86400000) : "等電腦上傳", 15, { ...LEFT, frameAlign: "trailing", textAlign: "trailing" })));
    // extraLarge adds a table of every window and when it resets, soonest first.
    const day = ms => formatOf(ctx.locale, { month: "numeric", day: "numeric", timeZone: ctx.timeZone }).format(new Date(ms));
    const table = ais.flatMap(a => a.ws.length ? a.ws.map(w => ({ who: a.name + " · " + w.name, key: w.reset > now ? w.reset : 9e15 + (w.reset || 0),
      when: !w.reset ? "—" : w.reset > now ? at(w.reset, w.reset - now > 86400000) : day(w.reset) + " 已重置" })) : [{ who: a.name, key: 9e16, when: a.note }]).sort((x, y) => x.key - y.key).slice(0, 5);
    return VStack(base, body, t("重置時間表", 15, "semibold", { padding: { top: 20, bottom: 8 } }),
      table.map(r => HStack({ spacing: 8, height: 26, maxWidth: "infinity" }, t(r.who, 15, "regular", LEFT), second(r.when, 15, { fixedSize: true, monospacedDigit: true }))), Spacer({ minLength: 0 }));
  },
};
