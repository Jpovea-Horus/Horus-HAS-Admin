"""Interfaz de consola con colores y formato (Rich)."""

from __future__ import annotations

import getpass
import os
import re
import sys
import time
from contextlib import contextmanager
from typing import Callable, Iterator

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table
from rich.theme import Theme
from rich.text import Text

from rich.layout import Layout
from rich.live import Live

from models import (
    BackupManagerStatus,
    CameraVideoStatus,
    CellularStatus,
    ClockStatus,
    DebianRepairStatus,
    HaConfigurationStatus,
    HaRecorderStatus,
    HaThemeStatus,
    HacsStatus,
    HaIntegrationStatus,
    HaUser,
    HaUsersStatus,
    HealthCheckStatus,
    HotspotStatus,
    NetworkTestItem,
    NetworkTestReport,
    HorusArchive,
    HorusBackupStatus,
    HorusSnapshot,
    LovelaceCardStatus,
    MaintenanceStatus,
    MqttDiagnosticStatus,
    PluginServiceStatus,
    NexxoLedManagerStatus,
    SystemHealthStatus,
    AdminNetworkInstallStatus,
    WifiNetwork,
    NetworkDevice,
    ConnectionProfile,
    CloudflareStatus,
    SelfHealStatus,
    ZwavePanelStatus,
)
from paths import APP_NAME, APP_VERSION

HAS_THEME = Theme(
    {
        "title": "bold bright_white on blue",
        "subtitle": "bold bright_cyan",
        "info": "bright_blue",
        "success": "bold bright_green",
        "warning": "bold bright_yellow",
        "error": "bold bright_red",
        "menu": "bright_white",
        "dim": "dim white",
        "accent": "bold bright_magenta",
        "connected": "bold green",
        "ethernet": "bright_blue",
        "wifi": "bright_magenta",
        "label": "bold cyan",
        "value": "bold bright_green",
    }
)

console = Console(theme=HAS_THEME)


def clear_screen() -> None:
    console.clear()


def banner() -> None:
    clear_screen()
    console.print()
    console.print(
        Panel(
            Text.from_markup(
                f"[accent]🏠[/accent] [title]      {APP_NAME}      [/title] [accent]🏠[/accent]\n"
                "[subtitle]Instalación y configuración integral[/subtitle]\n"
                f"[dim]v{APP_VERSION} · Red · HA · ZeroTier · Diagnóstico[/dim]"
            ),
            border_style="bright_blue",
            box=box.DOUBLE_EDGE,
            padding=(1, 10),
            expand=False,
        ),
        justify="center"
    )
    console.print()


def section(title: str) -> None:
    console.print()
    console.rule(f"[subtitle] {title} [/subtitle]", style="bright_blue")


def _line(style: str, icon: str, msg: str) -> None: 
    console.print(Text.from_markup(f"[{style}]{icon}[/{style}] {msg}"))


def success(msg: str) -> None:
    _line("success", "✓", msg)


def error(msg: str) -> None:
    _line("error", "✗", msg)


def warning(msg: str) -> None:
    _line("warning", "!", msg)


def info(msg: str) -> None:
    _line("info", "›", msg)


def panel_hostname(static: str, pretty: str) -> None:
    body = f"[info]Actual:[/info] [bold]{static}[/bold]"
    if pretty:
        body += f"\n[info]Pretty:[/info] {pretty}"
    console.print(Panel(body, title="Hostname del controlador", border_style="cyan", box=box.ROUNDED))


def panel_ha_users(status: HaUsersStatus) -> None:
    """Panel de usuarios Home Assistant detectados."""
    meta = Text()
    meta.append("HOME ASSISTANT\n", style="bold underline")
    meta.append("------------------------\n")
    if status.container_name:
        meta.append(f"Contenedor: {status.container_name}\n", style="dim")
    if status.version:
        meta.append(f"Versión: {status.version}\n", style="dim")
    if status.config_path:
        meta.append(f"Config: {status.config_path}\n", style="dim")
    if status.error:
        meta.append(f"\n{status.error}\n", style="bold red")
        console.print(Panel(meta, border_style="red", box=box.ROUNDED, padding=(1, 2)))
        return

    console.print(Panel(meta, border_style="cyan", box=box.ROUNDED, padding=(0, 2)))
    table_ha_users(status.users)


def table_ha_users(users: list[HaUser]) -> None:
    t = Table(
        show_header=True,
        box=box.ROUNDED,
        border_style="bright_blue",
        header_style="bold cyan",
    )
    t.add_column("#", style="dim", width=3)
    t.add_column("Usuario", style="bold")
    t.add_column("Nombre")
    t.add_column("ID")
    t.add_column("Rol")
    t.add_column("Estado")
    t.add_column("Personas")
    if not users:
        t.add_row("-", "(ninguno)", "", "", "", "", "")
    else:
        for i, u in enumerate(users, 1):
            if u.is_owner:
                role = "Owner"
            elif u.is_admin:
                role = "Admin"
            else:
                role = "Usuario"
            if u.incomplete or not u.user_id:
                estado = "INCOMPLETO"
                id_txt = "—"
            else:
                estado = "OK" if u.is_active else "Inactivo"
                id_txt = u.user_id[:8] + "…" if len(u.user_id) > 10 else u.user_id
            t.add_row(
                str(i),
                u.username or "(sin login)",
                u.name or "—",
                id_txt,
                role,
                estado,
                "Visible" if u.in_people else "Oculto",
            )
    console.print(t)


def ask(prompt: str, default: str = "") -> str:
    try:
        return Prompt.ask(f"[accent]{prompt}[/accent]", default=default).strip()
    except (EOFError, KeyboardInterrupt):
        console.print()
        warning("Operación cancelada.")
        sys.exit(0)


def ask_password(prompt: str = "Contraseña") -> str:
    console.print(f"[accent]{prompt}[/accent] [dim](no se muestra en pantalla)[/dim]")
    return getpass.getpass("  › ")


def ask_int(prompt: str, default: str = "") -> int | None:
    raw = ask(prompt, default=default)
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        warning("Indique un número válido.")
        return None


def confirm(message: str, default: bool = False) -> bool:
    try:
        return Confirm.ask(f"[warning]{message}[/warning]", default=default)
    except (EOFError, KeyboardInterrupt):
        return False


def ask_confirmed_path(label: str, default_path: str = "") -> str:
    """Pregunta si la ruta detectada es correcta; si no, permite pegar otra."""
    default_path = (default_path or "").strip().strip('"').strip("'")
    if default_path:
        info(f"Ruta detectada de {label}:")
        console.print(f"  [bold]{default_path}[/bold]")
        if os.path.isdir(default_path) or os.path.isfile(default_path):
            success("La ruta existe en este equipo.")
        else:
            warning("Esa ruta no existe en este equipo.")
        if confirm("¿Esta es la dirección correcta?", default=True):
            return default_path
    pasted = ask(f"Pegue la nueva ruta de {label}", default="")
    return pasted.strip().strip('"').strip("'")


def menu_options(title: str, options: list[tuple[str, str]]) -> None:
    """options: lista de (clave, etiqueta)."""
    table = Table(
        show_header=False,
        box=None,
        padding=(0, 2),
        expand=True,
    )
    table.add_column("Op", style="bold bright_cyan", width=4)
    table.add_column("Descripción", style="menu")
    for key, label in options:
        table.add_row(key, label)
    console.print(Panel(table, title=f"[subtitle]{title}[/subtitle]", border_style="cyan", box=box.ROUNDED, padding=(1, 2)))


def table_devices(devices: list, gateway: str) -> None:
    t = Table(
        title="Interfaces de red",
        box=box.ROUNDED,
        header_style="bold bright_blue",
        border_style="blue",
        title_style="subtitle",
    )
    t.add_column("Tipo", style="dim")
    t.add_column("Interfaz")
    t.add_column("MAC", style="dim")
    t.add_column("Estado")
    t.add_column("Perfil")
    for d in devices:
        tipo_style = "ethernet" if d.device_type == "ethernet" else "wifi"
        mac = getattr(d, "mac", "") or ""
        show_mac = mac if d.device_type in ("ethernet", "wifi") else ""
        t.add_row(
            f"[{tipo_style}]{d.device_type}[/{tipo_style}]",
            d.device,
            show_mac or "[dim]—[/dim]",
            d.state,
            d.connection or "[dim](sin perfil)[/dim]",
        )
    console.print(t)
    console.print(
        f"  [info]Gateway:[/info] [bold]{gateway or '(ninguno)'}[/bold]"
    )


def table_wifi(networks: list) -> None:
    t = Table(
        title="Redes Wi-Fi disponibles",
        box=box.ROUNDED,
        header_style="bold magenta",
        border_style="magenta",
    )
    t.add_column("", width=3)
    t.add_column("SSID", style="bold")
    t.add_column("Señal", justify="right")
    t.add_column("Seguridad", style="dim")
    for n in networks:
        mark = "[success]●[/success]" if n.in_use else ""
        t.add_row(mark, n.ssid, f"{n.signal}%", n.security)
    console.print(t)


