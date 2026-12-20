import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { prepareAspectProjectDir } from "./verify-visuals.js";

const STUDIO_DIR = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(STUDIO_DIR, "..", "..");

function parseArg(flag: string): string | undefined {
  const idx = process.argv.indexOf(flag);
  return idx >= 0 && idx + 1 < process.argv.length ? process.argv[idx + 1] : undefined;
}

const FORBIDDEN_PATTERNS: Array<{ name: string; regex: RegExp }> = [
  { name: "Math.random()", regex: /\bMath\.random\s*\(/ },
  { name: "Date.now()", regex: /\bDate\.now\s*\(/ },
  { name: "performance.now()", regex: /\bperformance\.now\s*\(/ },
  { name: "setInterval()", regex: /\bsetInterval\s*\(/ },
  { name: "CSS @keyframes", regex: /@keyframes\b/ },
  { name: "video.play()", regex: /\.play\s*\(\s*\)/ },
  { name: "video.currentTime assignment", regex: /\.currentTime\s*=/ },
];

export function checkDeterministicContract(htmlPath: string): string[] {
  let src = fs.readFileSync(htmlPath, "utf-8");
  const tlJsPath = path.join(path.dirname(htmlPath), "timeline.js");
  if (fs.existsSync(tlJsPath)) {
    src += "\n" + fs.readFileSync(tlJsPath, "utf-8");
  }
  const issues: string[] = [];

  if (!src.includes('data-composition-id="main-stage"')) {
    issues.push('Missing data-composition-id="main-stage" on root container.');
  }
  if (!src.includes("window.__timelines")) {
    issues.push("Missing window.__timelines registration for GSAP timeline.");
  }
  if (!src.includes("paused: true")) {
    issues.push("GSAP timeline must be initialized with { paused: true }.");
  }

  for (const rule of FORBIDDEN_PATTERNS) {
    if (rule.regex.test(src)) {
      issues.push(`Contract 2.2 violation: forbidden non-deterministic or media pattern found: ${rule.name}`);
    }
  }
  return issues;
}

function main(): void {
  const ep = parseArg("--episode") ?? "ep01-no-need-learn-git";
  const targetArg = parseArg("--file");
  const htmlPath = targetArg
    ? path.resolve(targetArg)
    : path.join(REPO_ROOT, "episodes", ep, "composition.html");

  if (!fs.existsSync(htmlPath)) {
    throw new Error(`Composition file not found: ${htmlPath}`);
  }

  const contractIssues = checkDeterministicContract(htmlPath);
  if (contractIssues.length > 0) {
    console.error("[studio:lint] Contract 2.2 failures:");
    for (const i of contractIssues) console.error(`  - ${i}`);
    process.exit(1);
  }
  console.log(`[studio:lint] Contract 2.2 deterministic check PASSED: ${htmlPath}`);

  // 构建自包含 stage 目录后再执行官方 hyperframes lint（零 parent traversal）
  const stageDir = prepareAspectProjectDir(
    path.dirname(htmlPath),
    "16x9",
    path.join(REPO_ROOT, ".agent-tmp", "hf-stage", `${ep}-lint`),
  );
  const pnpmCmd = process.platform === "win32" ? "pnpm.cmd" : "pnpm";
  execFileSync(pnpmCmd, ["exec", "hyperframes", "lint", stageDir], {
    cwd: STUDIO_DIR,
    stdio: "inherit",
    shell: process.platform === "win32",
  });
  console.log("[studio:lint] hyperframes lint PASSED.");
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, "/")}` || process.argv[1]?.endsWith("lint-composition.ts")) {
  main();
}
