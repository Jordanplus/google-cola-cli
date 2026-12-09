---
log:
2026-12-09: After merging upstream, `--timeout` is an idle limit (seconds without output; `0` = none), not a total; rewrote the long-job advice accordingly.
2026-12-09: Initial measurements of the hardware behind each runtime type (`examples/probe_hardware.py`), the allocation outcome of each, and how to run long jobs. Measured from a Colab account on the CLI branch that added `--assign-timeout`.
---

# Runtime Hardware and Long Jobs

## Why this matters
The accelerator choice also decides the host VM: its vCPUs and RAM. A CPU-bound job (compilers, simulators,
synthesis) gains nothing from the GPU or TPU itself, only from the host. The Colab UI does not show the host size,
so it was measured.

## Method
`examples/probe_hardware.py` prints `os.cpu_count()`, the scheduler affinity, `lscpu`, `/proc/meminfo`, the root
disk, `nvidia-smi` and the TPU device nodes. Each runtime type got one `colab run` (allocate, run, release), one at a
time, on 2026-12-09 between 22:32 and 22:54 (UTC+8). `colab sessions` showed no assignment left after each batch.

## Results

| Runtime (`colab run` flags) | vCPUs | CPU | RAM | Root disk | Accelerator | Allocation |
|---|---|---|---|---|---|---|
| CPU (none) | 2 | Intel Xeon @ 2.20 GHz (1 core × 2 threads) | 12.7 GiB | 226 GiB | — | OK |
| `--gpu T4` | 2 | Intel Xeon @ 2.00 GHz (1 core × 2 threads) | 12.7 GiB | 236 GiB | Tesla T4, 15360 MiB | OK |
| `--gpu L4` | — | — | — | — | — | `503 Service Unavailable` on the POST, twice |
| `--gpu G4` | — | — | — | — | — | `503 Service Unavailable` on the POST, twice |
| `--gpu A100` | — | — | — | — | — | `503 Service Unavailable` on the POST, twice |
| `--tpu v5e1` | 24 | AMD EPYC 7B13 (12 cores × 2 threads) | 47.0 GiB | 225 GiB | 1 TPU device | `ReadTimeout (read timeout=120)` twice with the default; OK with `--assign-timeout 600` (237 s for the whole run) |
| `--tpu v6e1` | — | — | — | — | — | `ReadTimeout (read timeout=120)` twice with the default; `502 Bad Gateway` after about 240 s with `--assign-timeout 600` |

All measured VMs ran Ubuntu 24.04 on x86_64, and none had a cgroup CPU limit (`cpu.max` = `max`).

Not measured: `--gpu H100` (greyed out in the UI for this account) and the UI's High-RAM option (the CLI has no flag
for it).

Reading the errors:
- `503 Service Unavailable` on the POST of `/tun/m/assign`: no machine of that type was free at the time. A missing
  entitlement is a `400` instead (`colab new` prints a friendly message for that).
- `ReadTimeout ... (read timeout=120)`: the HTTP session's default timeout, not the backend; raise it with
  `--assign-timeout` (docs/01_session_management.md, docs/05_run_command.md).
- `502 Bad Gateway` after a long wait: the backend gave up; retry later.

Takeaway: for CPU-bound work the v5e1 runtime's host (24 vCPUs, 47 GiB) is about twelve times the CPU runtime;
CPU and T4 runtimes have 2 vCPUs. Availability changes over time and by subscription tier, so measure again before
planning around a runtime.

## Long jobs
- `--timeout` on `colab run` / `colab exec` is an idle limit, not a total: the run fails with `TimeoutError` when the
  kernel sends nothing for that many seconds (default 30; `0` means no limit; `src/colab_cli/runtime.py`). For a long
  job, print progress more often than `--timeout`, or set it above the longest silent stretch (a step that prints
  nothing for 20 minutes needs `--timeout 1800` or more). `--timeout 0` also works, but then a hung kernel is never
  detected.
- Print progress with `print(..., flush=True)`: output through a pipe or a non-interactive kernel is buffered, so
  progress would not reach the CLI until the end, and the idle limit would fire meanwhile.
- Before a long job, run a short probe (40–60 s, one line every 10 s with `flush=True`) with the `--timeout` you plan
  to use, and check that the lines arrive as they are printed (not all at the end) and nothing raises `TimeoutError`.
- While it runs, `colab status` or `colab sessions` shows the session; `colab stop` releases a wedged or unneeded
  runtime. For a TPU, add `--assign-timeout 600` so the allocation itself does not time out.
