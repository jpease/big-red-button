"""Deterministic tests for collector modules."""

from types import SimpleNamespace

from big_red_button.collectors import (
    cpu_memory,
    disks,
    foreground_app,
    gpu,
    installed_apps,
    network,
    processes,
    system,
    temperatures,
)


def test_collect_system_info(monkeypatch):
    monkeypatch.setattr(system.psutil, "boot_time", lambda: 100.0)
    monkeypatch.setattr(system.time, "time", lambda: 150.0)
    monkeypatch.setattr(system.getpass, "getuser", lambda: "artist")
    monkeypatch.setattr(system.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(system.platform, "release", lambda: "23.1")
    monkeypatch.setattr(system.platform, "version", lambda: "v")
    monkeypatch.setattr(system.platform, "node", lambda: "host")
    monkeypatch.setattr(system.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(system.platform, "processor", lambda: "m3")
    monkeypatch.setattr(system.platform, "python_version", lambda: "3.12.1")

    info = system.collect_system_info()

    assert info["platform"] == "Darwin"
    assert info["hostname"] == "host"
    assert info["uptime_seconds"] == 50.0
    assert info["user"] == "artist"


def test_collect_cpu_memory(monkeypatch):
    monkeypatch.setattr(
        cpu_memory.psutil,
        "cpu_percent",
        lambda interval=None, percpu=False: [10.0, 20.0] if percpu else 15.0,
    )
    monkeypatch.setattr(
        cpu_memory.psutil,
        "cpu_count",
        lambda logical=True: 8 if logical else 4,
    )
    monkeypatch.setattr(
        cpu_memory.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(
            total=100, available=60, used=40, free=20, percent=40.0
        ),
    )
    monkeypatch.setattr(
        cpu_memory.psutil,
        "swap_memory",
        lambda: SimpleNamespace(total=50, used=10, free=40, percent=20.0),
    )

    info = cpu_memory.collect_cpu_memory(sample_count=2, sample_interval=0.01)

    assert info["cpu_count_logical"] == 8
    assert len(info["cpu_samples"]) == 2
    assert info["virtual_memory"]["percent"] == 40.0


def test_collect_disks(monkeypatch):
    monkeypatch.setattr(
        disks.psutil,
        "disk_partitions",
        lambda all=True: [
            SimpleNamespace(
                device="disk0", mountpoint="/", fstype="apfs", opts="rw"
            )
        ],
    )
    monkeypatch.setattr(
        disks.psutil,
        "disk_usage",
        lambda _: SimpleNamespace(total=100, used=20, free=80, percent=20.0),
    )
    monkeypatch.setattr(
        disks.psutil,
        "disk_io_counters",
        lambda perdisk=True: {
            "disk0": SimpleNamespace(
                read_count=1,
                write_count=2,
                read_bytes=3,
                write_bytes=4,
                read_time=5,
                write_time=6,
            )
        },
    )

    info = disks.collect_disks()

    assert len(info["partitions"]) == 1
    assert info["io_counters"]["disk0"]["read_count"] == 1


def test_collect_network(monkeypatch):
    monkeypatch.setattr(
        network.psutil,
        "net_if_addrs",
        lambda: {
            "en0": [
                SimpleNamespace(
                    family="AF_INET",
                    address="10.0.0.1",
                    netmask="255.255.255.0",
                    broadcast="10.0.0.255",
                    ptp=None,
                )
            ]
        },
    )
    monkeypatch.setattr(
        network.psutil,
        "net_if_stats",
        lambda: {
            "en0": SimpleNamespace(isup=True, duplex=2, speed=1000, mtu=1500)
        },
    )
    monkeypatch.setattr(
        network.psutil,
        "net_io_counters",
        lambda pernic=True: {
            "en0": SimpleNamespace(
                bytes_sent=1,
                bytes_recv=2,
                packets_sent=3,
                packets_recv=4,
                errin=0,
                errout=0,
                dropin=0,
                dropout=0,
            )
        },
    )
    monkeypatch.setattr(network.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        network,
        "safe_run",
        lambda cmd, timeout=10: {
            "returncode": 0,
            "stdout": "pong",
            "stderr": "",
            "cmd": cmd,
        },
    )

    info = network.collect_network(["storage.local"])

    assert "en0" in info["interfaces"]
    assert info["storage_host_checks"][0]["returncode"] == 0


def test_collect_processes(monkeypatch):
    fake_procs = [
        SimpleNamespace(
            info={
                "pid": 1,
                "name": "A",
                "username": "user",
                "cpu_percent": 20.0,
                "memory_info": SimpleNamespace(rss=10, vms=20),
                "cmdline": ["python", "--secret"],
            }
        ),
        SimpleNamespace(
            info={
                "pid": 2,
                "name": "B",
                "username": "user",
                "cpu_percent": 10.0,
                "memory_info": SimpleNamespace(rss=30, vms=40),
                "cmdline": ["bash", "-c", "something"],
            }
        ),
    ]
    monkeypatch.setattr(
        processes.psutil, "process_iter", lambda attrs=None: fake_procs
    )

    info = processes.collect_processes(max_processes=1)

    assert info["top_processes_by_cpu"][0]["pid"] == 1
    assert info["top_processes_by_cpu"][0]["cmdline"] == ["python"]
    assert info["top_processes_by_memory"][0]["pid"] == 2


def test_collect_gpu_info(monkeypatch):
    monkeypatch.setattr(gpu.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        gpu,
        "safe_run",
        lambda cmd, timeout=5: {
            "returncode": 0,
            "stdout": "ok",
            "stderr": "",
            "cmd": cmd,
        },
    )

    info = gpu.collect_gpu_info()

    assert info["platform"] == "Darwin"
    assert info["nvidia_smi"] == "ok"
    assert "system_profiler" in info


def test_collect_temperatures(monkeypatch):
    monkeypatch.setattr(temperatures.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        temperatures.psutil,
        "sensors_temperatures",
        lambda: {
            "coretemp": [
                SimpleNamespace(
                    label="CPU", current=50.0, high=90.0, critical=100.0
                )
            ]
        },
    )
    monkeypatch.setattr(
        temperatures,
        "safe_run",
        lambda cmd, timeout=3: {
            "returncode": 0,
            "stdout": "thermal",
            "stderr": "",
            "cmd": cmd,
        },
    )

    info = temperatures.collect_temperatures()

    assert "sensors" in info
    assert info["powermetrics"] == "thermal"


def test_collect_foreground_app(monkeypatch):
    monkeypatch.setattr(foreground_app.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        foreground_app,
        "safe_run",
        lambda cmd: {
            "returncode": 0,
            "stdout": "Finder\n",
            "stderr": "",
            "cmd": cmd,
        },
    )

    info = foreground_app.collect_foreground_app()

    assert info["method"] == "osascript"
    assert info["app_name"] == "Finder"


def test_detect_installed_apps(monkeypatch):
    monkeypatch.setattr(installed_apps.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        installed_apps,
        "glob",
        lambda pattern: (
            ["/Applications/Pro Tools.app"]
            if "Pro Tools" in pattern
            else ["/Applications/Maya.app"]
            if "Maya" in pattern
            else []
        ),
    )
    monkeypatch.setattr(
        installed_apps,
        "safe_run",
        lambda cmd: {
            "returncode": 0,
            "stdout": 'kMDItemVersion = "1.0"',
            "stderr": "",
            "cmd": cmd,
        },
    )

    info = installed_apps.detect_installed_apps()

    assert "Pro Tools" in info
    assert info["Pro Tools"]["path"] == "/Applications/Pro Tools.app"
