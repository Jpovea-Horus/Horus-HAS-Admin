"""Gestión de cloudflared en el controlador remoto."""

from __future__ import annotations

import re
import shlex
from typing import TYPE_CHECKING

from exceptions import SSHCommandError
from models import CloudflareStatus

if TYPE_CHECKING:
    from ssh_client import SSHClient

_CONFIG_CANDIDATES = (
    "/etc/cloudflared/config.yml",
    "/root/.cloudflared/config.yml",
)
_HA_HOST_RE = re.compile(
    r"^\s*-\s*hostname:\s*([^\s#]+)\s*$",
    re.MULTILINE,
)
_RHORUS_HA_RE = re.compile(
    r"^(?!ssh-)(?!zwave-)([a-z0-9.-]+\.rhorus\.com)$",
    re.IGNORECASE,
)


class CloudflareManager:
    def __init__(self, ssh: SSHClient):
        self.ssh = ssh

    def get_status(self) -> CloudflareStatus:
        """Verifica si cloudflared está instalado y si hay túneles activos."""
        check = self.ssh.run("cloudflared --version 2>/dev/null")
        installed = check.ok
        version = check.stdout.strip() if installed else ""

        tunnels: list[str] = []
        if installed:
            ps = self.ssh.run("ps aux | grep cloudflared | grep -v grep")
            if ps.ok and ps.stdout.strip():
                tunnels = [line.strip() for line in ps.stdout.splitlines()]

        status = CloudflareStatus(
            installed=installed,
            version=version,
            running_tunnels=tunnels,
        )
        self._fill_zwave_ingress_status(status)
        return status

    def install(self) -> str:
        """Instala cloudflared en el controlador (Debian/Ubuntu)."""
        self._ensure_apt_repo_and_install()
        return "cloudflared instalado correctamente en el controlador."

    def update(self) -> str:
        """Actualiza cloudflared vía apt (repo oficial Cloudflare) y reinicia el servicio."""
        before = self.ssh.run("cloudflared --version 2>/dev/null")
        if not before.ok:
            raise SSHCommandError(
                "cloudflared no está instalado. Use la opción Instalar primero."
            )
        old_ver = (before.stdout or "").strip() or "desconocida"

        self._ensure_apt_repo_and_install()

        after = self.ssh.run("cloudflared --version 2>/dev/null")
        new_ver = (after.stdout or "").strip() if after.ok else ""
        if not new_ver:
            raise SSHCommandError(
                "apt terminó pero no se pudo leer cloudflared --version."
            )

        restarted = False
        svc = self.ssh.run("systemctl is-enabled cloudflared 2>/dev/null")
        if (svc.stdout or "").strip() in ("enabled", "static", "indirect"):
            res = self.ssh.run("systemctl restart cloudflared", use_sudo=True)
            if not res.ok:
                raise SSHCommandError(
                    f"cloudflared actualizado ({old_ver} → {new_ver}) pero falló "
                    f"restart: {res.stderr or res.stdout}"
                )
            restarted = True
        else:
            # Servicio activo aunque no esté enabled
            active = self.ssh.run("systemctl is-active cloudflared 2>/dev/null")
            if (active.stdout or "").strip() == "active":
                res = self.ssh.run("systemctl restart cloudflared", use_sudo=True)
                if not res.ok:
                    raise SSHCommandError(
                        f"cloudflared actualizado ({old_ver} → {new_ver}) pero falló "
                        f"restart: {res.stderr or res.stdout}"
                    )
                restarted = True

        if old_ver == new_ver:
            msg = f"cloudflared ya estaba en la última versión disponible: {new_ver}."
        else:
            msg = f"cloudflared actualizado: {old_ver} → {new_ver}."
        if restarted:
            msg += " Servicio reiniciado."
        return msg

    def remove(self) -> str:
        """Elimina cloudflared del controlador."""
        res = self.ssh.run(
            "apt-get remove -y cloudflared && rm /etc/apt/sources.list.d/cloudflared.list",
            use_sudo=True,
        )
        if not res.ok:
            raise SSHCommandError(f"Error al eliminar cloudflared: {res.stderr}")
        return "cloudflared eliminado correctamente del controlador."

    def _ensure_apt_repo_and_install(self) -> None:
        """Asegura el repo oficial de Cloudflare e instala/actualiza el paquete."""
        cmds = [
            "mkdir -p --mode=0755 /usr/share/keyrings",
            "curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null",
            "echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' | tee /etc/apt/sources.list.d/cloudflared.list",
            "apt-get update",
            "apt-get install -y cloudflared",
        ]

        for cmd in cmds:
            if "|" in cmd:
                final_cmd = f"bash -c {shlex.quote(cmd)}"
            else:
                final_cmd = cmd

            res = self.ssh.run(final_cmd, use_sudo=True)
            if not res.ok:
                raise SSHCommandError(f"Error al ejecutar: {final_cmd}\n{res.stderr}")

    def ensure_zwave_ui_ingress(self, restart: bool = True) -> str:
        """No crea zwave-<host>.rhorus.com. El panel usa el proxy de HA."""
        del restart
        raise SSHCommandError(
            "No se crea el hostname zwave-<host>.rhorus.com. "
            "Instale el panel Z-Wave JS UI: el iframe usa /zwave-ui-proxy/ "
            "y Home Assistant hace de proxy hacia 127.0.0.1:8091."
        )

    def _fill_zwave_ingress_status(self, status: CloudflareStatus) -> None:
        paths = self._existing_configs()
        if not paths:
            status.zwave_ingress_detail = "Sin config.yml de cloudflared"
            return

        ha_host = ""
        zwave_ok = False
        for path in paths:
            raw = self.ssh.run(f"cat {shlex.quote(path)} 2>/dev/null").stdout or ""
            detected = self._detect_ha_hostname(raw)
            if detected:
                ha_host = detected
            zwave_host = f"zwave-{ha_host}" if ha_host else ""
            if zwave_host and self._has_zwave_ingress(raw, zwave_host):
                zwave_ok = True

        status.ha_hostname = ha_host
        status.zwave_hostname = f"zwave-{ha_host}" if ha_host else ""
        status.zwave_ingress_ok = bool(ha_host and zwave_ok)
        if not ha_host:
            status.zwave_ingress_detail = "No se detectó hostname HA *.rhorus.com en ingress"
        elif zwave_ok:
            status.zwave_ingress_detail = (
                f"Legado {status.zwave_hostname} presente. "
                "El panel usa /zwave-ui-proxy/ y no este hostname."
            )
        else:
            status.zwave_ingress_detail = (
                "Sin hostname zwave-*. El panel usa /zwave-ui-proxy/ dentro de HA."
            )

    def _existing_configs(self) -> list[str]:
        found: list[str] = []
        for path in _CONFIG_CANDIDATES:
            check = self.ssh.run(f"test -f {shlex.quote(path)} && echo OK")
            if check.stdout.strip() == "OK":
                found.append(path)
        return found

    @staticmethod
    def _detect_ha_hostname(raw: str) -> str:
        """Primer hostname *.rhorus.com del ingress que no sea ssh-/zwave-."""
        for match in _HA_HOST_RE.finditer(raw or ""):
            host = match.group(1).strip().lower()
            if _RHORUS_HA_RE.match(host):
                return host
        return ""

    @staticmethod
    def _has_zwave_ingress(raw: str, zwave_host: str) -> bool:
        return bool(raw) and f"hostname: {zwave_host}" in raw