def main_menu_layout(
    menu_panel: Panel, system_panel: Panel, health_panel: Panel | None = None
) -> None:
    """Muestra la info del sistema (y el semáforo) y el menú en dos columnas."""
    left = Group(system_panel, health_panel) if health_panel is not None else system_panel
    grid = Table.grid(expand=True, padding=(0, 1))
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)
    grid.add_row(left, menu_panel)
    console.print(grid)


class WorkingLabel:
    """Texto del spinner: mensaje + segundos transcurridos (se re-renderiza en cada refresco)."""

    def __init__(self, message: str):
        self.message = message
        self.started = time.monotonic()

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def update(self, message: str) -> None:
        self.message = message

    def __rich__(self) -> Text:
        return Text.from_markup(f"[info]{self.message}[/info] [dim]{int(self.elapsed)} s[/dim]")


_active_label: WorkingLabel | None = None


@contextmanager
def working(message: str) -> Iterator[WorkingLabel]:
    """Spinner con tiempo transcurrido mientras se ejecuta una operación remota.

    Reentrante: Rich solo admite un Live activo, así que un `working` anidado
    reutiliza el spinner exterior y restaura su mensaje al salir.
    No llamar a ask()/confirm() dentro: el spinner tapa la pregunta.
    """
    global _active_label
    if _active_label is not None:
        outer = _active_label
        previous = outer.message
        outer.update(message)
        try:
            yield outer
        finally:
            outer.update(previous)
        return

    label = WorkingLabel(message)
    _active_label = label
    try:
        with console.status(label, spinner="dots"):
            yield label
    finally:
        _active_label = None
    if label.elapsed >= 3:
        console.print(f"[dim]  ✓ {label.message.rstrip('…')} · {label.elapsed:.0f} s[/dim]")


def transfer_progress(label: WorkingLabel) -> Callable[[int, int], None]:
    """Callback SFTP (done, total) que muestra el porcentaje en el spinner activo."""
    base = label.message.rstrip("…")

    def _cb(done: int, total: int) -> None:
        if not total:
            return
        if done >= total:
            label.update(f"{base}…")
        else:
            label.update(f"{base} {done * 100 // total} % ({done // 1024:,} / {total // 1024:,} KB)…")

    return _cb


_LEVEL_STYLE = {
    "ok": ("●", "bold green", "OK"),
    "warn": ("●", "bold yellow", "REVISAR"),
    "fail": ("●", "bold red", "FALLA"),
    "info": ("○", "dim", "INFO"),
    "unknown": ("○", "dim", "?"),
}

_HEALTH_TITLES = {
    "ok": ("green", "todo OK"),
    "warn": ("yellow", "revisar"),
    "fail": ("red", "con fallas"),
}


def panel_health_check(status: HealthCheckStatus) -> Panel:
    """Semáforo de estado (verde / amarillo / rojo)."""
    table = Table(show_header=False, box=None, padding=(0, 1), expand=True)
    table.add_column("", width=1, no_wrap=True)
    table.add_column("Chequeo", style="label", no_wrap=True)
    table.add_column("Detalle", style="dim")
    for item in status.items:
        icon, style, _ = _LEVEL_STYLE.get(item.level, _LEVEL_STYLE["unknown"])
        table.add_row(Text(icon, style=style), item.label, Text(item.detail))
    if status.error:
        table.add_row(Text("●", style="bold red"), "Error", Text(status.error))
    border, label = _HEALTH_TITLES[status.overall]
    return Panel(
        table,
        title=f"[subtitle]Semáforo · {label}[/subtitle]",
        subtitle=f"[dim]{status.checked_at}[/dim]" if status.checked_at else None,
        border_style=border,
        box=box.ROUNDED,
        expand=True,
    )


def table_network_tests(items: list[NetworkTestItem], title: str = "Pruebas de red") -> None:
    t = Table(title=title, box=box.ROUNDED, header_style="bold cyan", border_style="cyan")
    t.add_column("Grupo", style="dim", no_wrap=True)
    t.add_column("Prueba", style="bold")
    t.add_column("Estado", no_wrap=True)
    t.add_column("Detalle")
    last_group = ""
    for item in items:
        icon, style, label = _LEVEL_STYLE.get(item.level, _LEVEL_STYLE["unknown"])
        group = item.group if item.group != last_group else ""
        last_group = item.group
        t.add_row(group, item.label, Text(f"{icon} {label}", style=style), Text(item.detail))
    console.print(t)


def panel_network_tests(report: NetworkTestReport) -> None:
    if report.error:
        error(report.error)
    table_network_tests(report.items)


def panel_traceroute(output: str, host: str) -> None:
    console.print(
        Panel(Text(output), title=f"Traceroute → {host}", border_style="cyan", box=box.ROUNDED)
    )


def log_line(line: str, level: str) -> None:
    style = {"error": "bold red", "warn": "yellow"}.get(level, "white")
    console.print(Text(line, style=style), soft_wrap=True)


def panel_profile(profile: str, prof) -> None:
    method = prof.ipv4_method or "desconocido"
    method_style = "success" if method == "auto" else "warning"
    if prof.ipv4_dns:
        dns_mode = "manual" if prof.ipv4_ignore_auto_dns == "yes" or method != "auto" else "manual + DHCP"
    else:
        dns_mode = "automático (DHCP)" if method == "auto" else "sin DNS"
    console.print(
        Panel(
            f"[info]Perfil:[/info] [bold]{profile}[/bold]\n"
            f"[info]IPv4:[/info] [{method_style}]{method}[/{method_style}]\n"
            f"[info]IP:[/info] {prof.ipv4_addresses or '-'}\n"
            f"[info]Gateway:[/info] {prof.ipv4_gateway or '-'}\n"
            f"[info]DNS configurado:[/info] {prof.ipv4_dns or '-'} ({dns_mode})\n"
            f"[info]DNS en uso:[/info] {prof.ipv4_dns_active or '-'}",
            title="Perfil de conexión",
            border_style="cyan",
            box=box.ROUNDED,
        )
    )


def panel_ip_output(raw: str) -> None:
    text = Text(raw)
    
    # Colorear interfaces (ej: 3: eth0:)
    text.highlight_regex(r"^\s*\d+: [^:]+:", "bold yellow")
    
    # Colorear IPs (ej: 10.0.5.116/24)
    text.highlight_regex(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}/\d{1,2}", "bold green")
    
    # Colorear estados
    text.highlight_regex(r"state UP", "bold green")
    text.highlight_regex(r"state DOWN", "bold red")
    text.highlight_regex(r"state UNKNOWN", "dim yellow")
    
    # Colorear flags entre <>
    text.highlight_regex(r"<[^>]+>", "cyan")

    console.print(
        Panel(
            text, 
            title="[subtitle]Direcciones IPv4 (Detalle)[/subtitle]", 
            border_style="blue", 
            box=box.ROUNDED,
            padding=(1, 2)
        )
    )


def panel_process_snapshot(output: str) -> None:
    console.print(
        Panel(
            output or "[dim]Sin datos[/dim]",
            title="[subtitle]Procesos (snapshot)[/subtitle]",
            border_style="cyan",
            box=box.ROUNDED,
        )
    )


def panel_ping(output: str) -> None:
    console.print(
        Panel(output, title="Resultado ping", border_style="green", box=box.ROUNDED)
    )


_MOTD_FIELDS = [
    ("System information as of", "Fecha y hora"),
    ("System load:", "Carga del sistema"),
    ("Up time:", "Tiempo activo"),
    ("Memory usage:", "Memoria"),
    ("IP:", "Dirección IP"),
    ("CPU temp:", "Temp. CPU"),
    ("GPU temp:", "Temp. GPU"),
    ("Usage of /:", "Disco /"),
    ("Local users:", "Usuarios"),
]

_MONTHS = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04",
    "May": "05", "Jun": "06", "Jul": "07", "Aug": "08",
    "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
}


def _clean_motd_text(raw: str) -> str:
    clean = re.sub(r"\x1b\[[0-9;]*[mK]", "", raw)
    clean = re.sub(r"(\d+;)*\d+m", "", clean)
    return clean


def _format_motd_datetime(value: str) -> str:
    """Wed May 20 14:25:46 -05 2026 → 20/05/2026  14:25:46  (UTC-5)"""
    match = re.search(
        r"\w{3}\s+(\w{3})\s+(\d{1,2})\s+(\d{1,2}:\d{2}:\d{2})\s+([+-]\d{2})\s+(\d{4})",
        value,
    )
    if not match:
        return value.strip()
    mon, day, time_part, tz, year = match.groups()
    month = _MONTHS.get(mon, mon)
    tz_label = f"UTC{tz}" if tz.startswith(("+", "-")) else tz
    return f"{day.zfill(2)}/{month}/{year}  {time_part}  ({tz_label})"


