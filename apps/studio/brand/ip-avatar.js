/**
 * Vibe Media Factory — 确定性 2D 极客 IP 状态机 (ip-avatar.js)
 * 严禁使用 Math.random() / Date.now() / performance.now() / setInterval。
 * 所有状态完全由 (timeSec, alignmentData.rms_60fps, alignmentData.beats) 确定性映射。
 */
(function (global) {
  "use strict";

  const EMOTION_FILES = {
    explain_closed: "explain_closed.png",
    explain_open: "explain_open.png",
    shocked: "shocked.png",
    sarcastic: "sarcastic.png",
    coding: "coding.png",
    summary: "summary.png",
  };

  function resolveAspect() {
    const params = new URLSearchParams(global.location.search);
    const aspect = params.get("aspect") || "16x9";
    const dims = {
      "16x9": { width: 1920, height: 1080 },
      "9x16": { width: 1080, height: 1920 },
      "3x4": { width: 1080, height: 1440 },
    };
    const chosen = dims[aspect] || dims["16x9"];
    const root = global.document.getElementById("root");
    if (root) {
      root.setAttribute("data-aspect", dims[aspect] ? aspect : "16x9");
      root.setAttribute("data-width", String(chosen.width));
      root.setAttribute("data-height", String(chosen.height));
    }
    return { aspect: dims[aspect] ? aspect : "16x9", ...chosen };
  }

  function createIpAvatarController(options) {
    const {
      alignment,
      storyboard,
      avatarFrameEl,
      emotionTagEl,
      subtitleEl,
      beatBadgeEl,
      progressFillEl,
      xhsHeadlineEl,
      xhsSublineEl,
    } = options;

    const fps = alignment.fps || 60;
    const rmsArr = alignment.rms_60fps || [0];
    const beats = alignment.beats || [];
    const sbMap = {};
    if (storyboard && Array.isArray(storyboard.beats)) {
      for (const b of storyboard.beats) {
        sbMap[b.beat_id] = b;
      }
    }

    // 直接通过 DOM 中静态声明的 6 张 <img> 切换 opacity，100% 兼容 HyperFrames 内联资源
    const spriteMap = {};
    if (avatarFrameEl) {
      const imgs = avatarFrameEl.querySelectorAll("img[data-state]");
      for (const img of imgs) {
        const st = img.getAttribute("data-state");
        if (st) spriteMap[st] = img;
      }
    }

    let lastSpriteKey = "";

    function findActiveBeat(t) {
      for (let i = 0; i < beats.length; i++) {
        const b = beats[i];
        if (t >= b.start && t <= b.end) {
          return { beat: b, index: i };
        }
      }
      return beats.length > 0 ? { beat: beats[beats.length - 1], index: beats.length - 1 } : null;
    }

    function findActiveSubtitle(beat, t) {
      if (!beat || !Array.isArray(beat.subtitle_lines)) return "";
      for (const line of beat.subtitle_lines) {
        if (t >= line.start - 0.04 && t <= line.end + 0.08) {
          return line.text;
        }
      }
      return beat.subtitle_lines.length > 0 ? beat.subtitle_lines[0].text : "";
    }

    function update(timeSec) {
      const safeT = Math.max(0, Math.min(timeSec, alignment.duration_sec || 1));
      const frameIdx = Math.max(0, Math.min(Math.floor(safeT * fps), rmsArr.length - 1));
      const rms = Number(rmsArr[frameIdx] || 0);

      const found = findActiveBeat(safeT);
      const beat = found ? found.beat : null;
      const beatIdx = found ? found.index : 0;
      const emotion = beat ? beat.emotion : "explain";

      let spriteKey = emotion;
      if (emotion === "explain") {
        spriteKey = rms >= 0.16 ? "explain_open" : "explain_closed";
      } else if (!spriteMap[spriteKey]) {
        spriteKey = rms >= 0.16 ? "explain_open" : "explain_closed";
      }

      if (spriteKey !== lastSpriteKey) {
        for (const key of Object.keys(spriteMap)) {
          spriteMap[key].style.opacity = key === spriteKey ? "1" : "0";
        }
        lastSpriteKey = spriteKey;
      }

      // 确定性微弹跳与嘴型动感缩放（控制在容器内安全边距，零溢出）
      const activeImg = spriteMap[spriteKey];
      if (activeImg) {
        const liftY = -(rms * 4.5).toFixed(2);
        const scale = (1 + rms * 0.025).toFixed(4);
        activeImg.style.transform = `translate3d(0px, ${liftY}px, 0px) scale(${scale})`;
      }

      if (avatarFrameEl) {
        const ringAlpha = (0.2 + rms * 0.45).toFixed(3);
        avatarFrameEl.style.boxShadow = `0 0 0 ${Math.round(rms * 5)}px rgba(234, 88, 12, ${ringAlpha})`;
      }

      if (emotionTagEl) {
        const labels = {
          explain_closed: "☕ 淡定讲解中",
          explain_open: "💬 干货输出中",
          shocked: "😱 翻车惊呆了",
          sarcastic: "😏 喝茶吐槽中",
          coding: "⌨️ 平行试错中",
          summary: "👍 干货点赞收尾",
        };
        emotionTagEl.textContent = labels[spriteKey] || "☕ 淡定讲解中";
      }

      if (beatBadgeEl && beat) {
        const sb = sbMap[beat.beat_id];
        beatBadgeEl.textContent = sb ? `${String(beatIdx + 1).padStart(2, "0")}/${String(beats.length).padStart(2, "0")} · ${sb.title}` : `BEAT ${beatIdx + 1}`;
      }

      if (subtitleEl) {
        const subText = findActiveSubtitle(beat, safeT);
        if (subText) {
          subtitleEl.textContent = subText;
          subtitleEl.style.opacity = "1";
        } else {
          subtitleEl.style.opacity = "0";
        }
      }

      if (progressFillEl && alignment.duration_sec > 0) {
        const pct = Math.max(0, Math.min(100, (safeT / alignment.duration_sec) * 100));
        progressFillEl.style.width = `${pct.toFixed(2)}%`;
      }

      if (beat && sbMap[beat.beat_id]) {
        const sb = sbMap[beat.beat_id];
        if (xhsHeadlineEl) xhsHeadlineEl.textContent = sb.xhs_card_headline || sb.title;
        if (xhsSublineEl) xhsSublineEl.textContent = sb.xhs_card_subline || "";
      }
    }

    return { update };
  }

  global.VibeBrand = {
    resolveAspect,
    createIpAvatarController,
  };
})(window);
