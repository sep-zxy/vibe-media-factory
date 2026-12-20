import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import sharp from "sharp";

const STUDIO_DIR = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(STUDIO_DIR, "..", "..");
const AVATAR_DIR = path.join(STUDIO_DIR, "brand", "assets", "avatar");
const BASE_CANDIDATE = path.join(STUDIO_DIR, "brand", "assets", "ip_candidates", "capybara.png");
const TMP_DIR = path.join(REPO_ROOT, ".agent-tmp", "ip_gen_capybara");
const RAW_PICTURES_PS1 = "C:\\Code\\codex\\dev-tools\\raw-pictures.ps1";

interface AvatarSpec {
  filename: string;
  expression: string;
  pose: string;
  reuseBase?: boolean;
}

const VARIANTS: AvatarSpec[] = [
  {
    filename: "explain_closed.png",
    expression: "calm friendly chill capybara smile with mouth closed, relaxed eyes behind tiny round glasses",
    pose: "holding warm coffee cup, lanyard staff badge",
    reuseBase: true,
  },
  {
    filename: "explain_open.png",
    expression: "cheerful talking expression with mouth slightly open mid-explanation, warm friendly eyes",
    pose: "same chill capybara with lanyard staff badge and tiny round glasses, raising one paw gently as if explaining an easy tip",
  },
  {
    filename: "shocked.png",
    expression: "comically shocked wide round eyes, tiny mouth open in surprise, sweat drop near temple, glasses slightly tilted",
    pose: "same capybara with lanyard badge raising both little paws in playful panic",
  },
  {
    filename: "sarcastic.png",
    expression: "knowing half-lidded unimpressed chill eyes, subtle witty smirk",
    pose: "same capybara with lanyard badge sipping coffee calmly with one paw resting on hip",
  },
  {
    filename: "coding.png",
    expression: "focused determined cute eyes looking ahead, tiny confident smile",
    pose: "same capybara with lanyard badge and tiny round glasses typing happily on a pastel mini keyboard",
  },
  {
    filename: "summary.png",
    expression: "beaming happy proud smile with squinted joyful eyes",
    pose: "same capybara with lanyard badge giving a clear cute thumbs-up gesture",
  },
];

function runRawPicturesEdit(prompt: string, outPath: string, refImage: string): void {
  if (!fs.existsSync(RAW_PICTURES_PS1)) {
    throw new Error(`raw-pictures.ps1 not found at ${RAW_PICTURES_PS1}`);
  }
  const args = [
    "-NoProfile",
    "-ExecutionPolicy",
    "Bypass",
    "-File",
    RAW_PICTURES_PS1,
    "-Prompt",
    prompt,
    "-Out",
    outPath,
    "-Image",
    refImage,
    "-Quality",
    "medium",
    "-Size",
    "1024x1024",
    "-Style",
    "adorable stylized designer toy mascot, clean soft 2D vector illustration with warm pastel shading",
    "-Constraints",
    "pure solid flat white #FFFFFF background only, no scenery, no shadow on background, no text, no watermark",
    "-Force",
  ];
  console.log(`[ip:gen] Generating ${path.basename(outPath)} from capybara base ...`);
  execFileSync("powershell", args, { stdio: "inherit" });
}

/**
 * 基于四角纯白背景泛洪透明化（BFS），保护角色内部高光与白色眼白，输出 512x512 RGBA PNG。
 */
async function removeWhiteBackgroundToRgba(inputPath: string, outputPath: string): Promise<void> {
  const { data, info } = await sharp(inputPath)
    .ensureAlpha()
    .raw()
    .toBuffer({ resolveWithObject: true });

  const { width, height, channels } = info;
  const out = Buffer.from(data);

  const visited = new Uint8Array(width * height);
  const queue = new Int32Array(width * height);
  let head = 0;
  let tail = 0;

  const isNearWhite = (pIdx: number): boolean => {
    const i = pIdx * channels;
    const r = out[i] ?? 0;
    const g = out[i + 1] ?? 0;
    const b = out[i + 2] ?? 0;
    return r >= 238 && g >= 238 && b >= 238 && Math.abs(r - g) < 16 && Math.abs(g - b) < 16;
  };

  const pushIfBg = (x: number, y: number): void => {
    const p = y * width + x;
    if (visited[p] === 0 && isNearWhite(p)) {
      visited[p] = 1;
      queue[tail++] = p;
    }
  };

  for (let x = 0; x < width; x++) {
    pushIfBg(x, 0);
    pushIfBg(x, height - 1);
  }
  for (let y = 0; y < height; y++) {
    pushIfBg(0, y);
    pushIfBg(width - 1, y);
  }

  while (head < tail) {
    const p = queue[head++]!;
    out[p * channels + 3] = 0;
    const x = p % width;
    const y = (p - x) / width;
    if (x > 0) pushIfBg(x - 1, y);
    if (x < width - 1) pushIfBg(x + 1, y);
    if (y > 0) pushIfBg(x, y - 1);
    if (y < height - 1) pushIfBg(x, y + 1);
  }

  fs.mkdirSync(path.dirname(outputPath), { recursive: true });
  await sharp(out, { raw: { width, height, channels } })
    .resize(512, 512, { fit: "contain", background: { r: 0, g: 0, b: 0, alpha: 0 } })
    .png()
    .toFile(outputPath);
}

async function main(): Promise<void> {
  if (!fs.existsSync(BASE_CANDIDATE)) {
    throw new Error(`Base capybara image not found: ${BASE_CANDIDATE}`);
  }
  const forceRegen = process.argv.includes("--force");
  fs.mkdirSync(AVATAR_DIR, { recursive: true });
  fs.mkdirSync(TMP_DIR, { recursive: true });

  for (const spec of VARIANTS) {
    const outPath = path.join(AVATAR_DIR, spec.filename);
    if (spec.reuseBase) {
      await removeWhiteBackgroundToRgba(BASE_CANDIDATE, outPath);
      console.log(`[ip:gen] Converted base capybara to transparent RGBA: ${outPath}`);
      continue;
    }
    const rawPath = path.join(TMP_DIR, `raw_${spec.filename}`);
    if (!forceRegen && fs.existsSync(rawPath)) {
      await removeWhiteBackgroundToRgba(rawPath, outPath);
      console.log(`[ip:gen] Reused cached raw & updated RGBA: ${outPath}`);
      continue;
    }
    const editPrompt =
      `Keep the exact same adorable chill capybara character design, fur color, tiny round glasses, lanyard staff badge, ` +
      `and clean soft 2D designer-toy vector style from the reference image. ` +
      `Change ONLY the facial expression and paw pose to: ${spec.expression}. ${spec.pose}. ` +
      `Keep the background pure solid flat white #FFFFFF with zero drop shadow or floor.`;
    runRawPicturesEdit(editPrompt, rawPath, BASE_CANDIDATE);
    await removeWhiteBackgroundToRgba(rawPath, outPath);
    console.log(`[ip:gen] Saved transparent capybara avatar: ${outPath}`);
  }

  console.log("[ip:gen] All 6 capybara IP avatar variants ready.");
}

main().catch((err) => {
  console.error("[ip:gen] FATAL:", err);
  process.exit(1);
});