def _parse_motd(raw_info: str) -> list[tuple[str, str]]:
    """Convierte el MOTD en filas (etiqueta, valor) ordenadas."""
    clean = _clean_motd_text(raw_info)
    extra_ips: list[str] = []
    text_lines: list[str] = []

    for line in clean.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", stripped):
            extra_ips.append(stripped)
        else:
            text_lines.append(stripped)

    blob = " ".join(text_lines)
    label_keys = [key for key, _ in _MOTD_FIELDS]
    pattern = "|".join(re.escape(k) for k in label_keys)
    parts = re.split(f"({pattern})", blob)

    display_by_key = {key: label for key, label in _MOTD_FIELDS}
    order = [label for _, label in _MOTD_FIELDS]
    values: dict[str, str] = {}

    idx = 1
    while idx < len(parts):
        key = parts[idx].strip()
        value = parts[idx + 1].strip() if idx + 1 < len(parts) else ""
        if key in display_by_key:
            label = display_by_key[key]
            if label in values and value:
                values[label] = f"{values[label]}\n{value}"
            elif value:
                values[label] = value
        idx += 2

    for ip in extra_ips:
        if "Dirección IP" in values:
            values["Dirección IP"] += f"\n{ip}"
        else:
            values["Dirección IP"] = ip

    if "Fecha y hora" in values:
        values["Fecha y hora"] = _format_motd_datetime(values["Fecha y hora"])

    return [(label, values[label]) for label in order if label in values]


def panel_system_info(raw_info: str) -> Panel:
    """Muestra el MOTD filtrado en tabla Campo / Valor."""
    rows = _parse_motd(raw_info)

    table = Table(
        show_header=True,
        header_style="bold bright_green",
        border_style="green",
        box=box.SIMPLE_HEAD,
        expand=True,
        padding=(0, 1),
    )
    table.add_column("Campo", style="label", width=18, no_wrap=True)
    table.add_column("Valor", style="value")

    if rows:
        for label, value in rows:
            for line in value.split("\n"):
                table.add_row(label, line)
                label = ""  # IPs adicionales sin repetir etiqueta
    else:
        table.add_row("[dim]Sin datos[/dim]", "[dim]—[/dim]")

    return Panel(
        table,
        title="[subtitle]Información del Sistema[/subtitle]",
        border_style="bright_green",
        box=box.ROUNDED,
        padding=(0, 1),
        expand=True,
    )


def get_menu_panel(title: str, options: list[tuple[str, str]]) -> Panel:
    """Retorna el menú como un objeto Panel."""
    table = Table(
        show_header=False,
        box=box.SIMPLE,
        border_style="bright_blue",
        padding=(0, 1),
        expand=True
    )
    table.add_column("Op", style="bold bright_cyan", width=4)
    table.add_column("Descripción", style="menu")
    for key, label in options:
        table.add_row(key, label)
    return Panel(table, title=f"[subtitle]{title}[/subtitle]", border_style="bright_blue", box=box.ROUNDED, expand=True)


def panel_zerotier(status: any) -> None:
    if status.installed:
        body = (
            "[success]ZeroTier: INSTALADO[/success]\n"
            f"[info]Versión:[/info] {status.version or '-'}\n"
            f"[info]Servicio:[/info] "
            f"{'[success]activo[/success]' if status.service_active else '[warning]inactivo[/warning]'}"
        )
        style = "green"
        console.print(Panel(body, border_style=style, box=box.ROUNDED))
        
        if status.networks:
            t = Table(
                title="Redes ZeroTier",
                box=box.ROUNDED,
                header_style="bold green",
                border_style="green",
            )
            t.add_column("ID Red", style="bold")
            t.add_column("Nombre")
            t.add_column("Estado")
            t.add_column("Interfaz")
            t.add_column("IP")
            for n in status.networks:
                t.add_row(n.nwid, n.name, n.status, n.dev, n.ip)
            console.print(t)
        else:
            info("No se encontraron redes ZeroTier activas.")
    else:
        body = "[dim]ZeroTier: NO instalado[/dim]"
        style = "dim"
        console.print(Panel(body, border_style=style, box=box.ROUNDED))


def panel_cellular(status: CellularStatus) -> None:
    """Muestra el panel de estado del módulo celular."""
    # Determinar color basado en coherencia (servicio activo vs hardware presente)
    if status.is_active and not status.has_modem:
        style = "bold red"
        border = "red"
    elif status.is_active:
        style = "success"
        border = "green"
    else:
        style = "dim"
        border = "yellow"

    body = Text()
    body.append("MÓDULO CELULAR / LTE\n", style="bold underline")
    body.append("-----------------------\n")
    
    body.append("En ejecución: ", style="info")
    body.append("SÍ\n" if status.is_active else "NO\n", style=style)

    body.append("Arranque automático: ", style="info")
    boot_style = "warning" if status.is_enabled else "dim"
    body.append("SÍ\n" if status.is_enabled else "NO\n", style=boot_style)

    body.append("Módem detectado: ", style="info")
    body.append("SÍ\n" if status.has_modem else "NO\n", style="success" if status.has_modem else "warning")

    if status.modem_devices:
        body.append(f"Dispositivos: {', '.join(status.modem_devices)}\n", style="dim")

    if status.is_active or status.is_enabled:
        if not status.has_modem:
            body.append(
                "\n[bold red]⚠️ ALERTA:[/bold red] Sin módem 4G: cellular.sh puede consumir CPU en bucle.\n"
                "Use la opción [bold]Dar de baja[/bold] (stop + disable)."
            )
        elif status.is_active and status.has_modem:
            body.append(
                "\n[dim]Hay módem detectado. Solo dé de baja el servicio si no usa LTE en este equipo.[/dim]"
            )

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_cloudflare(status: CloudflareStatus) -> None:
    """Panel de estado de cloudflared en el controlador."""
    if status.installed and status.ha_proxy_ok:
        style = "green"
    elif status.installed:
        style = "yellow"
    else:
        style = "dim"

    if status.installed:
        body = (
            "[success]Cloudflared: INSTALADO[/success]\n"
            f"[info]Versión:[/info] {status.version or '-'}\n"
        )
        if status.running_tunnels:
            body += "\n[info]Túneles/Procesos activos:[/info]\n"
            for t in status.running_tunnels:
                body += f"  [dim]• {t[:80]}[/dim]\n"
    else:
        body = "[dim]Cloudflared: NO instalado en el controlador[/dim]\n"

    body += "\n[info]HA trusted_proxies:[/info] "
    if status.ha_proxy_ok:
        body += "[success]OK[/success]\n"
    else:
        body += "[warning]FALTA (error 400 al entrar a HA por túnel)[/warning]\n"
    if status.ha_proxy_detail:
        body += f"[dim]{status.ha_proxy_detail}[/dim]\n"

    body += "[info]Z-Wave UI por túnel zwave-*:[/info] "
    if status.zwave_ingress_ok:
        body += "[dim]legado presente (el panel ya no lo usa)[/dim]\n"
    else:
        body += "[dim]no se usa; el panel va por /zwave-ui-proxy/[/dim]\n"
    if status.zwave_ingress_detail:
        body += f"[dim]{status.zwave_ingress_detail}[/dim]\n"

    console.print(Panel(body, title="Cloudflare Tunnel (Remoto)", border_style=style, box=box.ROUNDED))


_ACTION_LABELS = {
    "none_already_disabled": ("OK", "green", "MQTT ya deshabilitado"),
    "none_no_errors": ("OK", "green", "Sin errores MQTT en log de hoy"),
    "disable_mqtt": ("ACCIÓN", "yellow", "Se recomienda deshabilitar MQTT"),
    "audit_auth": ("REVISAR", "bright_yellow", "Broker activo: auditar auth, no apagar"),
    "verify_ha_first": ("PRECAUCIÓN", "yellow", "Confirme zwave_js en HA antes de deshabilitar"),
    "restart_required": ("REINICIAR", "bright_yellow", "MQTT deshabilitado pero persisten errores"),
    "store_not_found": ("ERROR", "red", "Ruta zwave-js-ui-store no encontrada"),
    "review_manual": ("REVISAR", "dim", "Revisión manual requerida"),
}


_SELF_HEAL_LABELS = {
    "none": ("OK", "green", "Sin reparación necesaria"),
    "fix_zwave_url": ("S0", "yellow", "Corregir URL Z-Wave"),
    "restart_zwave": ("S1", "yellow", "Reiniciar servicio Z-Wave"),
    "repair_discovery_keys": ("S2", "bright_yellow", "Reparar discovery_keys"),
    "clean_db_wal": ("S3", "bright_yellow", "Limpiar shm/wal de DB"),
    "restart_ha": ("S4", "red", "Reiniciar Home Assistant"),
    "escalate_ha_then_schema": ("S4", "red", "Reiniciar HA y escalar a schema"),
    "review_manual": ("REVISAR", "dim", "Revisión manual requerida"),
}


