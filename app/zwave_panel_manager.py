"""Instala el panel Z-Wave JS UI y el proxy /zwave-ui-proxy/ dentro de HA."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import TYPE_CHECKING

from exceptions import SSHCommandError, ValidationError
from ha_config_manager import HaConfigManager
from models import ZwavePanelStatus

if TYPE_CHECKING:
    from ssh_client import SSHClient

JS_NAME = "zwave-panel.js"
PANEL_NAME = "zwave-ui-panel"
JS_VERSION = "4"
PROXY_DOMAIN = "zwave_ui_proxy"
PROXY_KEY = "zwave_ui_proxy:"

PANEL_ITEM = f"""  - name: zwave-ui-panel
    sidebar_title: Z-Wave JS UI
    sidebar_icon: mdi:z-wave
    js_url: /local/{JS_NAME}?v={JS_VERSION}
    embed_iframe: false
    require_admin: true
"""

PANEL_BLOCK = "panel_custom:\n" + PANEL_ITEM


class ZwavePanelManager:
    """Sube el JS a /config/www y registra panel_custom en configuration.yaml."""

    def __init__(self, ssh: SSHClient):
        self.ssh = ssh
        self._ha = HaConfigManager(ssh)

    def get_status(self) -> ZwavePanelStatus:
        config_dir = self._ha._detect_config_dir()
        js_path = f"{config_dir}/www/{JS_NAME}"
        yaml_path = f"{config_dir}/configuration.yaml"
        js_ok = (
            self.ssh.run(f"test -f {shlex.quote(js_path)} && echo OK").stdout.strip()
            == "OK"
        )
        yaml_exists = (
            self.ssh.run(f"test -f {shlex.quote(yaml_path)} && echo OK").stdout.strip()
            == "OK"
        )
        yaml_raw = ""
        if yaml_exists:
            yaml_raw = self.ssh.run(f"cat {shlex.quote(yaml_path)} 2>/dev/null").stdout or ""
        yaml_ok = PANEL_NAME in yaml_raw
        proxy_yaml_ok = _has_proxy_yaml(yaml_raw)
        proxy_path = f"{config_dir}/custom_components/{PROXY_DOMAIN}"
        proxy_installed = (
            self.ssh.run(
                f"test -f {shlex.quote(proxy_path + '/manifest.json')} "
                f"-a -f {shlex.quote(proxy_path + '/__init__.py')} && echo OK"
            ).stdout.strip()
            == "OK"
        )
        return ZwavePanelStatus(
            config_dir=config_dir,
            js_path=js_path,
            yaml_path=yaml_path,
            js_exists=js_ok,
            yaml_exists=yaml_exists,
            yaml_ok=yaml_ok,
            has_iframe_zwave=_has_iframe_zwave(yaml_raw),
            proxy_yaml_ok=proxy_yaml_ok,
            proxy_installed=proxy_installed,
            proxy_path=proxy_path,
            installed=js_ok and yaml_ok and proxy_yaml_ok and proxy_installed,
        )

    def install(self, local_js: str, restart: bool = False) -> str:
        panel_dir = resolve_zwave_panel_dir(local_js)
        local = panel_dir / JS_NAME

        status = self.get_status()
        if not status.yaml_exists:
            raise SSHCommandError(
                f"No existe {status.yaml_path}. No se puede registrar el panel."
            )

        www = f"{status.config_dir}/www"
        remote_tmp = f"/tmp/horus_{JS_NAME}"
        sftp = self.ssh.open_sftp()
        try:
            sftp.put(str(local), remote_tmp)
        except Exception as exc:
            raise SSHCommandError(f"No se pudo subir {JS_NAME}: {exc}") from exc
        finally:
            sftp.close()

        ref = shlex.quote(status.yaml_path)
        place = self.ssh.run(
            f"mkdir -p {shlex.quote(www)} && "
            f"cp {shlex.quote(remote_tmp)} {shlex.quote(status.js_path)} && "
            f"chown --reference={ref} {shlex.quote(www)} {shlex.quote(status.js_path)} && "
            f"chmod --reference={ref} {shlex.quote(status.js_path)} && "
            f"rm -f {shlex.quote(remote_tmp)}",
            use_sudo=True,
        )
        if not place.ok:
            self.ssh.run(f"rm -f {shlex.quote(remote_tmp)}", use_sudo=True)
            raise SSHCommandError(
                f"No se pudo instalar {status.js_path}: {place.stderr or place.stdout}"
            )

        msgs = [f"Subido {status.js_path}."]
        msgs.append(self._install_proxy(panel_dir, status.config_dir, status.yaml_path))
        msgs.append(self._ensure_yaml(status.yaml_path))
        msgs.append(self._probe_listen())
        if restart:
            msgs.append(self._ha.restart_ha())
        return " ".join(msgs)

    def remove(self) -> str:
        status = self.get_status()
        msgs: list[str] = []
        if status.js_exists:
            self.ssh.run(f"rm -f {shlex.quote(status.js_path)}", use_sudo=True)
            msgs.append(f"Eliminado {status.js_path}.")
        if status.yaml_exists and (
            status.yaml_ok or status.has_iframe_zwave or status.proxy_yaml_ok
        ):
            raw = self.ssh.run(f"cat {shlex.quote(status.yaml_path)}").stdout
            backup = status.yaml_path + ".bak.horus"
            self.ssh.run(
                f"cp {shlex.quote(status.yaml_path)} {shlex.quote(backup)}",
                use_sudo=True,
            )
            updated = _strip_proxy_key(_strip_iframe_zwave(_strip_panel(raw)))
            self._ha._write_remote_file(status.yaml_path, updated)
            msgs.append(f"Quitado panel Z-Wave y zwave_ui_proxy de {status.yaml_path}.")
        if status.proxy_installed:
            self.ssh.run(f"rm -rf {shlex.quote(status.proxy_path)}", use_sudo=True)
            msgs.append(f"Eliminado {status.proxy_path}.")
        return " ".join(msgs) or "No había panel Z-Wave instalado."

    def _ensure_yaml(self, path: str) -> str:
        raw = self.ssh.run(f"cat {shlex.quote(path)}").stdout
        had_iframe = _has_iframe_zwave(raw)
        had_panel = PANEL_NAME in raw
        had_proxy = _has_proxy_yaml(raw)
        base = _strip_proxy_key(_strip_iframe_zwave(_strip_panel(raw) if had_panel else raw))
        injected = _inject_proxy(_inject_panel(base))
        if _norm_yaml(injected) == _norm_yaml(raw) and not had_iframe:
            return "configuration.yaml ya tiene zwave-ui-panel y zwave_ui_proxy."

        backup = path + ".bak.horus"
        self.ssh.run(f"cp {shlex.quote(path)} {shlex.quote(backup)}", use_sudo=True)
        self._ha._write_remote_file(path, injected)
        parts: list[str] = []
        if had_iframe:
            parts.append("Eliminado panel_iframe zwave (legado).")
        if had_panel:
            parts.append(f"Actualizado panel_custom ({JS_NAME}?v={JS_VERSION}).")
        else:
            parts.append(f"Añadido panel_custom en {path}.")
        if not had_proxy:
            parts.append("Añadido zwave_ui_proxy:.")
        return " ".join(parts) or f"Actualizado {path}."

    def _install_proxy(self, panel_dir: Path, config_dir: str, yaml_path: str) -> str:
        local = panel_dir / "custom_components" / PROXY_DOMAIN
        remote_parent = f"{config_dir}/custom_components"
        remote = f"{remote_parent}/{PROXY_DOMAIN}"
        ref = shlex.quote(yaml_path)
        prep = self.ssh.run(
            f"rm -rf {shlex.quote(remote)} && "
            f"mkdir -p {shlex.quote(remote_parent)} && "
            f"chown --reference={ref} {shlex.quote(remote_parent)}",
            use_sudo=True,
        )
        if not prep.ok:
            raise SSHCommandError(
                f"No se pudo preparar {remote}: {prep.stderr or prep.stdout}"
            )
        count = self.ssh.upload_directory(
            str(local),
            remote,
            skip_dirs={"__pycache__", ".git", ".idea", ".vscode", "__MACOSX"},
        )
        if count == 0:
            raise SSHCommandError(f"No se subió ningún archivo de {local}.")
        own = self.ssh.run(
            f"chown -R --reference={ref} {shlex.quote(remote)}",
            use_sudo=True,
        )
        if not own.ok:
            raise SSHCommandError(
                f"Proxy subido pero no se pudo ajustar dueño de {remote}: "
                f"{own.stderr or own.stdout}"
            )
        return f"Proxy {remote} ({count} archivos) → 127.0.0.1:8091."

    def _probe_listen(self) -> str:
        """Confirma escucha local. No abre el puerto ni imprime configuración."""
        res = self.ssh.run(
            "ss -ltn 2>/dev/null | grep -E '127\\.0\\.0\\.1:8091|0\\.0\\.0\\.0:8091|\\*:8091' || true"
        )
        if (res.stdout or "").strip():
            return "Z-Wave JS UI escucha en el puerto local 8091 (no se publica)."
        return "Aviso: no se vio escucha en :8091. El proxy queda en 127.0.0.1:8091."


def resolve_zwave_panel_dir(local_js: str) -> Path:
    """Carpeta panel_zwave_js_ui (JS + custom_components/zwave_ui_proxy)."""
    local = Path(local_js).expanduser()
    if local.is_file():
        local = local.parent
    if not local.is_dir():
        raise ValidationError(f"No existe la carpeta del panel: {local}")
    js = local / JS_NAME
    proxy = local / "custom_components" / PROXY_DOMAIN
    if not js.is_file():
        raise ValidationError(f"No existe {JS_NAME} en la carpeta: {local}")
    if not (proxy / "manifest.json").is_file() or not (proxy / "__init__.py").is_file():
        raise ValidationError(
            f"Falta custom_components/{PROXY_DOMAIN} en {local}."
        )
    return local


def resolve_zwave_panel_js(local_js: str) -> Path:
    """Acepta zwave-panel.js o la carpeta panel_zwave_js_ui/."""
    local = Path(local_js).expanduser()
    if local.is_dir():
        candidate = local / JS_NAME
        if candidate.is_file():
            return candidate
        raise ValidationError(f"No existe {JS_NAME} en la carpeta: {local}")
    if local.is_file():
        return local
    raise ValidationError(f"No existe el JS local: {local}")


def _norm_yaml(raw: str) -> str:
    return raw.replace("\r\n", "\n").strip() + "\n"


def _has_proxy_yaml(raw: str) -> bool:
    return any(line.startswith(PROXY_KEY) for line in raw.splitlines())


def _inject_proxy(raw: str) -> str:
    if _has_proxy_yaml(raw):
        return raw if raw.endswith("\n") else raw + "\n"
    text = raw if raw.endswith("\n") else raw + "\n"
    return text.rstrip() + "\n\nzwave_ui_proxy:\n"


def _strip_proxy_key(raw: str) -> str:
    lines = raw.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        if lines[i].startswith(PROXY_KEY):
            i += 1
            while i < len(lines) and (
                lines[i].startswith((" ", "\t")) or not lines[i].strip()
            ):
                if not lines[i].strip():
                    nxt = i + 1
                    while nxt < len(lines) and not lines[nxt].strip():
                        nxt += 1
                    if nxt >= len(lines) or not lines[nxt].startswith((" ", "\t")):
                        break
                i += 1
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out).rstrip() + "\n"


def _has_iframe_zwave(raw: str) -> bool:
    in_iframe = False
    for line in raw.splitlines():
        if line.startswith("panel_iframe:"):
            in_iframe = True
            continue
        if in_iframe:
            if line.strip() and not line.startswith((" ", "\t")):
                in_iframe = False
            elif line.startswith("  zwave:") or line.startswith("  zwave :"):
                return True
    return False


def _inject_panel(raw: str) -> str:
    text = raw if raw.endswith("\n") else raw + "\n"
    lines = text.splitlines()
    pc_idx = next((i for i, line in enumerate(lines) if line.startswith("panel_custom:")), None)
    if pc_idx is None:
        return text.rstrip() + "\n\n" + PANEL_BLOCK
    end = len(lines)
    for j in range(pc_idx + 1, len(lines)):
        line = lines[j]
        if line.strip() and not line.startswith((" ", "\t")):
            end = j
            break
    item_lines = PANEL_ITEM.rstrip("\n").splitlines()
    return "\n".join(lines[:end] + item_lines + lines[end:]).rstrip() + "\n"


def _strip_panel(raw: str) -> str:
    lines = raw.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == f"- name: {PANEL_NAME}":
            i += 1
            while i < len(lines) and lines[i].startswith("    "):
                i += 1
            continue
        out.append(lines[i])
        i += 1
    cleaned: list[str] = []
    i = 0
    while i < len(out):
        if out[i].startswith("panel_custom:"):
            j = i + 1
            while j < len(out) and (not out[j].strip() or out[j].startswith((" ", "\t"))):
                j += 1
            children = [ln for ln in out[i + 1 : j] if ln.strip()]
            if not children:
                i = j
                continue
        cleaned.append(out[i])
        i += 1
    return "\n".join(cleaned).rstrip() + "\n"


def _strip_iframe_zwave(raw: str) -> str:
    lines = raw.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("panel_iframe:"):
            block = [lines[i]]
            i += 1
            while i < len(lines):
                ln = lines[i]
                if ln.strip() and not ln.startswith((" ", "\t")):
                    break
                block.append(ln)
                i += 1
            out.extend(_filter_iframe_block(block))
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out).rstrip() + "\n"


def _filter_iframe_block(block: list[str]) -> list[str]:
    result = [block[0]]
    i = 1
    while i < len(block):
        ln = block[i]
        if ln.startswith("  zwave:") or ln.startswith("  zwave :"):
            i += 1
            while i < len(block) and (block[i].startswith("    ") or not block[i].strip()):
                i += 1
            continue
        result.append(ln)
        i += 1
    children = [ln for ln in result[1:] if ln.strip()]
    if not children:
        return []
    return result
