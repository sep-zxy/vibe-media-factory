import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const STUDIO_DIR = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(STUDIO_DIR, "..", "..");

type AspectKey = "16x9" | "9x16" | "3x4";

const ASPECT_DIMS: Record<AspectKey, { width: number; height: number }> = {
  "16x9": { width: 1920, height: 1080 },
  "9x16": { width: 1080, height: 1920 },
  "3x4": { width: 1080, height: 1440 },
};

function parseArg(flag: string): string | undefined {
  const idx = process.argv.indexOf(flag);
  return idx >= 0 && idx + 1 < process.argv.length ? process.argv[idx + 1] : undefined;
}

/**
 * 在 .agent-tmp/hf-stage/<ep>-<aspect>/ 构建独立可被 hyperframes 识别的视口入口，
 * 避免直接修改原始 composition.html，并保持相对资源路径全部可用。
 */
export function prepareAspectProjectDir(
  episodeDir: string,
  aspect: AspectKey,
  outStageDir: string,
): string {
  const compPath = path.join(episodeDir, "composition.html");
  if (!fs.existsSync(compPath)) {
    throw new Error(`composition.html not found in ${episodeDir}`);
  }
  const dims = ASPECT_DIMS[aspect];
  fs.mkdirSync(outStageDir, { recursive: true });

  // 复制 composition.html 并替换 root 的 data-aspect / data-width / data-height
  let html = fs.readFileSync(compPath, "utf-8");
  html = html
    .replace(/data-aspect="[^"]*"/, `data-aspect="${aspect}"`)
    .replace(/data-width="[^"]*"/, `data-width="${dims.width}"`)
    .replace(/data-height="[^"]*"/, `data-height="${dims.height}"`);

  // 将相对路径 ../../apps/studio/brand/ 改写为到 outStageDir 的相对路径，并把 ./aligned/ ./recordings/ 链接过来
  const relBrand = path.relative(outStageDir, path.join(STUDIO_DIR, "brand")).replace(/\\/g, "/");
  const relStudioNodeModules = path.relative(outStageDir, path.join(STUDIO_DIR, "node_modules")).replace(/\\/g, "/");
  html = html
    .replace(/\.\.\/\.\.\/apps\/studio\/brand/g, relBrand)
    .replace(/\.\.\/\.\.\/apps\/studio\/node_modules/g, relStudioNodeModules);

  // 复制或链接当期资产（aligned, recordings, storyboard.json）到 stage 目录，确保 hyperframes 静态服务器同源可访问
  for (const sub of ["aligned", "recordings"]) {
    const srcSub = path.join(episodeDir, sub);
    const dstSub = path.join(outStageDir, sub);
    if (fs.existsSync(srcSub)) {
      if (fs.existsSync(dstSub)) {
        fs.rmSync(dstSub, { recursive: true, force: true });
      }
      fs.cpSync(srcSub, dstSub, { recursive: true });
    }
  }
  const sbSrc = path.join(episodeDir, "storyboard.json");
  if (fs.existsSync(sbSrc)) {
    fs.copyFileSync(sbSrc, path.join(outStageDir, "storyboard.json"));
  }
  const tlSrc = path.join(episodeDir, "timeline.js");
  if (fs.existsSync(tlSrc)) {
    fs.copyFileSync(tlSrc, path.join(outStageDir, "timeline.js"));
  }

  // 把 brand 资产也拷贝进 stage/_brand，避免静态服务器越出 projectDir 拒绝访问父目录
  const localBrandDir = path.join(outStageDir, "_brand");
  if (fs.existsSync(localBrandDir)) {
    fs.rmSync(localBrandDir, { recursive: true, force: true });
  }
  fs.cpSync(path.join(STUDIO_DIR, "brand"), localBrandDir, { recursive: true });

  const localGsapDir = path.join(outStageDir, "_vendor", "gsap");
  fs.mkdirSync(localGsapDir, { recursive: true });
  fs.copyFileSync(
    path.join(STUDIO_DIR, "node_modules", "gsap", "dist", "gsap.min.js"),
    path.join(localGsapDir, "gsap.min.js"),
  );

  html = html
    .replaceAll(relBrand, "./_brand")
    .replaceAll(`${relStudioNodeModules}/gsap/dist/gsap.min.js`, "./_vendor/gsap/gsap.min.js");

  fs.writeFileSync(path.join(outStageDir, "index.html"), html, "utf-8");
  return outStageDir;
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
  const episodeDir = path.join(REPO_ROOT, "episodes", ep);
  const alignPath = path.join(episodeDir, "aligned", "alignment.json");
  if (!fs.existsSync(alignPath)) {
    throw new Error(`alignment.json not found: ${alignPath}`);
  }
  const alignment = JSON.parse(fs.readFileSync(alignPath, "utf-8")) as {
    duration_sec: number;
    beats: Array<{ beat_id: string; xhs_peak_snapshot_sec: number }>;
  };

  const snapOutRoot = path.join(REPO_ROOT, ".agent-tmp", "snapshots", ep);
  fs.mkdirSync(snapOutRoot, { recursive: true });

  const sampleTimes = alignment.beats
    .map((b) => Math.min(Math.max(0.4, b.xhs_peak_snapshot_sec), Math.max(0.5, alignment.duration_sec - 0.3)))
    .map((t) => t.toFixed(2));
  const atArg = sampleTimes.join(",");

  for (const aspect of ["16x9", "9x16"] as AspectKey[]) {
    const stageDir = prepareAspectProjectDir(
      episodeDir,
      aspect,
      path.join(REPO_ROOT, ".agent-tmp", "hf-stage", `${ep}-${aspect}`),
    );
    console.log(`\n[studio:check] Running hyperframes check (${aspect}) ...`);
    runHyperframes(["check", stageDir, "--samples", "6", "--no-craft", "--no-cache"]);

    const aspectSnapDir = path.join(snapOutRoot, aspect);
    fs.mkdirSync(aspectSnapDir, { recursive: true });
    console.log(`[studio:check] Capturing snapshots (${aspect}) at ${atArg} ...`);
    runHyperframes(["snapshot", stageDir, "--at", atArg, "--output", aspectSnapDir]);
  }

  console.log(`\n[studio:check] ALL CHECKS PASSED. Snapshots saved under ${snapOutRoot}`);
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, "/")}` || process.argv[1]?.endsWith("verify-visuals.ts")) {
  main();
}