def panel_self_heal(status: SelfHealStatus) -> None:
    """Panel de diagnóstico HA / Z-Wave self-heal."""
    label, border, title = _SELF_HEAL_LABELS.get(
        status.recommended_action, ("?", "dim", "Estado desconocido")
    )
    if status.error:
        border = "red"

    body = Text()
    body.append("HA / Z-WAVE — SELF-HEAL\n", style="bold underline")
    body.append("-----------------------\n")

    body.append(f"Contenedor: {status.ha_container or '(no detectado)'}\n", style="dim")
    body.append("HA running: ", style="info")
    body.append(
        "SÍ\n" if status.ha_running else "NO\n",
        style="success" if status.ha_running else "warning",
    )
    body.append(":8123: ", style="info")
    body.append(
        "OK\n" if status.ha_port_8123_ok else "FAIL\n",
        style="success" if status.ha_port_8123_ok else "bold red",
    )
    if status.ha_cpu_percent >= 0:
        cpu_style = "bold red" if status.ha_cpu_high else "dim"
        body.append(f"CPU HA: {status.ha_cpu_percent:.1f}%\n", style=cpu_style)
    if status.disk_free_pct >= 0:
        disk_style = "bold red" if status.disk_low else "dim"
        body.append(f"Disco libre: {status.disk_free_pct:.0f}%\n", style=disk_style)

    body.append(
        f"Logs — discovery_keys:{'✗' if status.log_discovery_keys_error else '✓'}  "
        f"db:{'✗' if status.log_db_corrupt else '✓'}  "
        f"zwave_ws:{'✗' if status.log_zwave_ws_error else '✓'}\n",
        style="dim",
    )

    body.append(f"Servicio: {status.zwave_service_name or '-'}\n", style="dim")
    body.append("Z-Wave service: ", style="info")
    body.append(
        "activo\n" if status.zwave_service_active else "inactivo\n",
        style="success" if status.zwave_service_active else "warning",
    )
    body.append(
        f"Puerto 3000: {'✓' if status.port_3000_open else '✗'}  "
        f"proceso:{'✓' if status.zwave_process_running else '✗'}\n",
        style="dim",
    )
    body.append(
        f"HA Z-Wave URL: {status.ha_zwave_ws_url or '(no detectada)'}"
        f"{' ✓' if status.zwave_ws_url_ok else ''}\n",
        style="success" if status.zwave_ws_url_ok else "dim",
    )

    body.append(f"\n[{label}/{status.severity}] ", style=f"bold {border}")
    body.append(f"{title}\n", style=border)
    if status.action_detail:
        body.append(f"{status.action_detail}\n", style="dim")
    if status.error:
        body.append(f"Error: {status.error}\n", style="bold red")

    if status.log_sample:
        body.append("\nTrazas relevantes:\n", style="info")
        for line in status.log_sample:
            body.append(f"  {line}\n", style="dim")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_mqtt_diagnostic(status: MqttDiagnosticStatus) -> None:
    """Panel de diagnóstico MQTT Z-Wave JS UI."""
    label, border, title = _ACTION_LABELS.get(
        status.recommended_action, ("?", "dim", "Estado desconocido")
    )

    body = Text()
    body.append("CONEXIÓN MQTT — Z-Wave JS UI\n", style="bold underline")
    body.append("----------------------------\n")

    if status.store_path:
        body.append(f"Ruta: {status.store_path}\n", style="dim")
        body.append(f"Servicio: {status.service_name}\n", style="dim")
    else:
        body.append("Ruta: ", style="info")
        body.append("no detectada\n", style="bold red")

    if status.settings_found:
        disabled_txt = (
            "SÍ" if status.mqtt_disabled else "NO" if status.mqtt_disabled is False else "?"
        )
        body.append("mqtt.disabled: ", style="info")
        body.append(f"{disabled_txt}\n")
        if status.mqtt_host:
            body.append(f"mqtt.host: {status.mqtt_host}:{status.mqtt_port or 1883}\n", style="dim")

    body.append("Errores en log hoy: ", style="info")
    err_style = "bold red" if status.has_mqtt_log_errors else "success"
    body.append("SÍ\n" if status.has_mqtt_log_errors else "NO\n", style=err_style)

    body.append("zwave-ui.service: ", style="info")
    body.append(
        "activo\n" if status.zwave_ui_service_active else "inactivo\n",
        style="success" if status.zwave_ui_service_active else "warning",
    )
    body.append(
        f"Puertos — 3000:{'✓' if status.port_3000_open else '✗'}  "
        f"8091:{'✓' if status.port_8091_open else '✗'}  "
        f"1883:{'✓' if status.port_1883_open else '✗'}\n",
        style="dim",
    )
    if status.broker_probe:
        body.append(f"Probe localhost:1883 → {status.broker_probe}\n", style="dim")

    if status.ha_container_found:
        body.append(f"HA Z-Wave URL: {status.ha_zwave_ws_url or '(no detectada)'}\n", style="dim")
        if status.ha_mqtt_integration:
            body.append(f"HA integración MQTT: {status.ha_mqtt_integration}\n", style="dim")

    body.append(f"\n[{label}] ", style=f"bold {border}")
    body.append(f"{title}\n", style=border)
    if status.action_detail:
        body.append(f"{status.action_detail}\n", style="dim")

    if status.mqtt_log_sample:
        body.append("\nÚltimas trazas MQTT:\n", style="info")
        for line in status.mqtt_log_sample:
            body.append(f"  {line[:100]}\n", style="dim")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_plugin_service(status: PluginServiceStatus) -> None:
    """Panel de verificación del custom component plugin_service."""
    if status.error:
        border = "red"
    elif status.plugin_exists:
        border = "green"
    else:
        border = "yellow"

    body = Text()
    body.append("CUSTOM COMPONENT — plugin_service\n", style="bold underline")
    body.append("--------------------------------\n")
    body.append(f"Ruta padre: {status.parent_dir}\n", style="dim")
    body.append(f"Ruta activa: {status.plugin_dir}\n", style="dim")
    body.append(
        "Nombres válidos: plugin_service* (plugin_service, v2, v0...)\n",
        style="dim",
    )

    body.append("custom_components/: ", style="info")
    body.append(
        "existe\n" if status.parent_exists else "NO existe\n",
        style="success" if status.parent_exists else "bold red",
    )

    body.append("plugin (service/_v2): ", style="info")
    body.append(
        "PRESENTE\n" if status.plugin_exists else "AUSENTE\n",
        style="success" if status.plugin_exists else "bold yellow",
    )
    if status.found_names:
        body.append("Carpetas halladas: ", style="info")
        body.append(", ".join(status.found_names) + "\n", style="success")

    if status.manifest_domain:
        ok_domain = status.manifest_domain.lower().startswith("plugin_service")
        body.append("manifest domain: ", style="info")
        body.append(
            f"{status.manifest_domain}\n",
            style="success" if ok_domain else "warning",
        )

    body.append("AWS credentials (/config): ", style="info")
    body.append(
        "PRESENTE\n" if status.aws_credentials_exists else "AUSENTE\n",
        style="success" if status.aws_credentials_exists else "bold yellow",
    )
    body.append(f"  → {status.aws_credentials_path}\n", style="dim")

    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))

    if status.components:
        t = Table(
            title="Contenido de custom_components/",
            box=box.ROUNDED,
            header_style="bold cyan",
            border_style="cyan",
        )
        t.add_column("#", style="dim", width=3)
        t.add_column("Carpeta / archivo")
        t.add_column("Tipo")
        for i, name in enumerate(status.components, 1):
            is_plugin = name.lower().startswith("plugin_service")
            kind = "plugin" if is_plugin else "otro"
            style = "bold green" if is_plugin else ""
            t.add_row(str(i), f"[{style}]{name}[/{style}]" if style else name, kind)
        console.print(t)

    if status.plugin_exists and status.plugin_entries:
        title = f"Contenido de {status.plugin_dir.split('/')[-1]}/"
        t2 = Table(
            title=title,
            box=box.ROUNDED,
            header_style="bold green",
            border_style="green",
        )
        t2.add_column("#", style="dim", width=3)
        t2.add_column("Entrada")
        for i, name in enumerate(status.plugin_entries, 1):
            t2.add_row(str(i), name)
        console.print(t2)


