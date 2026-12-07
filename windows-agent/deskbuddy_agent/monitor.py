"""CPU / RAM / schijf / temperatuur."""
from __future__ import annotations

import socket
import subprocess
import threading
import time
from typing import Any, Dict, Optional

import psutil

NO_WINDOW = 0x08000000


class SystemMonitor:
    def __init__(self):
        psutil.cpu_percent(None)
        self._temp: Optional[float] = None
        self._temp_checked = 0.0
        self._temp_supported = True
        self._lock = threading.Lock()

    def temperature(self) -> Optional[float]:
        if not self._temp_supported:
            return None
        if time.time() - self._temp_checked < 30:
            return self._temp
        self._temp_checked = time.time()
        threading.Thread(target=self._read_temp, daemon=True).start()
        return self._temp

    def _read_temp(self) -> None:
        # 1) LibreHardwareMonitor / OpenHardwareMonitor (als die draait), 2) ACPI-thermal zone (vaak admin nodig)
        scripts = [
            "Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Sensor -EA Stop | "
            "Where-Object {$_.SensorType -eq 'Temperature' -and $_.Name -match 'CPU|Package|Tctl'} | "
            "Select-Object -First 1 -ExpandProperty Value",
            "Get-CimInstance -Namespace root/OpenHardwareMonitor -ClassName Sensor -EA Stop | "
            "Where-Object {$_.SensorType -eq 'Temperature' -and $_.Name -match 'CPU|Package'} | "
            "Select-Object -First 1 -ExpandProperty Value",
            "$t = Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -EA Stop | "
            "Select-Object -First 1 -ExpandProperty CurrentTemperature; ($t / 10) - 273.15",
        ]
        for s in scripts:
            try:
                r = subprocess.run(["powershell", "-NoProfile", "-Command", s], capture_output=True,
                                   timeout=10, creationflags=NO_WINDOW)
                val = float(r.stdout.decode().strip().replace(",", ".").splitlines()[-1])
                if 0 < val < 130:
                    with self._lock:
                        self._temp = round(val, 1)
                    return
            except Exception:  # noqa: BLE001
                continue
        self._temp_supported = False

    def snapshot(self) -> Dict[str, Any]:
        vm = psutil.virtual_memory()
        try:
            du = psutil.disk_usage("C:\\")
            disk = {"free_gb": round(du.free / 1e9, 1), "total_gb": round(du.total / 1e9, 1), "percent": du.percent}
        except OSError:
            disk = None
        bat = None
        try:
            b = psutil.sensors_battery()
            if b is not None:
                bat = {"percent": round(b.percent), "plugged": bool(b.power_plugged)}
        except Exception:  # noqa: BLE001
            pass
        return {
            "cpu": psutil.cpu_percent(None),
            "ram": vm.percent,
            "ram_used_gb": round(vm.used / 1e9, 1),
            "ram_total_gb": round(vm.total / 1e9, 1),
            "temp": self.temperature(),
            "disk": disk,
            "battery": bat,
            "uptime_h": round((time.time() - psutil.boot_time()) / 3600, 1),
            "host": socket.gethostname(),
        }


MONITOR = SystemMonitor()
