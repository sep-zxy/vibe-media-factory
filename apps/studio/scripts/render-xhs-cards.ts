import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const STUDIO_DIR = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(STUDIO_DIR, "..", "..");

function buildCardHtml(bodyInner: string, pageTag: string): string {
  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      width: 1080px; height: 1440px; overflow: hidden;
      font-family: "Microsoft YaHei", "PingFang SC", system-ui, sans-serif;
      background: #f6f1e9; color: #221d1a;
    }
    #root {
      width: 1080px; height: 1440px; padding: 54px;
      background-color: #f6f1e9;
      background-image: radial-gradient(#d4c3ae 1.4px, transparent 1.4px);
      background-size: 32px 32px;
      display: flex; flex-direction: column; justify-content: space-between;
    }
    .sheet {
      flex: 1; background: #fffcf7; border: 3px solid #e4d8c8; border-radius: 36px;
      box-shadow: 0 20px 54px rgba(68, 48, 28, 0.1);
      padding: 54px 52px 44px; display: flex; flex-direction: column; justify-content: space-between;
      position: relative; overflow: hidden;
    }
    .kicker {
      font-size: 24px; font-weight: 900; letter-spacing: 0.08em; color: #ea580c;
      display: inline-flex; align-items: center; gap: 12px;
    }
    .kicker-dot { width: 14px; height: 14px; border-radius: 50%; background: #ea580c; }
    h1 { font-size: 74px; font-weight: 900; line-height: 1.18; margin-top: 24px; letter-spacing: -0.02em; }
    h2 { font-size: 56px; font-weight: 900; line-height: 1.2; margin-top: 18px; }
    .hl { background: #fef08a; padding: 2px 14px; border-radius: 12px; }
    .sub { font-size: 32px; font-weight: 700; color: #6e6259; margin-top: 22px; line-height: 1.45; }
    .box {
      border-radius: 26px; padding: 34px 36px; border: 2.5px solid #e4d8c8; background: #ffffff;
    }
    .box-red { background: #fef2f2; border-color: #dc2626; }
    .box-green { background: #dcfce7; border-color: #15803d; }
    .box-orange { background: #ffedd5; border-color: #ea580c; }
    .box-blue { background: #dbeafe; border-color: #2563eb; }
    .box-title { font-size: 32px; font-weight: 900; margin-bottom: 14px; }
    .box-text { font-size: 28px; font-weight: 700; line-height: 1.5; color: #3f3630; }
    .mascot-row {
      display: flex; align-items: center; justify-content: space-between; gap: 28px;
      margin-top: 24px;
    }
    .mascot-big {
      width: 340px; height: 340px; object-fit: contain;
      background: #f5ede1; border-radius: 36px; border: 3px solid #e4d8c8; padding: 14px;
    }
    .mascot-mini {
      width: 138px; height: 138px; object-fit: contain;
      background: #f5ede1; border-radius: 24px; border: 2.5px solid #e4d8c8; padding: 8px; flex-shrink: 0;
    }
    .stamp {
      display: inline-block; padding: 22px 30px; border-radius: 24px;
      background: #fee2e2; border: 4px solid #dc2626; color: #dc2626;
      font-size: 34px; font-weight: 900; line-height: 1.3; transform: rotate(-4deg);
    }
    .foot {
      display: flex; justify-content: space-between; align-items: center;
      padding-top: 26px; border-top: 2px dashed #d4c3ae;
      font-size: 24px; font-weight: 800; color: #6e6259;
    }
    .step-row {
      display: flex; align-items: flex-start; gap: 22px; padding: 26px 28px;
      border-radius: 22px; background: #ffffff; border: 2.5px solid #e4d8c8;
    }
    .step-num {
      width: 52px; height: 52px; border-radius: 16px; background: #ea580c; color: #ffffff;
      font-size: 28px; font-weight: 900; display: flex; align-items: center; justify-content: center; flex-shrink: 0;
    }
  </style>
</head>
<body>
  <div id="root" data-composition-id="xhs-card" data-start="0" data-duration="1" data-width="1080" data-height="1440">
    <div class="sheet">
      ${bodyInner}
      <div class="foot">
        <span>卡皮巴拉 · AI 搭子手账本</span>
        <span>${pageTag}</span>
      </div>
    </div>
  </div>
</body>
</html>`;
}

export function renderNativeXhsCards(episodeId: string, outDir: string): string[] {
  const stageRoot = path.join(REPO_ROOT, ".agent-tmp", "xhs-native", episodeId);
  fs.rmSync(stageRoot, { recursive: true, force: true });
  fs.mkdirSync(path.join(stageRoot, "_avatar"), { recursive: true });
  fs.cpSync(path.join(STUDIO_DIR, "brand", "assets", "avatar"), path.join(stageRoot, "_avatar"), { recursive: true });
  fs.mkdirSync(outDir, { recursive: true });

  const cards: Array<{ name: string; html: string }> = [
    {
      name: "card_01_cover.png",
      html: buildCardHtml(
        `<div>
          <div class="kicker"><span class="kicker-dot"></span>AI 编程防翻车手账 // EP01</div>
          <h1>别再背 Git 命令了！<br/>用<span class="hl">游戏存档法</span>告别改崩</h1>
          <p class="sub">昨晚又让 AI 连改 10 版把项目彻底改废？<br/>小白用 AI 写代码，只记这 3 句话就够了。</p>
        </div>
        <div class="mascot-row" style="justify-content:center; gap:38px;">
          <img class="mascot-big" src="./_avatar/shocked.png" alt="shocked" />
          <div class="stamp">亲测省下<br/>3 小时返工!<br/>零命令行</div>
        </div>
        <div class="box box-orange">
          <div class="box-text">适用人群：Cursor / Claude Code / Antigravity 新手与泛职场 AI 提效玩家</div>
        </div>`,
        "01 / 05 · 左滑看图解 →",
      ),
    },
    {
      name: "card_02_contrast.png",
      html: buildCardHtml(
        `<div>
          <div class="kicker"><span class="kicker-dot"></span>BEFORE VS AFTER</div>
          <h2>为什么你总把项目<span class="hl">彻底改废</span>？</h2>
        </div>
        <div style="display:flex; flex-direction:column; gap:28px; margin: 18px 0;">
          <div class="box box-red">
            <div class="box-title" style="color:#dc2626;">✕ 旧思路（裸奔 + 死背黑框命令）</div>
            <div class="box-text">一听 Git 就想到 git rebase / cherry-pick 直接劝退；于是干脆裸奔让 AI 连改 10 版，Ctrl+Z 早就失效，能跑的版本彻底找不回来。</div>
          </div>
          <div class="box box-green">
            <div class="box-title" style="color:#15803d;">✓ AI 时代新思路（游戏 SL 存档机）</div>
            <div class="box-text">命令行脏活全丢给 AI 副驾驶去敲！你完全不用记语法，只要用大白话喊：<strong>「先打存档点」</strong>、<strong>「开试验田分支」</strong>。</div>
          </div>
        </div>
        <div class="mascot-row">
          <img class="mascot-mini" src="./_avatar/sarcastic.png" alt="sarcastic" />
          <div class="box" style="flex:1;"><div class="box-text">核心反常识：AI 时代你不用“学” Git，你只需要理解<strong>游戏存档</strong>。</div></div>
        </div>`,
        "02 / 05 · 认知破局",
      ),
    },
    {
      name: "card_03_checkpoint.png",
      html: buildCardHtml(
        `<div>
          <div class="kicker"><span class="kicker-dot"></span>招式一 · 安全锚点</div>
          <h2>开改之前，先锁一个<span class="hl">绿色存档点</span></h2>
          <p class="sub">一句话告诉 AI：“先帮我打一个安全存档点”，哪怕后面改炸也能 1 秒满血读档！</p>
        </div>
        <div class="box" style="padding: 26px;">
          <svg viewBox="0 0 840 360" width="100%" xmlns="http://www.w3.org/2000/svg">
            <path d="M 60 155 L 780 155" stroke="#15803d" stroke-width="10" stroke-linecap="round"/>
            <path d="M 340 155 L 670 155" stroke="#dc2626" stroke-width="10" stroke-dasharray="14 12" stroke-linecap="round"/>
            <path d="M 670 190 Q 505 315 340 190" fill="none" stroke="#ea580c" stroke-width="8" stroke-linecap="round"/>
            <circle cx="110" cy="155" r="22" fill="#fffcf7" stroke="#15803d" stroke-width="6"/>
            <text x="110" y="212" text-anchor="middle" font-size="22" font-weight="800" fill="#221d1a">v1 能跑</text>
            <circle cx="340" cy="155" r="32" fill="#15803d" stroke="#fffcf7" stroke-width="6"/>
            <text x="340" y="164" text-anchor="middle" font-size="26" font-weight="900" fill="#fff">★</text>
            <rect x="220" y="42" width="240" height="52" rx="14" fill="#dcfce7" stroke="#15803d" stroke-width="2.5"/>
            <text x="340" y="76" text-anchor="middle" font-size="24" font-weight="900" fill="#15803d">安全存档锚点</text>
            <circle cx="670" cy="155" r="26" fill="#dc2626" stroke="#fffcf7" stroke-width="5"/>
            <text x="670" y="163" text-anchor="middle" font-size="22" font-weight="900" fill="#fff">✕</text>
            <text x="670" y="112" text-anchor="middle" font-size="22" font-weight="800" fill="#dc2626">AI 改炸废版</text>
            <rect x="355" y="268" width="300" height="54" rx="27" fill="#ea580c"/>
            <text x="505" y="303" text-anchor="middle" font-size="24" font-weight="900" fill="#fff">↺ 1 秒满血读档!</text>
          </svg>
        </div>
        <div class="mascot-row">
          <img class="mascot-mini" src="./_avatar/explain_open.png" alt="explain" />
          <div class="box box-green" style="flex:1;"><div class="box-text"><strong>口诀：</strong>每次大改前必存档，绝不在未存档的状态下连让 AI 改 3 轮！</div></div>
        </div>`,
        "03 / 05 · 招式一",
      ),
    },
    {
      name: "card_04_branch.png",
      html: buildCardHtml(
        `<div>
          <div class="kicker"><span class="kicker-dot"></span>招式二 · 平行宇宙</div>
          <h2>大胆重构？开一条<span class="hl">平行试验田</span></h2>
          <p class="sub">怕改坏主线不敢动？让 AI 拉出独立实验分支——跑通丝滑合入，翻车一键销毁！</p>
        </div>
        <div class="box" style="padding: 26px;">
          <svg viewBox="0 0 840 360" width="100%" xmlns="http://www.w3.org/2000/svg">
            <path d="M 55 245 L 785 245" stroke="#15803d" stroke-width="11" stroke-linecap="round"/>
            <text x="70" y="295" font-size="22" font-weight="800" fill="#15803d">main 稳定主线（零污染）</text>
            <path d="M 190 245 C 260 245, 280 105, 360 105 L 540 105 C 620 105, 640 245, 710 245" fill="none" stroke="#2563eb" stroke-width="10" stroke-linecap="round"/>
            <circle cx="190" cy="245" r="22" fill="#15803d" stroke="#fffcf7" stroke-width="5"/>
            <rect x="330" y="74" width="240" height="58" rx="29" fill="#2563eb"/>
            <text x="450" y="112" text-anchor="middle" font-size="24" font-weight="900" fill="#fff">平行试验田试错</text>
            <circle cx="710" cy="245" r="28" fill="#2563eb" stroke="#fffcf7" stroke-width="5"/>
            <text x="710" y="254" text-anchor="middle" font-size="24" font-weight="900" fill="#fff">✓</text>
            <text x="710" y="302" text-anchor="middle" font-size="22" font-weight="900" fill="#2563eb">丝滑合入</text>
          </svg>
        </div>
        <div class="mascot-row">
          <img class="mascot-mini" src="./_avatar/coding.png" alt="coding" />
          <div class="box box-blue" style="flex:1;"><div class="box-text"><strong>口诀：</strong>实验分支跑通就合并，跑崩了直接删掉，主线毫发无伤。</div></div>
        </div>`,
        "04 / 05 · 招式二",
      ),
    },
    {
      name: "card_05_checklist.png",
      html: buildCardHtml(
        `<div>
          <div class="kicker"><span class="kicker-dot"></span>直接抄作业 // 建议收藏</div>
          <h2>下次开改前，把这 3 步<span class="hl">发给 AI</span></h2>
        </div>
        <div style="display:flex; flex-direction:column; gap:20px; margin: 14px 0;">
          <div class="step-row"><div class="step-num">1</div><div class="box-text"><strong>改动前打存档：</strong>“先把当前能跑的版本打个 Git 安全存档点”</div></div>
          <div class="step-row"><div class="step-num">2</div><div class="box-text"><strong>大重构走分支：</strong>“开一条新实验分支试错，不要污染主线”</div></div>
          <div class="step-row"><div class="step-num">3</div><div class="box-text"><strong>验收后再合并：</strong>“我测通了再合入主线，翻车就回滚到存档”</div></div>
        </div>
        <div class="mascot-row">
          <img class="mascot-mini" src="./_avatar/summary.png" alt="summary" />
          <div class="box box-orange" style="flex:1;">
            <div class="box-title" style="color:#ea580c; margin-bottom:6px;">点赞 + 收藏不迷路</div>
            <div class="box-text">评论区扣<strong>【存档】</strong>，把我的 AI 防改废全局规则模板发给你！</div>
          </div>
        </div>`,
        "05 / 05 · 收藏抄作业",
      ),
    },
  ];

  const pnpmCmd = process.platform === "win32" ? "pnpm.cmd" : "pnpm";
  const outputs: string[] = [];

  for (const card of cards) {
    const cardDir = path.join(stageRoot, card.name.replace(".png", ""));
    fs.mkdirSync(cardDir, { recursive: true });
    fs.cpSync(path.join(stageRoot, "_avatar"), path.join(cardDir, "_avatar"), { recursive: true });
    fs.writeFileSync(path.join(cardDir, "index.html"), card.html, "utf-8");

    const snapTmp = path.join(stageRoot, "snaps", card.name.replace(".png", ""));
    fs.mkdirSync(snapTmp, { recursive: true });
    execFileSync(pnpmCmd, ["exec", "hyperframes", "snapshot", cardDir, "--at", "0", "--output", snapTmp], {
      cwd: STUDIO_DIR,
      stdio: "inherit",
      shell: process.platform === "win32",
    });

    const generatedPng = fs.readdirSync(snapTmp).find((f) => f.endsWith(".png"));
    if (!generatedPng) throw new Error(`Failed to snapshot native XHS card: ${card.name}`);
    const dst = path.join(outDir, card.name);
    fs.copyFileSync(path.join(snapTmp, generatedPng), dst);
    outputs.push(card.name);
  }

  return outputs;
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, "/")}` || process.argv[1]?.endsWith("render-xhs-cards.ts")) {
  const ep = process.argv[2] || "ep01-no-need-learn-git";
  const out = path.join(REPO_ROOT, "episodes", ep, "dist", "xhs_cards");
  const files = renderNativeXhsCards(ep, out);
  console.log(`[xhs:native] Generated ${files.length} native 3:4 cards -> ${out}`);
}