def panel_admin_network(status: AdminNetworkInstallStatus) -> None:
    """Panel host + custom component admin_network."""
    ha = status.ha
    host = status.host
    ready = ha.component_exists and host.service_active and host.health_ok
    if ha.error or host.error:
        border = "red"
    elif ready:
        border = "green"
    elif ha.component_exists or host.dir_exists:
        border = "yellow"
    else:
        border = "yellow"

    body = Text()
    body.append("ADMIN NETWORK — ADMIN DE RED\n", style="bold underline")
    body.append("----------------------------\n")

    body.append("Servicio host (/opt/admin_network)\n", style="accent")
    body.append("Directorio: ", style="info")
    body.append(
        "existe\n" if host.dir_exists else "AUSENTE\n",
        style="success" if host.dir_exists else "bold yellow",
    )
    body.append("systemd: ", style="info")
    body.append(
        "active\n" if host.service_active else "inactivo\n",
        style="success" if host.service_active else "bold yellow",
    )
    body.append("API /health :8765: ", style="info")
    body.append(
        "OK\n" if host.health_ok else f"{host.health_detail or 'sin respuesta'}\n",
        style="success" if host.health_ok else "bold yellow",
    )
    body.append("/etc/admin_network.env: ", style="info")
    body.append(
        "presente\n" if host.env_exists else "AUSENTE\n",
        style="success" if host.env_exists else "bold yellow",
    )
    if host.api_key:
        from local_config import mask_secret

        body.append("API key: ", style="info")
        body.append(f"{mask_secret(host.api_key)}\n", style="success")
        body.append(
            "  (completa: menú opción «Mostrar API key»)\n",
            style="dim",
        )

    body.append("Config entry HA: ", style="info")
    if status.ha_entry_configured:
        body.append("OK (auto)\n", style="success")
        if status.ha_entry_detail:
            body.append(f"  {status.ha_entry_detail}\n", style="dim")
    else:
        body.append(f"{status.ha_entry_detail or 'pendiente'}\n", style="bold yellow")

    body.append("WiFi watchdog: ", style="info")
    if host.wifi_watchdog_active:
        body.append("activo (cada 5 min)\n", style="success")
    elif host.wifi_watchdog_enabled:
        body.append("habilitado pero inactivo\n", style="bold yellow")
    else:
        body.append(
            "AUSENTE — reinstale host para auto-recovery\n",
            style="bold yellow",
        )

    body.append("\nIntegración HA (custom_components/admin_network)\n", style="accent")
    body.append("custom_components/: ", style="info")
    body.append(
        "existe\n" if ha.parent_exists else "NO existe\n",
        style="success" if ha.parent_exists else "bold red",
    )
    body.append("admin_network: ", style="info")
    body.append(
        "PRESENTE\n" if ha.component_exists else "AUSENTE\n",
        style="success" if ha.component_exists else "bold yellow",
    )
    if ha.manifest_version:
        body.append(f"versión: {ha.manifest_version}\n", style="dim")

    body.append(
        "\nTras instalar: la API key se inyecta en HA automáticamente "
        "(host 127.0.0.1 / puerto 8765).\n"
        "Si falta la entry, use «Configurar integración en HA» o añádala en la UI.\n",
        style="dim",
    )

    if ha.error:
        body.append(f"\nHA: {ha.error}\n", style="bold red")
    if host.error:
        body.append(f"\nHost: {host.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_nexxo_led(status: NexxoLedManagerStatus) -> None:
    """Panel para el Nexxo LED Manager."""
    if status.error:
        border = "red"
    elif status.installed:
        border = "green"
    else:
        border = "yellow"

    body = Text()
    body.append("NEXXO LED MANAGER\n", style="bold underline")
    body.append("-----------------\n")
    body.append("Estado: ", style="info")
    body.append(
        "INSTALADO\n" if status.installed else "NO INSTALADO\n",
        style="success" if status.installed else "bold yellow",
    )
    if status.version:
        body.append(f"Versión: {status.version}\n", style="dim")
    
    body.append(
        "\nEste gestor permite controlar los LEDs del Nexxo 800 desde el sistema.\n",
        style="dim",
    )
    if status.error:
        body.append(f"\nError: {status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_hotspot(status: HotspotStatus) -> None:
    """Zona Wi-Fi de rescate nexxo-hotspot."""
    if status.error or status.port_conflicts:
        border = "red"
    elif status.installed and status.timer_active:
        border = "green"
    else:
        border = "yellow"

    body = Text()
    body.append("ZONA WI-FI DE RESCATE\n", style="bold underline")
    body.append("---------------------\n")
    body.append("SSID esperado (MAC Ethernet): ", style="info")
    body.append(f"{status.expected_ssid or '?'}\n", style="bold")
    if status.ssid and status.ssid != status.expected_ssid:
        body.append("SSID instalado: ", style="info")
        body.append(f"{status.ssid} (distinto: reinstale)\n", style="bold yellow")
    body.append("Perfil NetworkManager: ", style="info")
    body.append(
        f"presente ({status.interface})\n" if status.profile_exists else "AUSENTE\n",
        style="success" if status.profile_exists else "bold yellow",
    )
    body.append("Timer automático: ", style="info")
    if status.timer_active:
        body.append("activo (cada 30 s)\n", style="success")
    elif status.timer_enabled:
        body.append("habilitado pero inactivo\n", style="bold yellow")
    else:
        body.append("AUSENTE\n", style="bold yellow")
    body.append("Zona Wi-Fi: ", style="info")
    if status.hotspot_active:
        mode = "forzada" if status.forced else "automática"
        body.append(
            f"ENCENDIDA ({mode}) · {status.clients} cliente(s) · SSH root@{status.address}\n",
            style="success",
        )
    else:
        body.append("apagada\n", style="dim")

    if status.dns_disabled:
        body.append("DNS propio: ", style="info")
        body.append("desactivado (el 53 lo usa otro dnsmasq; solo reparte IPs)\n", style="dim")
    if status.port_conflicts:
        body.append("Puertos DNS/DHCP (53/67): ", style="info")
        body.append(
            f"OCUPADOS por {', '.join(status.port_conflicts)} — la zona Wi-Fi no podrá dar IPs\n",
            style="bold red",
        )

    if status.recent_log:
        body.append("\nÚltimos eventos:\n", style="accent")
        body.append(f"{status.recent_log}\n", style="dim")

    body.append(
        "\nSe enciende sola si el controlador pasa 90 s sin Ethernet ni Wi-Fi cliente; "
        "se apaga al volver la red.\n",
        style="dim",
    )
    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_helper_manager(status: HaIntegrationStatus) -> None:
    """Panel custom component helper_manager."""
    if status.error and not status.parent_exists:
        border = "red"
    elif status.component_exists:
        border = "green"
    else:
        border = "yellow"

    body = Text()
    body.append("HELPER MANAGER — ADMIN AUXILIARES\n", style="bold underline")
    body.append("---------------------------------\n")
    body.append(f"Ruta: {status.component_dir}\n", style="dim")
    body.append("custom_components/: ", style="info")
    body.append(
        "existe\n" if status.parent_exists else "NO existe\n",
        style="success" if status.parent_exists else "bold red",
    )
    body.append("helper_manager: ", style="info")
    body.append(
        "PRESENTE\n" if status.component_exists else "AUSENTE\n",
        style="success" if status.component_exists else "bold yellow",
    )
    if status.manifest_version:
        body.append(f"versión: {status.manifest_version}\n", style="dim")
    if status.manifest_domain:
        body.append(f"domain: {status.manifest_domain}\n", style="dim")
    body.append(
        "\nTras instalar: reinicie HA y añada 'Horus Helper Manager' en la UI.\n",
        style="dim",
    )
    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_blueprint_manager(status: HaIntegrationStatus) -> None:
    """Panel custom component blueprint_manager."""
    if status.error and not status.parent_exists:
        border = "red"
    elif status.component_exists:
        border = "green"
    else:
        border = "yellow"

    body = Text()
    body.append("BLUEPRINT MANAGER — GESTOR DE BLUEPRINTS\n", style="bold underline")
    body.append("---------------------------------------\n")
    body.append(f"Ruta: {status.component_dir}\n", style="dim")
    body.append("custom_components/: ", style="info")
    body.append(
        "existe\n" if status.parent_exists else "NO existe\n",
        style="success" if status.parent_exists else "bold red",
    )
    body.append("blueprint_manager: ", style="info")
    body.append(
        "PRESENTE\n" if status.component_exists else "AUSENTE\n",
        style="success" if status.component_exists else "bold yellow",
    )
    if status.manifest_version:
        body.append(f"versión: {status.manifest_version}\n", style="dim")
    if status.manifest_domain:
        body.append(f"domain: {status.manifest_domain}\n", style="dim")
    body.append(
        "\nTras instalar y reiniciar HA, los Blueprints se gestionarán automáticamente.\n",
        style="dim",
    )
    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_hacs(status: HacsStatus) -> None:
    """Panel HACS (custom_components/hacs + compatibilidad HA)."""
    integ = status.integration
    if (integ.error and not integ.parent_exists) or status.ha_compatible is False:
        border = "red"
    elif integ.component_exists:
        border = "green"
    else:
        border = "yellow"

    body = Text()
    body.append("HACS — HOME ASSISTANT COMMUNITY STORE\n", style="bold underline")
    body.append("-------------------------------------\n")
    body.append(f"Ruta: {integ.component_dir}\n", style="dim")
    body.append("Home Assistant: ", style="info")
    if status.ha_compatible is None:
        body.append("versión no detectada\n", style="bold yellow")
    elif status.ha_compatible:
        body.append(f"{status.ha_version} (compatible)\n", style="success")
    else:
        body.append(
            f"{status.ha_version} — requiere >= {status.min_ha_version}\n",
            style="bold red",
        )
    body.append("hacs: ", style="info")
    body.append(
        "PRESENTE\n" if integ.component_exists else "AUSENTE\n",
        style="success" if integ.component_exists else "bold yellow",
    )
    if integ.manifest_version:
        body.append(f"versión: {integ.manifest_version}\n", style="dim")
    body.append("Integración añadida en HA: ", style="info")
    body.append(
        "SÍ\n" if status.entry_configured else "NO\n",
        style="success" if status.entry_configured else "bold yellow",
    )
    body.append(
        "\nTras instalar: reinicie HA, añada 'HACS' en Dispositivos y Servicios "
        "y autorice con su cuenta GitHub (github.com/login/device).\n",
        style="dim",
    )
    if integ.error:
        body.append(f"\n{integ.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_zwave_panel(status: ZwavePanelStatus) -> None:
    """Panel lateral Z-Wave JS UI (www + panel_custom)."""
    if status.error:
        border = "red"
    elif status.installed:
        border = "green"
    else:
        border = "yellow"

    body = Text()
    body.append("Z-WAVE JS UI — PANEL LATERAL\n", style="bold underline")
    body.append("----------------------------\n")
    body.append(f"Config: {status.config_dir or '-'}\n", style="dim")
    body.append("www/zwave-panel.js: ", style="info")
    body.append(
        "PRESENTE\n" if status.js_exists else "AUSENTE\n",
        style="success" if status.js_exists else "bold yellow",
    )
    if status.js_path:
        body.append(f"  {status.js_path}\n", style="dim")
    body.append("configuration.yaml: ", style="info")
    if not status.yaml_exists:
        body.append("no existe\n", style="bold red")
    else:
        body.append("presente\n", style="success")
    body.append("panel_custom zwave-ui-panel: ", style="info")
    body.append(
        "OK\n" if status.yaml_ok else "FALTA\n",
        style="success" if status.yaml_ok else "bold yellow",
    )
    body.append("zwave_ui_proxy: ", style="info")
    body.append(
        "OK\n" if status.proxy_yaml_ok else "FALTA\n",
        style="success" if status.proxy_yaml_ok else "bold yellow",
    )
    body.append("custom_components/zwave_ui_proxy: ", style="info")
    body.append(
        "PRESENTE\n" if status.proxy_installed else "AUSENTE\n",
        style="success" if status.proxy_installed else "bold yellow",
    )
    if status.proxy_path:
        body.append(f"  {status.proxy_path}\n", style="dim")
    if status.has_iframe_zwave:
        body.append("panel_iframe zwave (legado): ", style="info")
        body.append("PRESENTE (se quita al instalar)\n", style="bold yellow")
    body.append(
        "\nIframe: /zwave-ui-proxy/ (mismo sitio, HTTPS). "
        "HA reenvía a 127.0.0.1:8091.\n"
        "No se usa https://zwave-{host}.rhorus.com.\n"
        "Tras instalar, reinicie HA para cargar la integración.\n",
        style="dim",
    )
    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_lovelace_card(status: LovelaceCardStatus) -> None:
    """Tarjeta Lovelace sin HACS (www/<slug> + .storage/lovelace_resources)."""
    if status.error:
        border = "red"
    elif status.installed:
        border = "green"
    else:
        border = "yellow"

    title = f"{status.name.upper()} — TARJETA LOVELACE"
    body = Text()
    body.append(f"{title}\n", style="bold underline")
    body.append("-" * len(title) + "\n")
    body.append(f"GitHub: {status.repo}\n", style="dim")
    body.append("JS en www: ", style="info")
    body.append(
        "PRESENTE\n" if status.js_exists else "AUSENTE\n",
        style="success" if status.js_exists else "bold yellow",
    )
    if status.js_path:
        body.append(f"  {status.js_path}\n", style="dim")
    body.append("Recurso Lovelace: ", style="info")
    body.append(
        "REGISTRADO\n" if status.resource_registered else "FALTA\n",
        style="success" if status.resource_registered else "bold yellow",
    )
    if status.resource_url:
        body.append(f"  {status.resource_url}\n", style="dim")
    if status.version:
        body.append(f"Versión: {status.version}\n", style="dim")
    if status.hacs_copy:
        body.append("Copia de HACS: ", style="info")
        body.append("DETECTADA (elimínela en HACS para no duplicar)\n", style="bold yellow")
    if status.yaml_resource_mode:
        body.append("Lovelace en modo YAML: ", style="info")
        body.append(
            "SÍ — HA ignora lovelace_resources; añada el recurso en configuration.yaml\n",
            style="bold red",
        )
    body.append(
        "\nTras instalar: reinicie HA y recargue el navegador (Ctrl+F5). "
        "Añada la tarjeta desde Editar panel → Añadir tarjeta.\n",
        style="dim",
    )
    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_ha_configuration(status: HaConfigurationStatus) -> None:
    """Panel HTTP: YAML legado + .storage/http (trusted_proxies)."""
    if status.error:
        border = "red"
    elif status.proxy_ok and (not status.uses_storage_http or status.http_ok):
        border = "green"
    elif status.has_http_block or not status.proxy_ok:
        border = "yellow"
    else:
        border = "yellow"

    body = Text()
    body.append("HOME ASSISTANT — CONECTIVIDAD HTTP / PROXY\n", style="bold underline")
    body.append("------------------------------\n")
    if status.ha_version:
        body.append(f"HA: {status.ha_version}\n", style="dim")
    body.append(f"YAML: {status.path}\n", style="dim")
    if status.storage_path:
        body.append(f"Storage: {status.storage_path}\n", style="dim")

    def _flag(label: str, ok: bool, missing: str = "FALTA") -> None:
        body.append(f"{label}: ", style="info")
        body.append("OK\n" if ok else f"{missing}\n", style="success" if ok else "bold yellow")

    body.append("configuration.yaml: ", style="info")
    if not status.exists:
        body.append("no existe\n", style="dim")
    elif status.is_empty:
        body.append("vacío\n", style="bold yellow")
    else:
        body.append("presente\n", style="success")
    _flag("Bloque http legado", not status.has_http_block, "PRESENTE")

    body.append("\n")
    body.append(".storage/http: ", style="info")
    body.append("presente\n" if status.storage_exists else "no existe\n",
                style="success" if status.storage_exists else "bold yellow")
    _flag("use_x_forwarded_for (stable)", status.storage_use_x_forwarded_for)
    _flag("trusted_proxies 127.0.0.1/32", status.storage_has_proxy_ipv4)
    _flag("trusted_proxies ::1/128", status.storage_has_proxy_ipv6)
    _flag("pending=null (no revierte a 5 min)", not status.storage_pending, "HAY PENDING")
    _flag("yaml_migration_done", status.storage_yaml_migration_done)

    body.append("\nModo: ", style="info")
    body.append(
        "HAS 2026.8+ (.storage)\n" if status.uses_storage_http else "HAS legado (YAML)\n",
        style="success" if status.uses_storage_http else "dim",
    )
    body.append("Túnel HA (evita 400): ", style="info")
    body.append(
        "OK\n" if status.proxy_ok else "FALTA trusted_proxies\n",
        style="success" if status.proxy_ok else "bold yellow",
    )

    body.append("\nEscaneo Discovery: ", style="info")
    if status.discovery_enabled:
        body.append("ACTIVO\n", style="bold yellow")
    else:
        body.append("DESACTIVADO\n", style="success")
    if status.discovery_detail:
        body.append(f"  {status.discovery_detail}\n", style="dim")
    _flag("Integraciones core (history, logbook…)", not status.core_missing, "FALTAN")
    if status.core_missing:
        body.append(f"  Faltan: {', '.join(status.core_missing)}\n", style="bold yellow")

    body.append("\nIncludes YAML: ", style="info")
    body.append(
        "OK\n" if status.yaml_includes_ok else "INCOMPLETO\n",
        style="success" if status.yaml_includes_ok else "bold yellow",
    )
    _flag("automation: !include", status.has_automation_include)
    _flag("script: !include", status.has_script_include)
    _flag("scene: !include", status.has_scene_include)
    _flag("automations.yaml", status.automations_file_exists, "NO EXISTE")
    _flag("scripts.yaml", status.scripts_file_exists, "NO EXISTE")
    _flag("scenes.yaml", status.scenes_file_exists, "NO EXISTE")
    for issue in status.yaml_issues[:6]:
        body.append(f"  • {issue}\n", style="bold yellow")

    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    # Borde rojo/amarillo si faltan includes (causa típica del timeout de automatizaciones)
    if not status.yaml_includes_ok and border == "green":
        border = "yellow"

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_ha_theme(status: HaThemeStatus) -> None:
    """Panel del tema Horus: archivos, include en configuration.yaml y paleta."""
    from ha_theme_manager import HISTORY_COLORS, THEME_NAME, THEMES_INCLUDE

    if status.error or status.frontend_themes_conflict:
        border = "red"
    elif status.installed:
        border = "green"
    else:
        border = "yellow"

    body = Text()
    body.append("HOME ASSISTANT — COLORES DEL HISTORIAL (TEMA HORUS)\n", style="bold underline")
    body.append("------------------------------\n")
    body.append(f"Tema: {status.theme_path}\n", style="dim")

    def _flag(label: str, ok: bool, missing: str = "FALTA") -> None:
        body.append(f"{label}: ", style="info")
        body.append("OK\n" if ok else f"{missing}\n", style="success" if ok else "bold yellow")

    _flag("Carpeta themes", status.themes_dir_exists, "NO EXISTE")
    if not status.theme_exists:
        _flag(f"Archivo {status.theme_path.rsplit('/', 1)[-1]}", False, "NO EXISTE")
    else:
        _flag("Colores estándar Horus", status.theme_up_to_date, "DIFERENTES")
    _flag(f"configuration.yaml ({THEMES_INCLUDE})", status.frontend_themes_ok,
          "CONFLICTO" if status.frontend_themes_conflict else "FALTA")
    if status.frontend_themes_detail and not status.frontend_themes_ok:
        body.append(f"  {status.frontend_themes_detail}\n", style="bold yellow")
    _flag(f"Tema por defecto = {THEME_NAME}", status.default_theme_set,
          f"ACTUAL: {status.default_theme or 'nativo'}")

    table = Table(box=box.SIMPLE, show_header=True, header_style="label", padding=(0, 1))
    table.add_column("Grupo")
    table.add_column("Estándar")
    table.add_column("En equipo")
    for label, var, color in HISTORY_COLORS:
        current = status.colors.get(var, "")
        table.add_row(
            label,
            Text.assemble(("██ ", color), color),
            Text.assemble(("██ ", current), current) if current else Text("—", style="dim"),
        )

    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(
        Panel(Group(body, table), border_style=border, box=box.ROUNDED, padding=(1, 2))
    )


def panel_ha_recorder(status: HaRecorderStatus) -> None:
    """Panel de retención del historial (recorder) y tamaño de la base de datos."""
    from ha_update_manager import MAX_DB_MB

    db_alert = status.db_mb > MAX_DB_MB
    if status.error:
        border = "red"
    elif db_alert or not status.auto_purge:
        border = "yellow"
    else:
        border = "green"

    body = Text()
    body.append("HOME ASSISTANT — HISTORIAL Y BASE DE DATOS (RECORDER)\n", style="bold underline")
    body.append("------------------------------\n")
    body.append(f"{status.yaml_path}\n", style="dim")

    def _row(label: str, value: str, ok: bool = True) -> None:
        body.append(f"{label}: ", style="info")
        body.append(f"{value}\n", style="success" if ok else "bold yellow")

    origin = "configurado" if status.keep_days_explicit else "valor por defecto de HA"
    _row("Retención (purge_keep_days)", f"{status.purge_keep_days} días ({origin})")
    _row(
        "Purga automática (auto_purge)",
        "SÍ (cada noche a las 04:12)" if status.auto_purge else "NO — el historial crece sin límite",
        status.auto_purge,
    )
    if status.custom_db_url:
        _row("Base de datos", "externa (db_url)")
    elif status.db_mb < 0:
        _row("Base de datos", "home-assistant_v2.db no encontrada", False)
    else:
        _row(
            "Base de datos",
            f"{status.db_mb} MB" + (f" (> {MAX_DB_MB} MB)" if db_alert else ""),
            not db_alert,
        )
    if status.free_mb >= 0:
        _row("Espacio libre en disco", f"{status.free_mb} MB")

    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_camera_videos(status: CameraVideoStatus) -> None:
    """Panel de retención de videos de cámaras y tamaño de /media."""
    from ha_config_manager import format_retention

    healthy = status.command_present and status.automation_present
    if status.error or status.stats_error:
        border = "red"
    elif not healthy:
        border = "yellow"
    else:
        border = "green"

    body = Text()
    body.append("CÁMARAS — RETENCIÓN DE VIDEOS (/media)\n", style="bold underline")
    body.append("------------------------------\n")
    body.append(f"{status.yaml_path}\n", style="dim")

    def _row(label: str, value: str, ok: bool = True) -> None:
        body.append(f"{label}: ", style="info")
        body.append(f"{value}\n", style="success" if ok else "bold yellow")

    if status.command_present and not status.error:
        _row(
            "Retención (shell_command)",
            f"{format_retention(status.keep_minutes)} ({status.keep_minutes} min)",
        )
    else:
        _row("Retención (shell_command)", "NO configurada — los videos no se borran", False)
    _row(
        "Automatización de purga",
        "SÍ (llama a shell_command.limpiar_videos_antiguos)"
        if status.automation_present
        else "NO — el shell_command nunca se ejecuta",
        status.automation_present,
    )
    _row(
        "Carpeta en el controlador",
        status.media_host_dir or f"{status.media_dir} solo dentro del contenedor (no persistente)",
        bool(status.media_host_dir),
    )
    if not status.media_exists:
        _row("Videos", "la carpeta no existe", False)
    elif status.total_mb >= 0:
        count = f" en {status.video_count} video(s)" if status.video_count >= 0 else ""
        _row("Tamaño de la carpeta", f"{status.total_mb} MB{count}")
    if status.expired_count > 0:
        _row(
            "Pendientes de borrar",
            f"{status.expired_count} video(s), ~{status.expired_mb} MB",
            False,
        )
    elif status.expired_count == 0:
        _row("Pendientes de borrar", "ninguno")
    if status.free_mb >= 0:
        _row("Espacio libre en disco", f"{status.free_mb} MB")

    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")
    if status.stats_error:
        body.append(f"\nNo se pudo medir la carpeta: {status.stats_error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_yaml_content(content: str, path: str, max_lines: int = 400) -> None:
    """Muestra un YAML remoto con resaltado (truncado si es muy largo)."""
    lines = (content or "").splitlines()
    truncated = False
    if len(lines) > max_lines:
        shown = "\n".join(lines[:max_lines])
        truncated = True
    else:
        shown = content or "(vacío)"

    syntax = Syntax(
        shown if shown.endswith("\n") or not shown else shown + "\n",
        "yaml",
        theme="monokai",
        line_numbers=True,
        word_wrap=False,
    )
    title = f"YAML — {path}"
    if truncated:
        title += f" (primeras {max_lines} líneas de {len(lines)})"
    console.print(Panel(syntax, title=title, border_style="cyan", box=box.ROUNDED))
    if truncated:
        info(
            f"Archivo truncado en pantalla ({len(lines)} líneas totales). "
            "Revise el resto por SSH si hace falta."
        )


def panel_debian_repair(status: DebianRepairStatus) -> None:
    """Diagnóstico APT/venv Debian 11 para modo corrección de errores."""
    if status.error:
        border = "red"
    elif status.needs_repair:
        border = "yellow"
    elif status.venv_works and status.is_debian11:
        border = "green"
    else:
        border = "cyan"

    body = Text()
    body.append("DEBIAN 11 — APT + PYTHON VENV\n", style="bold underline")
    body.append("--------------------------------\n")

    body.append("Sistema: ", style="info")
    os_txt = (
        f"{status.os_id or '?'} {status.version_id or '?'} "
        f"({status.version_codename or '?'})"
    )
    body.append(
        f"{os_txt}\n",
        style="success" if status.is_debian11 else "bold yellow",
    )
    body.append(f"Arquitectura: {status.arch or '-'}\n", style="dim")
    body.append(f"Python: {status.python_version or '-'}\n", style="dim")
    if status.python39_version:
        body.append(f"python3.9 pkg: {status.python39_version}\n", style="dim")

    body.append("python3 -m venv: ", style="info")
    body.append(
        "OK\n" if status.venv_works else "FALLA\n",
        style="success" if status.venv_works else "bold red",
    )
    body.append("archive.debian.org: ", style="info")
    body.append(
        "sí\n" if status.has_archive_mirror else "no\n",
        style="success" if status.has_archive_mirror else "dim",
    )
    body.append("mirror security en sources: ", style="info")
    body.append(
        "SÍ (quitar si update da 404)\n" if status.has_security_mirror else "no\n",
        style="bold yellow" if status.has_security_mirror else "success",
    )

    if status.detail:
        body.append(f"\n{status.detail}\n", style="warning" if status.needs_repair else "dim")
    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))

    if status.sources_preview:
        console.print(
            Panel(
                status.sources_preview,
                title="[subtitle]/etc/apt/sources.list[/subtitle]",
                border_style="dim",
                box=box.ROUNDED,
            )
        )


def panel_clock(status: ClockStatus) -> None:
    """Hora del controlador vs PC, NTP y zona horaria."""
    if status.error:
        border = "red"
    elif status.needs_fix:
        border = "yellow"
    else:
        border = "green"

    body = Text()
    body.append("RELOJ / NTP\n", style="bold underline")
    body.append("-----------\n")
    body.append("Controlador: ", style="info")
    body.append(f"{status.remote_time or '?'}\n", style="value")
    body.append("Este PC:     ", style="info")
    body.append(f"{status.pc_time or '?'}\n", style="dim")
    body.append("Desfase:     ", style="info")
    drift_style = "success" if abs(status.drift_s) <= 30 else "bold red"
    body.append(f"{status.drift_s:+d} s\n", style=drift_style)
    body.append("Zona horaria: ", style="info")
    body.append(f"{status.timezone or '?'}\n", style="dim")

    body.append("NTP activado: ", style="info")
    body.append(
        f"{status.ntp_enabled or '?'}\n",
        style="success" if status.ntp_enabled == "yes" else "bold yellow",
    )
    body.append("NTP sincronizado: ", style="info")
    body.append(
        f"{status.ntp_synced or '?'}\n",
        style="success" if status.ntp_synced == "yes" else "bold yellow",
    )
    body.append("Servicio: ", style="info")
    body.append(f"{status.sync_service or 'ninguno activo'}\n", style="dim")
    body.append("Reloj hardware (RTC): ", style="info")
    body.append(f"{status.rtc_time if status.has_rtc else 'no detectado'}\n", style="dim")

    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_system_health(status: SystemHealthStatus) -> None:
    border = "red" if status.has_failed or status.error else "cyan"
    body = Text()
    body.append("SALUD DEL SISTEMA\n", style="bold underline")
    body.append("-----------------\n")
    if status.uptime:
        body.append(f"Uptime: {status.uptime}\n", style="dim")
    if status.memory:
        body.append("Memoria:\n", style="info")
        body.append(f"{status.memory}\n", style="dim")
    if status.disk:
        body.append("Disco:\n", style="info")
        body.append(f"{status.disk}\n", style="dim")
    body.append("Unidades fallidas: ", style="info")
    if status.has_failed:
        body.append("SÍ\n", style="bold red")
        body.append(f"{status.failed_units}\n", style="warning")
    else:
        body.append("ninguna\n", style="success")
    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")
    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))


