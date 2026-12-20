import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { renderNativeXhsCards } from "./render-xhs-cards.js";
import { prepareAspectProjectDir } from "./verify-visuals.js";

const STUDIO_DIR = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(STUDIO_DIR, "..", "..");

function parseArg(flag: string): string | undefined {
  const idx = process.argv.indexOf(flag);
  return idx >= 0 && idx + 1 < process.argv.length ? process.argv[idx + 1] : undefined;
}

function runHyperframes(args: string[]): void {
  const pnpmCmd = process.platform === "win32" ? "pnpm.cmd" : "pnpm";
  execFileSync(pnpmCmd, ["exec", "hyperframes", ...args], {
    cwd: STUDIO_DIR,
    stdio: "inherit",
    shell: process.platform === "win32",
  });
}

function main(): void {
  const ep = parseArg("--episode") ?? "ep01-no-need-learn-git";
  const workers = parseArg("--workers") ?? "2";
  const episodeDir = path.join(REPO_ROOT, "episodes", ep);
  const alignPath = path.join(episodeDir, "aligned", "alignment.json");
  const sbPath = path.join(episodeDir, "storyboard.json");

  if (!fs.existsSync(alignPath)) throw new Error(`Missing alignment.json: ${alignPath}`);
  if (!fs.existsSync(sbPath)) throw new Error(`Missing storyboard.json: ${sbPath}`);

  const alignment = JSON.parse(fs.readFileSync(alignPath, "utf-8")) as {
    duration_sec: number;
    douyin_clip_range_sec: [number, number];
    beats: Array<{ beat_id: string; xhs_peak_snapshot_sec: number }>;
  };
  const storyboard = JSON.parse(fs.readFileSync(sbPath, "utf-8")) as {
    episode_id: string;
    title: string;
    track: string;
    hook_title_bilibili: string;
    hook_title_douyin: string;
    hook_title_xhs: string;
    tags: string[];
  };

  const distDir = path.join(episodeDir, "dist");
  const xhsDir = path.join(distDir, "xhs_cards");
  fs.mkdirSync(xhsDir, { recursive: true });

  // 1. 渲染 B站 16:9 60fps MP4
  const stage16x9 = prepareAspectProjectDir(
    episodeDir,
    "16x9",
    path.join(REPO_ROOT, ".agent-tmp", "hf-stage", `${ep}-16x9`),
  );
  const biliMp4 = path.join(distDir, "bilibili_16x9.mp4");
  console.log(`\n[render:all] 1/3 Rendering Bilibili 16:9 (60fps) -> ${biliMp4}`);
  runHyperframes([
    "render",
    stage16x9,
    "--fps",
    "60",
    "--quality",
    "high",
    "--workers",
    workers,
    "--output",
    biliMp4,
  ]);

  // 2. 渲染抖音 9:16 60fps MP4（完整或按 douyin_clip_range_sec 区间裁剪）
  const stage9x16 = prepareAspectProjectDir(
    episodeDir,
    "9x16",
    path.join(REPO_ROOT, ".agent-tmp", "hf-stage", `${ep}-9x16`),
  );
  const douyinFullTmp = path.join(REPO_ROOT, ".agent-tmp", "hf-stage", `${ep}-douyin-raw.mp4`);
  const douyinMp4 = path.join(distDir, "douyin_9x16.mp4");
  console.log(`\n[render:all] 2/3 Rendering Douyin 9:16 (60fps) -> ${douyinMp4}`);
  runHyperframes([
    "render",
    stage9x16,
    "--fps",
    "60",
    "--quality",
    "high",
    "--workers",
    workers,
    "--output",
    douyinFullTmp,
  ]);

  const [dyStart, dyEnd] = alignment.douyin_clip_range_sec;
  if (dyStart > 0.05 || dyEnd < alignment.duration_sec - 0.5) {
    execFileSync(
      "ffmpeg",
      [
        "-y",
        "-ss",
        dyStart.toFixed(3),
        "-to",
        dyEnd.toFixed(3),
        "-i",
        douyinFullTmp,
        "-c",
        "copy",
        douyinMp4,
      ],
      { stdio: "inherit" },
    );
  } else {
    fs.copyFileSync(douyinFullTmp, douyinMp4);
  }

  // 3. 独立生成小红书 3:4 (1080x1440) 原生手账图文套卡（彻底与视频截帧解耦）
  fs.rmSync(xhsDir, { recursive: true, force: true });
  fs.mkdirSync(xhsDir, { recursive: true });
  console.log(`\n[render:all] 3/3 Rendering 5 native Editorial Warm Xiaohongshu 3:4 PNG cards -> ${xhsDir}`);
  const xhsCardNames = renderNativeXhsCards(ep, xhsDir);
  const xhsCards = xhsCardNames.map((f) => `xhs_cards/${f}`);

  const meta = {
    episode_id: storyboard.episode_id,
    title: storyboard.title,
    track: storyboard.track,
    duration_sec: alignment.duration_sec,
    douyin_clip_range_sec: alignment.douyin_clip_range_sec,
    artifacts: {
      bilibili_mp4: "bilibili_16x9.mp4",
      douyin_mp4: "douyin_9x16.mp4",
      xhs_cards: xhsCards,
    },
    publish_copy: {
      bilibili: {
        title: storyboard.hook_title_bilibili,
        tags: storyboard.tags,
        desc: `${storyboard.title}｜AI 编程时代不再死背命令，用存档点与平行宇宙彻底告别改废代码。`,
      },
      douyin: {
        title: storyboard.hook_title_douyin,
        tags: storyboard.tags,
        comment_hook: "你被 AI 改废过最惨的一次项目是什么？评论区聊聊，点赞最高送完整工作流模板。",
      },
      xiaohongshu: {
        title: storyboard.hook_title_xhs,
        tags: storyboard.tags,
        comment_hook: "想要这套 AI 编程防改废提示词清单，评论区扣【存档】直接发你。",
      },
    },
  };
  fs.writeFileSync(path.join(distDir, "meta.json"), JSON.stringify(meta, null, 2), "utf-8");
  console.log(`\n[render:all] DONE: ${distDir}`);
}

main();
