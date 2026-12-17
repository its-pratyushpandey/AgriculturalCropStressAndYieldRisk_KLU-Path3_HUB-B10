from pathlib import Path
import os, sys, time, json, subprocess
import nbformat, psutil
from nbclient import NotebookClient
from jupyter_client import KernelManager
from threading import Event, Thread

root = Path(__file__).resolve().parent
os.chdir(root)
os.environ.update(
    OMP_NUM_THREADS="3",
    OPENBLAS_NUM_THREADS="1",
    VECLIB_MAXIMUM_THREADS="1",
    MPLBACKEND="Agg",
    PYDEVD_DISABLE_FILE_VALIDATION="1",
    PYTHONDONTWRITEBYTECODE="1",
)
paths = sorted(Path("notebooks").glob("*.ipynb"))
assert len(paths) == 5 and [p.name[:2] for p in paths] == ["01", "02", "03", "04", "05"]
log = Path("reports/execution.json")
start = time.perf_counter()
results = []
Path("results/benchmarks.csv").unlink(missing_ok=True)
for path in paths:
    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    print("Executing", path.name, flush=True)
    timer = time.perf_counter()
    stop = Event()
    memory = []

    def monitor():
        while not stop.wait(0.2):
            procs = [psutil.Process()] + psutil.Process().children(recursive=True)
            total = 0
            for proc in procs:
                try:
                    total += proc.memory_info().rss
                except psutil.NoSuchProcess:
                    continue
            memory.append(total / 2**20)

    worker = Thread(target=monitor, daemon=True)
    worker.start()
    km = KernelManager(
        kernel_name="python3",
        transport="ipc",
        ip="/tmp/uc04-" + str(os.getpid()) + "-" + path.name[:2],
    )
    km.kernel_spec.argv[0] = sys.executable
    try:
        NotebookClient(
            nb,
            km=km,
            timeout=1200,
            allow_errors=False,
            resources={"metadata": {"path": str(path.parent.resolve())}},
        ).execute(cleanup_kc=True)
    finally:
        stop.set()
        worker.join()
    cells = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count for c in cells)
    for cell in cells:
        for output in cell.outputs:
            if output.output_type == "error" or output.get("name") == "stderr":
                raise RuntimeError(str(output))
    nbformat.validate(nb)
    nbformat.write(nb, path)
    results.append(
        dict(
            notebook=path.name,
            seconds=time.perf_counter() - timer,
            code_cells=len(cells),
            sampled_peak_MiB=max(memory),
        )
    )
    print(results[-1], flush=True)
    log.write_text(json.dumps(results, indent=2))
total = time.perf_counter() - start
Path("reports/end_to_end.json").write_text(
    json.dumps(
        dict(
            wall_seconds=total,
            delivered_per_second=500000 / total,
            peak_sampled_MiB=max(row["sampled_peak_MiB"] for row in results),
        ),
        indent=2,
    )
)
subprocess.run([sys.executable, "verify.py"], check=True)