def panel_backup_manager(status: BackupManagerStatus) -> None:
    """Panel de espacio en disco y listado de backups."""
    border = "red" if status.error or status.low_space else "cyan"
    body = Text()
    body.append("GESTIÓN DE BACKUPS\n", style="bold underline")
    body.append("------------------\n")

    body.append("Espacio libre (/): ", style="info")
    free_style = "bold red" if status.low_space else "success"
    body.append(
        f"{status.root_free or '-'}  (usado {status.root_used_pct or '-'})\n",
        style=free_style,
    )
    if status.low_space:
        body.append(
            "  ⚠ Poco espacio: se recomiendan ≥2.5 GB libres antes de actualizar HA.\n",
            style="bold yellow",
        )

    body.append(f"Config HA: {status.ha_config_path or '-'}\n", style="dim")
    body.append(f"Store Z-Wave: {status.zwave_store_path or '-'}\n", style="dim")

    if status.docker_summary:
        body.append("\nDocker system df:\n", style="info")
        for line in status.docker_summary.splitlines()[:6]:
            body.append(f"  {line}\n", style="dim")

    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))

    t = Table(
        title="Backups detectados",
        box=box.ROUNDED,
        header_style="bold cyan",
        border_style="cyan",
    )
    t.add_column("#", style="dim", width=3)
    t.add_column("Tipo", width=8)
    t.add_column("Fecha", width=12)
    t.add_column("Tamaño", justify="right", width=8)
    t.add_column("Ruta")

    if not status.backups:
        t.add_row("-", "-", "-", "-", "(ninguno)")
    else:
        for i, b in enumerate(status.backups, 1):
            kind = "HA" if b.kind == "ha" else "Z-Wave" if b.kind == "zwave" else b.kind
            t.add_row(str(i), kind, b.date_label or "-", b.size or "-", b.path)

    console.print(t)


