"""Portable checks for a checkout without local recordings or rendered media."""
import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

TMP = Path(".agent-tmp")
APPS = [Path("apps") / name for name in ("radar", "audio-align", "distributor")]
STUDIO = Path("apps/studio")


def lint():
    from jsonschema.validators import validator_for

    validators = {}
    for name in ("alignment", "storyboard", "topic_brief"):
        schema = json.loads(Path(f"schemas/{name}.schema.json").read_text("utf-8"))
        cls = validator_for(schema)
        cls.check_schema(schema)
        validators[name] = cls(schema)

    for episode in sorted(Path("episodes").iterdir()):
        if not episode.is_dir():
            continue
        validators["storyboard"].validate(json.loads((episode / "storyboard.json").read_text("utf-8")))
        aligned = episode / "aligned/alignment.json"
        if aligned.is_file():
            validators["alignment"].validate(json.loads(aligned.read_text("utf-8")))
        subprocess.run(["node", "--check", episode / "timeline.js"], check=True)
        print(f"Validated {episode.name}")
    subprocess.run(["node", "--check", STUDIO / "brand/ip-avatar.js"], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["check-tmp", "lint", "test", "build"])
    task = parser.parse_args().task
    if TMP.is_symlink() or TMP.is_junction():
        raise SystemExit("Refusing redirected .agent-tmp")
    TMP.mkdir(exist_ok=True)
    if task == "check-tmp":
        if any(TMP.iterdir()):
            raise SystemExit(".agent-tmp is not empty")
        return
    if task == "lint":
        lint()
        return
    with TemporaryDirectory(prefix=f"{task}-", dir=TMP) as out:
        for app in APPS:
            if task == "test":
                subprocess.run(["uv", "run", "--locked", "--project", app, "pytest",
                                "-p", "no:cacheprovider", "--basetemp", Path(out) / app.name,
                                app / "tests"], check=True)
            else:
                subprocess.run(["uv", "build", "--wheel", "--out-dir", out, app], check=True)
        if task == "build":
            subprocess.run(["node", STUDIO / "node_modules/typescript/bin/tsc",
                            "--project", STUDIO, "--outDir", Path(out) / "studio"], check=True)


if __name__ == "__main__":
    main()
