import fs from "node:fs";
import path from "node:path";

const STUDIO_DIR = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(STUDIO_DIR, "..", "..");

function parseArg(flag: string): string | undefined {
  const idx = process.argv.indexOf(flag);
  return idx >= 0 && idx + 1 < process.argv.length ? process.argv[idx + 1] : undefined;
}

interface BeatSpec {
  beat_id: string;
  title: string;
  recording_spec?: {
    stage_commands?: string[];
    clipboard_prompt?: string;
    walkthrough_steps?: string[];
  };
}

function main(): void {
  const ep = parseArg("--episode") ?? "ep01-no-need-learn-git";
  const beatId = parseArg("--beat") ?? "beat_03";
  const sbPath = path.join(REPO_ROOT, "episodes", ep, "storyboard.json");
  if (!fs.existsSync(sbPath)) {
    throw new Error(`storyboard.json not found: ${sbPath}`);
  }
  const sb = JSON.parse(fs.readFileSync(sbPath, "utf-8")) as { beats: BeatSpec[] };
  const beat = sb.beats.find((b) => b.beat_id === beatId || b.beat_id.startsWith(beatId));
  if (!beat) {
    throw new Error(`Beat '${beatId}' not found in ${sbPath}`);
  }

  const stageCmds = beat.recording_spec?.stage_commands ?? [
    "git init -b main",
    'Set-Content -Path "app.ts" -Value "export const version = 1;"',
    "git add . ; git commit -m 'chore: initial checkpoint'",
  ];
  const clipboardPrompt =
    beat.recording_spec?.clipboard_prompt ??
    "在开始重构前，先帮我打一个 Git 存档点，然后开一条新的实验分支尝试这个功能。";
  const steps = beat.recording_spec?.walkthrough_steps ?? [
    "1. 打开 OpenScreen 并开启 Click Auto-Zoom（60fps, 1920x1080）",
    "2. 在 IDE / 终端按下 Ctrl+V 粘贴已准备好的自然语言指令并回车",
    "3. 录制 15~30 秒后导出至 episodes/" + ep + "/recordings/",
  ];

  const outScript = path.join(REPO_ROOT, ".agent-tmp", `stage-${beat.beat_id}.ps1`);
  fs.mkdirSync(path.dirname(outScript), { recursive: true });

  const ps1 = [
    "$ErrorActionPreference = 'Stop'",
    `$demoDir = '${path.join(REPO_ROOT, ".agent-tmp", "demo-project", beat.beat_id)}'`,
    "if (Test-Path $demoDir) { Remove-Item $demoDir -Recurse -Force }",
    "New-Item -ItemType Directory -Path $demoDir -Force | Out-Null",
    "Set-Location $demoDir",
    ...stageCmds,
    `Set-Clipboard -Value @'\n${clipboardPrompt}\n'@`,
    "Write-Host '==================================================' -ForegroundColor Cyan",
    `Write-Host 'Stage ready for ${ep} / ${beat.beat_id} (${beat.title})' -ForegroundColor Green`,
    "Write-Host 'Clipboard loaded with prompt. Follow these 3 steps:' -ForegroundColor Yellow",
    ...steps.map((s) => `Write-Host '  ${s.replace(/'/g, "''")}'`),
    "Write-Host '==================================================' -ForegroundColor Cyan",
    "",
  ].join("\n");

  fs.writeFileSync(outScript, ps1, "utf-8");
  console.log(`[stage] Generated 60s manual capture helper: ${outScript}`);
}

main();
