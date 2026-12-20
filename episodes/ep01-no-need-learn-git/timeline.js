(function () {
  "use strict";

  const alignment = window.__ALIGNMENT__;
  const storyboard = window.__STORYBOARD__;
  if (!alignment || !Array.isArray(alignment.beats)) {
    throw new Error("Missing window.__ALIGNMENT__; run audio-align first.");
  }

  const root = document.getElementById("root");
  const totalDur = Number(alignment.duration_sec);
  root.setAttribute("data-duration", totalDur.toFixed(3));

  const voiceTrack = document.getElementById("voice-track");
  if (voiceTrack) voiceTrack.setAttribute("data-duration", totalDur.toFixed(3));
  if (window.location.search.includes("aspect=")) window.VibeBrand.resolveAspect();

  // 竖版导出仍按原声时间裁切，只有画面进度按入选的四段计算。
  const vertical = root.dataset.aspect === "9x16";
  const clipEnd = alignment.douyin_clip_range_sec[1];
  const displayAlignment = vertical ? {
    ...alignment,
    duration_sec: clipEnd,
    beats: alignment.beats.filter(b => storyboard.douyin_clip_beats.includes(b.beat_id)),
  } : alignment;

  const avatarCtrl = window.VibeBrand.createIpAvatarController({
    alignment: displayAlignment,
    storyboard,
    avatarFrameEl: document.getElementById("ip-avatar-frame"),
    emotionTagEl: document.getElementById("ip-emotion-tag"),
    subtitleEl: document.getElementById("subtitle-pill"),
    beatBadgeEl: document.getElementById("beat-badge"),
    progressFillEl: document.getElementById("progress-fill"),
  });

  const byId = {};
  for (const b of alignment.beats) byId[b.beat_id] = b;

  const b1 = byId["beat_01_hook"] || alignment.beats[0];
  const b2 = byId["beat_02_myth"] || alignment.beats[1] || b1;
  const b3 = byId["beat_03_checkpoint"] || alignment.beats[2] || b2;
  const b4 = byId["beat_04_parallel"] || alignment.beats[3] || b3;
  const b5 = byId["beat_05_workflow"] || alignment.beats[4] || b4;
  const b6 = byId["beat_06_summary"] || alignment.beats[5] || b5;

  // 顶部动态手账标题同步（零跳转感）
  const headingMain = document.getElementById("heading-main");
  const headingSub = document.getElementById("heading-sub");
  const HEADINGS = [
    { start: b1.start, end: b1.end, main: "AI 裸奔连改 10 版：灾难现场", sub: "没有存档点 · 一次小 Bug 修复演变成全盘崩溃" },
    { start: b2.start, end: b2.end, main: "AI 时代，你根本不用“学” Git", sub: "忘掉死背黑框命令 · 把它当成游戏 SL 存档机" },
    { start: b3.start, end: b3.end, main: "招式一：开改前锁定绿色安全存档点", sub: "一句大白话打存档 · 哪怕改炸也能 1 秒满血读档" },
    { start: b4.start, end: b4.end, main: "招式二：平行宇宙试验田（Branch）", sub: vertical ? "跑通就合入主线，实验失败就删分支，原版还在" : "主线永远零污染 · 实验跑通丝滑合入 · 翻车一键销毁" },
    { start: b5.start, end: b5.end, main: "你做决策，AI 当你的 Git 副驾驶", sub: "记住这 3 条铁律，从此彻底告别代码改崩" },
    { start: b6.start, end: totalDur + 1, main: "三句话收尾：防改废终极心法", sub: "不背命令 · 只打存档 · 善用分支（建议点赞收藏）" },
  ];

  function updateHeading(t) {
    for (const h of HEADINGS) {
      if (t >= h.start && t <= h.end) {
        if (headingMain.textContent !== h.main) headingMain.textContent = h.main;
        if (headingSub.textContent !== h.sub) headingSub.textContent = h.sub;
        return;
      }
    }
  }

  // VHS 实录片段时间声明（仅声明 clip 属性，不调用 play/currentTime）
  const vhsVideo = document.getElementById("vhs-video");
  const vhsStart = b2.start + 0.25;
  const vhsEnd = Math.max(vhsStart + 3.0, b2.end - 3.6);
  if (vhsVideo) {
    vhsVideo.setAttribute("data-start", vhsStart.toFixed(3));
    vhsVideo.setAttribute("data-duration", Math.max(2.0, vhsEnd - vhsStart).toFixed(3));
  }

  const lastFrame = Math.ceil(clipEnd * alignment.fps) - 1;
  const tl = gsap.timeline({ paused: true });
  tl.eventCallback("onUpdate", function () {
    const t = tl.time();
    // 末帧位于裁切点前一帧。横版段间留白沿用第四段末句，避免跳到总结。
    let displayTime = t;
    if (vertical && Math.round(t * alignment.fps) >= lastFrame) {
      displayTime = clipEnd;
    } else if (t > b4.end && t < b5.start) {
      displayTime = b4.end;
    }
    avatarCtrl.update(displayTime);
    updateHeading(displayTime);
  });
  tl.set("#root", { opacity: 1 }, totalDur);

  // ==================== BEAT 01: 灾难坍塌（主线生长 + 卡片堆叠 + 震动坠落） ====================
  const crashT = (b1.cue_points && b1.cue_points.crash_glitch_trigger) || (b1.start + (b1.end - b1.start) * 0.48);
  tl.fromTo("#track-ok", { strokeDashoffset: 1060 }, { strokeDashoffset: 780, duration: 0.9, ease: "power2.out" }, b1.start + 0.1);
  tl.fromTo("#node-v1", { opacity: 0, scale: 0.2, transformOrigin: "center center" }, { opacity: 1, scale: 1, duration: 0.5, ease: "elastic.out(1, 0.6)" }, b1.start + 0.2);
  tl.fromTo(".c-card", { opacity: 0, y: 36, scale: 0.9 }, { opacity: 1, y: 0, scale: 1, duration: 0.45, stagger: 0.32, ease: "back.out(1.6)" }, b1.start + 0.7);
  tl.fromTo("#track-crash", { strokeDashoffset: 460 }, { strokeDashoffset: 0, duration: 0.9, ease: "power3.in" }, Math.max(b1.start + 1.5, crashT - 0.6));
  // 改废瞬间：微震 + 卡片失重倾斜坠落 + 红印章弹跳
  tl.to("#camera-rig", { x: -10, duration: 0.06, repeat: 5, yoyo: true }, crashT);
  tl.to("#cc-2", { y: 45, rotation: -9, opacity: 0.45, duration: 0.55, ease: "power3.in" }, crashT + 0.1);
  tl.to("#cc-3", { y: 65, rotation: 11, opacity: 0.35, duration: 0.55, ease: "power3.in" }, crashT + 0.16);
  tl.to("#cc-4", { scale: 1.08, duration: 0.35, ease: "back.out(2)" }, crashT + 0.1);
  tl.fromTo("#crash-stamp", { opacity: 0, scale: 0.85, y: 20 }, { opacity: 1, scale: 1, y: 0, duration: 0.45, ease: "back.out(1.7)" }, crashT + 0.35);

  // Beat 01 -> Beat 02 平滑退场
  tl.to("#timeline-layer", { opacity: 0, duration: 0.3 }, b2.start - 0.25);

  // ==================== BEAT 02: 前段 VHS 实录 + 后段手账对比卡 ====================
  tl.to("#stage-heading", { opacity: 0, duration: 0.2 }, b2.start);
  tl.fromTo("#vhs-wrapper", { opacity: 0, scale: 0.94, y: 22 }, { opacity: 1, scale: 1, y: 0, duration: 0.4, ease: "power3.out" }, vhsStart);
  tl.to("#vhs-wrapper", { scale: 1.025, duration: Math.max(1.0, (vhsEnd - vhsStart) * 0.5), ease: "sine.inOut" }, vhsStart + 0.5);
  tl.to("#vhs-wrapper", { opacity: 0, scale: 0.96, duration: 0.3 }, vhsEnd - 0.3);

  tl.to("#stage-heading", { opacity: 1, duration: 0.25 }, vhsEnd);
  tl.fromTo("#myth-layer", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }, vhsEnd);
  tl.fromTo("#myth-cross", { strokeDashoffset: 430 }, { strokeDashoffset: 0, duration: 0.6, ease: "power2.inOut" }, vhsEnd + 0.55);
  tl.to("#myth-layer", { opacity: 0, duration: 0.3 }, b3.start - 0.25);

  // ==================== BEAT 03: 一镜到底回归时间线 · 锁定绿色锚点 + 1秒时光倒流 ====================
  const anchorT = (b3.cue_points && b3.cue_points.archive_anchor_pop) || (b3.start + 1.4);
  const restoreT = (b3.cue_points && b3.cue_points.instant_restore) || (b3.start + (b3.end - b3.start) * 0.62);

  tl.set("#crash-cards-layer, #crash-stamp", { opacity: 0 }, b3.start - 0.05);
  tl.set("#track-crash", { strokeDashoffset: 460, opacity: 1 }, b3.start - 0.05);
  tl.to("#timeline-layer", { opacity: 1, duration: 0.35 }, b3.start);
  tl.to("#track-ok", { strokeDashoffset: 600, duration: 0.9, ease: "power2.inOut" }, b3.start + 0.15);
  tl.fromTo("#node-save", { opacity: 0, scale: 0.2, transformOrigin: "center center" }, { opacity: 1, scale: 1, duration: 0.65, ease: "elastic.out(1, 0.55)" }, anchorT);
  tl.fromTo("#save-ripple", { scale: 0.6, opacity: 0.9, transformOrigin: "center center" }, { scale: 1.75, opacity: 0, duration: 0.95, ease: "power2.out" }, anchorT + 0.15);

  // 演示改炸后 1 秒满血读档
  tl.to("#track-crash", { strokeDashoffset: 0, duration: 0.65, ease: "power2.in" }, Math.max(anchorT + 0.8, restoreT - 1.2));
  tl.fromTo("#node-boom", { opacity: 0, scale: 0.3, transformOrigin: "center center" }, { opacity: 1, scale: 1, duration: 0.4, ease: "back.out(2)" }, Math.max(anchorT + 1.3, restoreT - 0.7));
  tl.fromTo("#rollback-path", { strokeDashoffset: 520 }, { strokeDashoffset: 0, duration: 0.95, ease: "power2.inOut" }, restoreT);
  tl.fromTo("#rollback-pill", { opacity: 0, y: 18, scale: 0.85 }, { opacity: 1, y: 0, scale: 1, duration: 0.45, ease: "back.out(1.8)" }, restoreT + 0.45);
  tl.to("#node-boom, #track-crash", { opacity: 0.12, duration: 0.45 }, restoreT + 0.7);
  tl.fromTo("#save-ripple", { scale: 0.7, opacity: 0.95 }, { scale: 1.85, opacity: 0, duration: 0.85, ease: "power2.out" }, restoreT + 0.85);

  // ==================== BEAT 04: 同一时间线继续向右 · 平行宇宙分叉与无损合入 ====================
  const forkT = (b4.cue_points && b4.cue_points.branch_fork) || (b4.start + 1.1);
  const mergeT = (b4.cue_points && b4.cue_points.branch_merge) || (b4.start + (b4.end - b4.start) * 0.55);

  tl.to("#rollback-path, #rollback-pill, #node-boom, #track-crash", { opacity: 0, duration: 0.3 }, b4.start);
  tl.to("#track-ok", { strokeDashoffset: 0, duration: 1.1, ease: "power2.inOut" }, b4.start + 0.15);
  tl.fromTo("#branch-path", { strokeDashoffset: 900 }, { strokeDashoffset: 260, duration: 1.35, ease: "power3.inOut" }, forkT);
  tl.fromTo("#branch-pill", { opacity: 0, scale: 0.5, y: 14, transformOrigin: "center center" }, { opacity: 1, scale: 1, y: 0, duration: 0.5, ease: "back.out(1.7)" }, forkT + 0.45);
  tl.fromTo("#check-1", { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.4, ease: "back.out(1.6)" }, forkT + 0.9);
  tl.fromTo("#check-2", { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.4, ease: "back.out(1.6)" }, Math.max(forkT + 1.4, mergeT - 0.6));

  // 无损合入主线 + 脉冲涟漪
  tl.to("#branch-path", { strokeDashoffset: 0, duration: 0.85, ease: "power2.inOut" }, mergeT);
  tl.fromTo("#node-merge", { opacity: 0, scale: 0.2, transformOrigin: "center center" }, { opacity: 1, scale: 1, duration: 0.6, ease: "elastic.out(1, 0.55)" }, mergeT + 0.55);
  tl.fromTo("#merge-ripple", { scale: 0.6, opacity: 0.9, transformOrigin: "center center" }, { scale: 1.8, opacity: 0, duration: 0.9, ease: "power2.out" }, mergeT + 0.65);
  tl.fromTo("#drop-pill", { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.45, ease: "back.out(1.5)" }, mergeT + 1.1);

  // 竖版停在分支图，横版在“改动前存档”时与首张卡交叉淡化。
  if (!vertical) {
    // ==================== BEAT 05: 三张手账便利贴铁律卡 ====================
    const r1T = (b5.cue_points && b5.cue_points.rule_one) || (b5.start + 0.4);
    const r2T = (b5.cue_points && b5.cue_points.rule_two) || (b5.start + 1.5);
    const r3T = (b5.cue_points && b5.cue_points.rule_three) || (b5.start + 2.6);
    tl.to("#timeline-layer", { opacity: 0, duration: 0.3 }, r1T);
    tl.set("#rules-layer", { opacity: 1 }, b5.start);
    tl.fromTo("#rule-1", { opacity: 0, y: 40, scale: 0.92 }, { opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "back.out(1.6)" }, r1T);
    tl.fromTo("#rule-2", { opacity: 0, y: 40, scale: 0.92 }, { opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "back.out(1.6)" }, r2T);
    tl.fromTo("#rule-3", { opacity: 0, y: 40, scale: 0.92 }, { opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "back.out(1.6)" }, r3T);
    tl.to("#rules-layer", { opacity: 0, duration: 0.3 }, b6.start - 0.25);

    // ==================== BEAT 06: 终极手账收藏总结卡 ====================
    tl.fromTo("#summary-layer", { opacity: 0, scale: 0.95, y: 20 }, { opacity: 1, scale: 1, y: 0, duration: 0.5, ease: "power3.out" }, b6.start);
    tl.fromTo("#sum-1, #sum-2, #sum-3", { opacity: 0, x: -28 }, { opacity: 1, x: 0, duration: 0.5, stagger: 0.55, ease: "power3.out" }, b6.start + 0.35);
  }

  avatarCtrl.update(0);
  updateHeading(0);
  window.__timelines = window.__timelines || {};
  window.__timelines["main-stage"] = tl;
})();
