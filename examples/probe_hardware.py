# Report the hardware of the Colab VM this runs on: vCPUs, CPU model, RAM, disk, GPU, TPU devices.
# It reads system information only. One VM per runtime type, released afterwards:
#
#     colab run probe_hardware.py                                   # CPU
#     colab run --gpu T4 probe_hardware.py
#     colab run --tpu v5e1 --assign-timeout 600 probe_hardware.py   # a TPU can take > 120 s to allocate
#
# Results of 2026-12-09: docs/06_runtime_hardware.md.
import glob
import os
import shutil
import subprocess


def sh(cmd):
    try:
        return subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=30
        ).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return f"error: {e}"


mem = {}
for line in open("/proc/meminfo"):
    k, v = line.split(":", 1)
    mem[k] = int(v.split()[0])
lscpu = {}
for line in sh("lscpu").splitlines():
    if ":" in line:
        k, v = line.split(":", 1)
        lscpu[k.strip()] = v.strip()
du = shutil.disk_usage("/")
print(f"cpu_count={os.cpu_count()} affinity={len(os.sched_getaffinity(0))}", flush=True)
print(
    f"model={lscpu.get('Model name')} arch={lscpu.get('Architecture')} sockets={lscpu.get('Socket(s)')} "
    f"cores_per_socket={lscpu.get('Core(s) per socket')} threads_per_core={lscpu.get('Thread(s) per core')}",
    flush=True,
)
print(
    f"mem_total_gib={mem['MemTotal'] / 2**20:.1f} mem_available_gib={mem['MemAvailable'] / 2**20:.1f}",
    flush=True,
)
print(
    f"disk_root_total_gib={du.total / 2**30:.0f} free_gib={du.free / 2**30:.0f}",
    flush=True,
)
print(f"cgroup_cpu_max={sh('cat /sys/fs/cgroup/cpu.max 2>/dev/null')}", flush=True)
print(
    f"gpu={sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null') or 'none'}",
    flush=True,
)
print(
    f"tpu_devices={len(glob.glob('/dev/accel*')) + len(glob.glob('/dev/vfio/[0-9]*'))}",
    flush=True,
)
print(f"os={sh('. /etc/os-release; echo $PRETTY_NAME')}", flush=True)
