import fs from "node:fs/promises";
import path from "node:path";

export async function writePreviewPlayer(outputDir: string): Promise<string> {
  const playerPath = path.join(outputDir, "player.html");
  await fs.writeFile(playerPath, playerHtml(), "utf8");
  return playerPath;
}

function playerHtml(): string {
  return `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AI 新闻报告播放器</title>
  <style>
    *{box-sizing:border-box}body{margin:0;background:#07111f;color:#f7fbff;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;overflow:hidden}.stage{position:relative;width:100vw;height:100vh;display:grid;place-items:center;background:radial-gradient(circle at top left,#18365e,#07111f 48%,#030711)}.slide{max-width:min(100vw,177.78vh);max-height:min(100vh,56.25vw);width:100%;aspect-ratio:16/9;object-fit:contain;box-shadow:0 24px 80px rgba(0,0,0,.45)}.caption{position:absolute;left:50%;bottom:88px;transform:translateX(-50%);width:min(980px,84vw);min-height:54px;padding:14px 22px;border-radius:8px;background:rgba(4,10,20,.72);backdrop-filter:blur(12px);font-size:24px;line-height:1.35;text-align:center}.controls{position:absolute;left:50%;bottom:22px;transform:translateX(-50%);display:flex;align-items:center;gap:12px;width:min(1040px,92vw);padding:10px 14px;border-radius:8px;background:rgba(255,255,255,.1);backdrop-filter:blur(16px)}button{border:0;border-radius:6px;padding:9px 14px;background:#16b8d8;color:#03111a;font-weight:700;cursor:pointer}button.secondary{background:rgba(255,255,255,.16);color:#f7fbff}.progress{flex:1;height:6px;border-radius:99px;background:rgba(255,255,255,.18);overflow:hidden}.bar{width:0;height:100%;background:#16b8d8}.meta{min-width:132px;text-align:right;color:#b9c8dd;font-size:14px}.dots{position:absolute;top:18px;left:50%;transform:translateX(-50%);display:flex;gap:8px}.dot{width:10px;height:10px;border-radius:50%;border:1px solid rgba(255,255,255,.6);background:rgba(255,255,255,.14);padding:0}.dot.active{background:#16b8d8;border-color:#16b8d8}.loading,.error{position:absolute;inset:0;display:grid;place-items:center;padding:40px;text-align:center;color:#dbe8f7}
  </style>
</head>
<body>
  <main class="stage">
    <div id="message" class="loading">正在加载 timeline.json...</div>
    <div id="dots" class="dots"></div>
    <img id="slide" class="slide" alt="当前页面" hidden>
    <div id="caption" class="caption" hidden></div>
    <div id="controls" class="controls" hidden>
      <button id="toggle">暂停</button>
      <button id="replay" class="secondary">重播</button>
      <button id="fullscreen" class="secondary">全屏</button>
      <div class="progress"><div id="bar" class="bar"></div></div>
      <div id="meta" class="meta">-</div>
    </div>
  </main>
  <script>
    const els = {
      message: document.querySelector("#message"), dots: document.querySelector("#dots"), slide: document.querySelector("#slide"),
      caption: document.querySelector("#caption"), controls: document.querySelector("#controls"), toggle: document.querySelector("#toggle"),
      replay: document.querySelector("#replay"), fullscreen: document.querySelector("#fullscreen"), bar: document.querySelector("#bar"), meta: document.querySelector("#meta"),
    };
    let timeline, slides = [], index = 0, status = "paused", timer = 0, ticker = 0, startedAt = 0, startOffset = 0;

    fetch("timeline.json", { cache: "no-store" }).then((res) => {
      if (!res.ok) throw new Error("timeline.json 无法读取");
      return res.json();
    }).then((data) => {
      timeline = data;
      slides = [...timeline.slides].sort((a, b) => a.number - b.number);
      if (!slides.length) throw new Error("timeline.json 没有页面时间轴");
      renderDots();
      els.message.hidden = true; els.slide.hidden = false; els.caption.hidden = false; els.controls.hidden = false;
      show(0, false); play();
    }).catch((error) => {
      els.message.className = "error"; els.message.textContent = error.message + "。请通过 datatoppt 的任务文件链接打开 player.html。";
    });

    function renderDots() {
      els.dots.innerHTML = slides.map((_, i) => '<button class="dot" aria-label="第 ' + (i + 1) + ' 页"></button>').join("");
      [...els.dots.children].forEach((dot, i) => dot.addEventListener("click", () => manualShow(i)));
    }
    function show(nextIndex, manual) {
      index = Math.max(0, Math.min(slides.length - 1, nextIndex));
      const slide = slides[index];
      els.slide.src = "slides/slide-" + String(slide.number).padStart(2, "0") + ".png";
      [...els.dots.children].forEach((dot, i) => dot.classList.toggle("active", i === index));
      startOffset = slide.startMs; startedAt = Date.now();
      if (manual) pause();
      updateUi();
      if (status === "playing") schedule();
    }
    function play() {
      if (status === "ended") show(0, false);
      status = "playing"; startedAt = Date.now(); els.toggle.textContent = "暂停";
      schedule(); startTicker();
    }
    function pause() {
      if (status === "playing") startOffset = currentMs();
      status = "paused"; els.toggle.textContent = "继续";
      clearTimeout(timer); clearInterval(ticker); updateUi();
    }
    function manualShow(nextIndex) { show(nextIndex, true); }
    function currentMs() {
      return status === "playing" ? startOffset + Date.now() - startedAt : startOffset;
    }
    function schedule() {
      clearTimeout(timer);
      const slide = slides[index];
      timer = setTimeout(() => {
        if (index >= slides.length - 1) { status = "ended"; els.toggle.textContent = "继续"; clearInterval(ticker); updateUi(); return; }
        show(index + 1, false);
      }, Math.max(0, slide.endMs - currentMs()));
    }
    function startTicker() {
      clearInterval(ticker);
      ticker = setInterval(updateUi, 160);
    }
    function updateUi() {
      const ms = currentMs();
      const cue = timeline.cues.find((item) => ms >= item.startMs && ms < item.endMs && item.slideNumber === slides[index].number)
        || timeline.cues.find((item) => item.slideNumber === slides[index].number);
      els.caption.textContent = cue ? cue.text : "";
      els.bar.style.width = Math.min(100, Math.max(0, ms / timeline.durationMs * 100)).toFixed(2) + "%";
      els.meta.textContent = "第 " + (index + 1) + "/" + slides.length + " 页 · " + status;
    }
    els.toggle.addEventListener("click", () => status === "playing" ? pause() : play());
    els.replay.addEventListener("click", () => { status = "playing"; show(0, false); play(); });
    els.fullscreen.addEventListener("click", () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen());
    document.addEventListener("keydown", (event) => {
      if (event.key === "ArrowRight") manualShow(index + 1);
      if (event.key === "ArrowLeft") manualShow(index - 1);
      if (event.key === " ") { event.preventDefault(); status === "playing" ? pause() : play(); }
    });
  </script>
</body>
</html>
`;
}