def panel_horus_backup(status: HorusBackupStatus) -> None:
    """Preflight del backup remoto HORUS + backups en el controlador."""
    warn = bool(status.error) or not status.enough_space
    body = Text()
    body.append("BACKUP REMOTO HORUS\n", style="bold underline")
    body.append("-------------------\n")

    def _row(label: str, value: str, style: str = "success") -> None:
        body.append(f"{label}: ", style="info")
        body.append(f"{value}\n", style=style)

    _row("Equipo", f"{status.device_id or '-'}  ({status.hostname or '-'})")
    ha_state = "en marcha" if status.ha_running else "detenido"
    _row(
        "Home Assistant",
        f"{status.ha_container or 'no detectado'} · {ha_state} · v{status.ha_version or '?'}",
        "success" if status.ha_running else "warning",
    )
    _row(
        "Z-Wave JS UI",
        f"{status.zwave_service or '-'} · {'activo' if status.zwave_active else 'inactivo'}",
        "success" if status.zwave_active else "warning",
    )
    _row("Config HA", status.config_path if status.config_exists else f"{status.config_path} (no existe)",
         "dim" if status.config_exists else "error")
    _row("Store Z-Wave", status.store_path if status.store_exists else f"{status.store_path} (no existe)",
         "dim" if status.store_exists else "error")

    est = HorusArchive(path="", name="", size_bytes=status.estimated_bytes).size_human
    free = HorusArchive(path="", name="", size_bytes=status.free_bytes).size_human
    _row("Tamaño a empaquetar (sin DB)", f"~{est}  ·  libre {free}",
         "success" if status.enough_space else "error")

    if status.nvm_latest:
        age = status.nvm_age_days
        style = "success" if 0 <= age <= 30 else "warning"
        _row("Respaldo NVM antena", f"{status.nvm_latest.rsplit('/', 1)[-1]} (hace {age:g} días)", style)
    else:
        _row("Respaldo NVM antena", "no encontrado", "warning")
        body.append(
            "  ⚠ Sin .bin de la antena: si cambia el hardware habrá que re-emparejar.\n"
            "    Genérelo en Z-Wave JS UI › Configuración › Backup NVM (o programe backups NVM).\n",
            style="warning",
        )

    if status.snapshots:
        stamps = sorted({s.stamp for s in status.snapshots}, reverse=True)
        body.append(f"\nCopias apartadas (revertibles): {len(stamps)}\n", style="warning")
    if status.error:
        body.append(f"\n{status.error}\n", style="bold red")

    console.print(Panel(body, border_style="red" if warn else "cyan", box=box.ROUNDED, padding=(1, 2)))
    table_horus_archives(status.remote_archives, title="Backups .tar.gz en el controlador")


