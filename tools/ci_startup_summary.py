"""Print a Markdown table comparing single-file and folder startup results.

python tools/ci_startup_summary.py ONEFILE.json FOLDER.json FOLDER_DIR  (FOLDER_DIR: dist/LMPT)
Used by CI to fill the job summary page.
"""
import json,sys
from pathlib import Path


def folder_bytes(path):
    return sum(item.stat().st_size for item in Path(path).rglob("*") if item.is_file())


def main(onefile,folder,folder_dir):
    rows = []
    for label,path,size in (("Single-file",onefile,None),("Folder (installed)",folder,folder_bytes(folder_dir))):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        samples = ", ".join(f"{run['launch_to_ready']:.2f}" for run in data["runs"])
        size = data["bytes"] if size is None else size
        rows.append(f"| {label} | {samples} | **{data['median_seconds']:.2f}** | "
                    f"{data['first_seconds']:.2f} | {size/2**20:.1f} |")
    print("## Startup time on GitHub Windows runner\n")
    print("| Build | Launch to first paint samples (s) | Median (s) | First run (s) | Size (MiB) |")
    print("| --- | --- | --- | --- | --- |")
    print("\n".join(rows))
    print("\nOffscreen Qt, sequential runs, OS caches kept. A shared cloud VM, so "
          "compare the two builds with each other rather than with a desktop PC.")


if __name__ == "__main__":
    main(*sys.argv[1:4])
