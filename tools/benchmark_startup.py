"""Measure launch -> first painted workspace, including bootloader extraction.

python tools/benchmark_startup.py --exe dist/LMPT!.exe --runs 3 --output build/diagnostics/onefile.json
Runs sequentially without discarding OS filesystem caches; first launch is reported
separately. No cold-cache claim is made. Each probe closes and cleans its workspace.
"""
import argparse,json,os,statistics,subprocess,tempfile,time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe",required=True,type=Path)
    parser.add_argument("--runs",type=int,default=3)
    parser.add_argument("--output",required=True,type=Path)
    args = parser.parse_args()
    rows = []
    with tempfile.TemporaryDirectory(prefix="lmpt-benchmark-") as temporary:
        for number in range(args.runs):
            report = Path(temporary)/f"run-{number}.json"
            start = time.perf_counter()
            options = {}
            if os.name == "nt":
                options["startupinfo"] = subprocess.STARTUPINFO()
                options["startupinfo"].dwFlags |= subprocess.STARTF_USESHOWWINDOW
                options["startupinfo"].wShowWindow = 0
            result = subprocess.run([str(args.exe.resolve()),"--startup-report",str(report),
                                     "--quit-after-startup"],env=dict(os.environ,QT_QPA_PLATFORM="offscreen"),
                                    timeout=120,**options)
            if result.returncode or not report.exists():
                raise RuntimeError(f"Startup probe failed: exit {result.returncode}")
            row = json.loads(report.read_text(encoding="utf-8"))
            row["launch_to_ready"] = row["ready_counter"]-start
            row.pop("ready_counter")
            rows.append(row)
            print(f"Run {number+1}: {row['launch_to_ready']:.3f}s",flush=True)
    output = dict(executable=str(args.exe),bytes=args.exe.stat().st_size,runs=rows,
                  first_seconds=rows[0]["launch_to_ready"],
                  median_seconds=statistics.median(row["launch_to_ready"] for row in rows),
                  method="Sequential offscreen first-paint probes; OS caches retained; extraction included")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(output,indent=2),encoding="utf-8")
    print(f"Median: {output['median_seconds']:.3f}s")


if __name__ == "__main__":
    main()