def table_horus_archives(archives: list[HorusArchive], title: str) -> None:
    t = Table(title=title, box=box.ROUNDED, header_style="bold cyan", border_style="cyan")
    t.add_column("#", style="dim", width=3)
    t.add_column("Equipo", width=8)
    t.add_column("Fecha", width=16)
    t.add_column("Tamaño", justify="right", width=10)
    t.add_column("Archivo")
    if not archives:
        t.add_row("-", "-", "-", "-", "(ninguno)")
    for i, a in enumerate(archives, 1):
        s = a.stamp
        date = f"{s[0:4]}-{s[4:6]}-{s[6:8]} {s[9:11]}:{s[11:13]}" if len(s) == 13 else s
        name = a.name + ("  [guía manual]" if a.legacy else "")
        t.add_row(str(i), a.device_id or "?", date, a.size_human, name)
    console.print(t)


def table_horus_snapshots(snapshots: list[HorusSnapshot]) -> list[str]:
    """Muestra copias apartadas agrupadas por sello. Devuelve los sellos en orden."""
    stamps = sorted({s.stamp for s in snapshots}, reverse=True)
    t = Table(title="Copias apartadas por restore/reset", box=box.ROUNDED,
              header_style="bold cyan", border_style="yellow")
    t.add_column("#", style="dim", width=3)
    t.add_column("Fecha", width=19)
    t.add_column("Motivo", width=12)
    t.add_column("Incluye")
    if not stamps:
        t.add_row("-", "-", "-", "(ninguna)")
    for i, stamp in enumerate(stamps, 1):
        group = [s for s in snapshots if s.stamp == stamp]
        reason = "restore" if group[0].reason == "pre_restore" else "reset"
        kinds = ", ".join("HA" if s.kind == "ha" else "Z-Wave" for s in group)
        date = f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}"
        t.add_row(str(i), date, reason, kinds)
    console.print(t)
    return stamps


def panel_maintenance(status: MaintenanceStatus) -> None:
    """Panel de mantenimiento preventivo y limpieza."""
    border = "yellow" if (status.nested_config_detected or status.ha_db_alert or status.old_archives) else "cyan"
    body = Text()
    body.append("MANTENIMIENTO Y LIMPIEZA\n", style="bold underline")
    body.append("------------------------\n")

    def _row(label: str, value: str, alert: bool = False) -> None:
        body.append(f"{label}: ", style="info")
        style = "bold red" if alert else "success"
        body.append(f"{value}\n", style=style)

    _row("Caché APT", status.apt_cache_size)
    _row("Caché NPM", status.npm_cache_size)
    _row("Logs Sistema", status.journal_size)

    db_alert = status.ha_db_alert
    _row("Base Datos HA", f"{status.ha_db_size_mb:.1f} MB", alert=db_alert)
    if db_alert:
        body.append(
            "  ⚠ DB > 500MB: reduzca los días en Home Assistant → Configuración HTTP, "
            "Proxy y Discovery → 13 Historial.\n",
            style="warning",
        )

    if status.nested_config_detected:
        body.append("\n[bold red]⚠ BASURA DETECTADA:[/bold red] Carpeta /config/config/ duplicada.\n", style="error")

    if status.old_archives:
        body.append(f"\n[bold yellow]⚠ ARCHIVOS ANTIGUOS:[/bold yellow] {len(status.old_archives)} backups .zip/.tar.gz (>30d).\n", style="warning")
        for arc in status.old_archives[:3]:
            body.append(f"  • {arc.split('/')[-1]}\n", style="dim")
        if len(status.old_archives) > 3:
            body.append(f"  ... y {len(status.old_archives)-3} más.\n", style="dim")

    if status.custom_components:
        body.append("\n[info]Custom Components:[/info]\n", style="subtitle")
        for cc in status.custom_components:
            body.append(f"  • {cc}\n", style="dim")

    if status.last_cleanup_summary:
        body.append(f"\n[info]Última acción:[/info] {status.last_cleanup_summary}\n", style="success")

    console.print(Panel(body, border_style=border, box=box.ROUNDED, padding=(1, 2)))
