"""Modelos de datos para respuestas de la API."""

from dataclasses import dataclass, field
from typing import Optional

from paths import (
    REMOTE_CUSTOM_COMPONENTS,
    REMOTE_CONFIGURATION_YAML,
    REMOTE_PLUGIN_AWS_CREDENTIALS,
)


@dataclass
class CommandResult:
    stdout: str
    stderr: str
    exit_code: int

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


@dataclass
class NetworkDevice:
    device: str
    device_type: str
    state: str
    connection: str
    mac: str = ""


@dataclass
class ConnectionProfile:
    name: str
    device: str
    ipv4_method: str
    ipv4_addresses: str
    ipv4_gateway: str
    ipv4_dns: str
    ipv4_ignore_auto_dns: str = ""
    ipv4_dns_active: str = ""


@dataclass
class NetworkStatus:
    devices: list[NetworkDevice] = field(default_factory=list)
    default_gateway: str = ""
    raw_device_status: str = ""
    raw_ip_addr: str = ""


@dataclass
class WifiNetwork:
    ssid: str
    signal: str
    security: str
    in_use: bool


@dataclass
class HostnameInfo:
    static_hostname: str
    pretty_hostname: str
    raw: str


@dataclass
class ZeroTierNetwork:
    nwid: str
    name: str
    status: str
    type: str
    dev: str
    ip: str


@dataclass
class ZeroTierStatus:
    installed: bool
    version: str = ""
    service_active: bool = False
    networks: list[ZeroTierNetwork] = field(default_factory=list)
    raw: str = ""


@dataclass
class SessionInfo:
    user: str
    host: str
    remote_user: str
    has_sudo: bool


@dataclass
class CellularStatus:
    is_active: bool
    is_enabled: bool
    has_modem: bool
    modem_devices: list[str] = field(default_factory=list)


@dataclass
class HaUser:
    """Usuario de Home Assistant (login en :8123)."""

    user_id: str
    username: str
    name: str
    is_owner: bool = False
    is_active: bool = True
    is_admin: bool = False
    incomplete: bool = False  # sin id o solo en auth_provider
    in_people: bool = False  # tiene persona vinculada en .storage/person


@dataclass
class HaUsersStatus:
    """Estado de usuarios HA detectados en el controlador."""

    container_name: str = ""
    version: str = ""
    config_path: str = ""
    users: list[HaUser] = field(default_factory=list)
    error: str = ""


@dataclass
class MqttDiagnosticStatus:
    """Diagnóstico MQTT Z-Wave JS UI (runbook Horus)."""

    store_path: str = ""
    service_name: str = "zwave-ui.service"
    settings_found: bool = False
    mqtt_disabled: Optional[bool] = None  # True = MQTT deshabilitado en config
    mqtt_host: str = ""
    mqtt_port: int = 0
    has_mqtt_log_errors: bool = False
    mqtt_log_sample: list[str] = field(default_factory=list)
    zwave_ui_process_running: bool = False
    zwave_ui_service_active: bool = False
    port_3000_open: bool = False
    port_8091_open: bool = False
    port_1883_open: bool = False
    broker_probe: str = ""  # succeeded | refused | unknown
    mosquitto_running: bool = False
    ha_container_found: bool = False
    ha_zwave_ws_url: str = ""
    ha_mqtt_integration: str = ""
    recommended_action: str = "review_manual"
    action_detail: str = ""


@dataclass
class CloudflareStatus:
    """Estado de cloudflared en el controlador."""

    installed: bool
    version: str = ""
    running_tunnels: list[str] = field(default_factory=list)
    error: str = ""
    ha_proxy_ok: bool = False
    ha_proxy_detail: str = ""
    ha_hostname: str = ""
    zwave_hostname: str = ""
    zwave_ingress_ok: bool = False
    zwave_ingress_detail: str = ""


@dataclass
class PluginServiceStatus:
    """Estado del custom component plugin_service en el controlador."""

    parent_dir: str = REMOTE_CUSTOM_COMPONENTS
    plugin_dir: str = f"{REMOTE_CUSTOM_COMPONENTS}/plugin_service"
    parent_exists: bool = False
    plugin_exists: bool = False
    found_names: list[str] = field(default_factory=list)
    components: list[str] = field(default_factory=list)
    plugin_entries: list[str] = field(default_factory=list)
    manifest_domain: str = ""
    aws_credentials_path: str = REMOTE_PLUGIN_AWS_CREDENTIALS
    aws_credentials_exists: bool = False
    error: str = ""


@dataclass
class HaConfigurationStatus:
    """Estado HTTP de HA: YAML legado + .storage/http (trusted_proxies)."""

    path: str = REMOTE_CONFIGURATION_YAML
    exists: bool = False
    is_empty: bool = True
    has_http_block: bool = False
    has_use_x_forwarded_for: bool = False
    has_trusted_proxy_ipv4: bool = False
    has_trusted_proxy_ipv6: bool = False
    has_all_cors_origins: bool = False
    missing_cors_origins: list[str] = field(default_factory=list)
    has_use_x_frame_options: bool = False
    http_ok: bool = False
    content_preview: str = ""
    error: str = ""
    ha_version: str = ""
    config_dir: str = ""
    storage_path: str = ""
    storage_exists: bool = False
    storage_use_x_forwarded_for: bool = False
    storage_has_proxy_ipv4: bool = False
    storage_has_proxy_ipv6: bool = False
    storage_pending: bool = False
    storage_yaml_migration_done: bool = False
    storage_proxy_ok: bool = False
    uses_storage_http: bool = False
    proxy_ok: bool = False
    discovery_enabled: bool = True
    discovery_detail: str = ""
    # Integraciones core de default_config ausentes (history, logbook, energy…)
    core_missing: list[str] = field(default_factory=list)
    # Includes automation/script/scene (timeout UI si faltan)
    has_automation_include: bool = False
    has_script_include: bool = False
    has_scene_include: bool = False
    automations_file_exists: bool = False
    scripts_file_exists: bool = False
    scenes_file_exists: bool = False
    yaml_includes_ok: bool = False
    yaml_issues: list[str] = field(default_factory=list)


@dataclass
class BackupEntry:
    """Carpeta de backup detectada en el controlador."""

    path: str
    kind: str  # ha | zwave | other
    size: str = ""
    size_bytes: int = 0
    date_label: str = ""


@dataclass
class MaintenanceStatus:
    """Estado de limpieza y optimización del controlador."""
    apt_cache_size: str = ""
    npm_cache_size: str = ""
    journal_size: str = ""
    nested_config_detected: bool = False
    old_archives: list[str] = field(default_factory=list)
    ha_db_size_mb: float = 0.0
    ha_db_alert: bool = False
    custom_components: list[str] = field(default_factory=list)
    last_cleanup_summary: str = ""
    error: str = ""

@dataclass
class SystemHealthStatus:
    """Disco, memoria y unidades systemd fallidas."""

    disk: str = ""
    memory: str = ""
    uptime: str = ""
    failed_units: str = ""
    has_failed: bool = False
    error: str = ""


@dataclass
class BackupManagerStatus:
    """Estado de disco y backups del controlador."""

    root_free: str = ""
    root_used_pct: str = ""
    root_avail_bytes: int = 0
    docker_summary: str = ""
    backups: list[BackupEntry] = field(default_factory=list)
    ha_config_path: str = ""
    zwave_store_path: str = ""
    low_space: bool = False
    error: str = ""


@dataclass
class HorusArchive:
    """Backup ligero .tar.gz (estándar HORUS), remoto o local."""

    path: str
    name: str
    device_id: str = ""
    stamp: str = ""  # YYYYmmdd_HHMM
    size_bytes: int = 0
    sha256: str = ""
    location: str = "remote"  # remote | local
    legacy: bool = False  # formato guía manual (home/cat/...) sin manifest

    @property
    def size_human(self) -> str:
        n = float(self.size_bytes)
        for unit in ("B", "KB", "MB", "GB"):
            if n < 1024 or unit == "GB":
                return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
            n /= 1024.0
        return f"{n:.1f} GB"


@dataclass
class HorusArchiveInfo:
    """Contenido validado de un .tar.gz local antes de restaurar."""

    path: str
    name: str
    legacy: bool = False
    device_id: str = ""
    hostname: str = ""
    created: str = ""
    ha_version: str = ""
    src_config: str = ""  # ruta relativa dentro del tar ("" = no incluido)
    src_store: str = ""
    nvm_member: str = ""
    total_bytes: int = 0
    sha256: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass
class HorusSnapshot:
    """Carpeta apartada por un restore/reset (permite revertir)."""

    path: str
    kind: str  # ha | zwave
    reason: str  # pre_restore | pre_reset
    stamp: str
    target: str  # carpeta original a la que pertenece


@dataclass
class HorusBackupStatus:
    """Preflight del backup remoto estándar HORUS."""

    device_id: str = ""
    hostname: str = ""
    ha_container: str = ""
    ha_running: bool = False
    ha_version: str = ""
    zwave_service: str = ""
    zwave_active: bool = False
    config_path: str = ""
    store_path: str = ""
    config_exists: bool = False
    store_exists: bool = False
    estimated_bytes: int = 0
    free_bytes: int = 0
    enough_space: bool = True
    nvm_latest: str = ""
    nvm_age_days: float = -1.0
    remote_archives: list[HorusArchive] = field(default_factory=list)
    snapshots: list[HorusSnapshot] = field(default_factory=list)
    error: str = ""


@dataclass
class HorusJobResult:
    """Resultado de un trabajo remoto desacoplado (backup/restore/reset)."""

    ok: bool
    status: str = ""  # OK | FAIL | TIMEOUT
    detail: str = ""
    archive_path: str = ""
    sha256: str = ""
    size_bytes: int = 0
    downtime_s: int = 0
    log_tail: str = ""


@dataclass
class HaUpdateProfile:
    """Par HA + Z-Wave JS UI a instalar (validado en campo o 'última' sin validar)."""

    id: str
    ha: str
    zwave_js_ui: str
    label: str = ""
    validated: str = ""
    notes: str = ""
    recommended: bool = False
    source: str = "builtin"  # builtin | local | latest

    @property
    def is_validated(self) -> bool:
        return self.source != "latest"

    @property
    def title(self) -> str:
        return self.label or f"HA {self.ha} + Z-Wave JS UI {self.zwave_js_ui}"


@dataclass
class HaUpdateStatus:
    """Estado del controlador antes/después de actualizar HA y Z-Wave JS UI."""

    compose_file: str = ""
    compose_cmd: str = ""
    compose_image: str = ""
    ha_container: str = ""
    ha_image_id: str = ""
    ha_image_mb: int = 0
    ha_version: str = ""
    arch: str = ""
    zwave_version: str = ""
    zwave_active: bool = False
    zwave_exec: str = ""
    zwave_global: bool = True
    node_version: str = ""
    free_mb: int = 0
    used_pct: int = 0
    db_mb: int = 0

    @property
    def free_after_rm_mb(self) -> int:
        return self.free_mb + self.ha_image_mb


@dataclass
class HaUpdatePlan:
    """Resultado de la verificación previa de un perfil contra el controlador."""

    profile: HaUpdateProfile
    status: HaUpdateStatus
    new_image: str = ""
    new_compose: str = ""
    zwave_node_req: str = ""
    update_ha: bool = True
    update_zwave: bool = True
    is_downgrade: bool = False
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.blockers

    @property
    def nothing_to_do(self) -> bool:
        return not self.update_ha and not self.update_zwave


@dataclass
class HaIntegrationStatus:
    """Estado de un custom component en /config/custom_components."""

    domain: str
    parent_dir: str = REMOTE_CUSTOM_COMPONENTS
    component_dir: str = ""
    parent_exists: bool = False
    component_exists: bool = False
    components: list[str] = field(default_factory=list)
    entries: list[str] = field(default_factory=list)
    manifest_domain: str = ""
    manifest_version: str = ""
    error: str = ""


@dataclass
class HacsStatus:
    """Estado de HACS (custom_components/hacs) y compatibilidad con la versión de HA."""

    integration: HaIntegrationStatus
    ha_version: str = ""
    min_ha_version: str = ""
    ha_compatible: Optional[bool] = None  # None = versión no detectada
    entry_configured: bool = False


@dataclass
class NexxoLedManagerStatus:
    """Estado del Nexxo LED Manager (instalación desde GitHub)."""

    installed: bool = False
    version: str = ""
    error: str = ""


@dataclass
class AdminNetworkHostStatus:
    """Estado del servicio host admin_network (systemd + API :8765)."""

    install_dir: str = "/opt/admin_network"
    env_file: str = "/etc/admin_network.env"
    service_name: str = "admin_network"
    dir_exists: bool = False
    env_exists: bool = False
    service_active: bool = False
    service_enabled: bool = False
    health_ok: bool = False
    health_detail: str = ""
    api_key: str = ""
    port: int = 8765
    wifi_watchdog_active: bool = False
    wifi_watchdog_enabled: bool = False
    error: str = ""


@dataclass
class HotspotStatus:
    """Zona Wi-Fi de rescate nexxo-hotspot (perfil NM + timer systemd en el Debian)."""

    expected_ssid: str = ""
    ssid: str = ""
    interface: str = ""
    profile_exists: bool = False
    script_exists: bool = False
    timer_enabled: bool = False
    timer_active: bool = False
    hotspot_active: bool = False
    forced: bool = False
    clients: int = 0
    port_conflicts: list[str] = field(default_factory=list)
    dns_disabled: bool = False
    address: str = "10.42.0.1"
    recent_log: str = ""
    error: str = ""

    @property
    def installed(self) -> bool:
        return self.profile_exists and self.script_exists and self.timer_enabled


@dataclass
class WifiDiagnoseStatus:
    """Diagnóstico WiFi remoto (nmcli / rfkill / unavailable)."""

    radio: str = ""
    radio_enabled: bool = False
    devices_raw: str = ""
    unavailable: list[str] = field(default_factory=list)
    healthy: bool = False
    detail: str = ""
    error: str = ""


@dataclass
class AdminNetworkInstallStatus:
    """Estado combinado: servicio host + integración HA."""

    ha: HaIntegrationStatus
    host: AdminNetworkHostStatus
    ha_entry_configured: bool = False
    ha_entry_detail: str = ""


@dataclass
class DebianRepairStatus:
    """Diagnóstico APT/venv en BND Debian 11 (bullseye)."""

    is_debian11: bool = False
    os_id: str = ""
    version_id: str = ""
    version_codename: str = ""
    arch: str = ""
    python_version: str = ""
    python39_version: str = ""
    venv_works: bool = False
    has_archive_mirror: bool = False
    has_security_mirror: bool = False
    sources_preview: str = ""
    needs_repair: bool = False
    detail: str = ""
    error: str = ""


@dataclass
class ClockStatus:
    """Hora del controlador frente a la del PC, NTP y zona horaria."""

    remote_epoch: int = 0
    local_epoch: int = 0
    drift_s: int = 0
    remote_time: str = ""
    pc_time: str = ""
    timezone: str = ""
    ntp_enabled: str = ""
    ntp_synced: str = ""
    sync_service: str = ""
    has_rtc: bool = False
    rtc_time: str = ""
    needs_fix: bool = False
    error: str = ""


@dataclass
class ZwavePanelStatus:
    """Estado del panel lateral Z-Wave JS UI (www + panel_custom)."""

    config_dir: str = ""
    js_path: str = ""
    yaml_path: str = ""
    js_exists: bool = False
    yaml_exists: bool = False
    yaml_ok: bool = False
    has_iframe_zwave: bool = False
    proxy_yaml_ok: bool = False
    proxy_installed: bool = False
    proxy_path: str = ""
    installed: bool = False
    error: str = ""


@dataclass
class LovelaceCardStatus:
    """Estado de una tarjeta Lovelace instalada sin HACS (www + lovelace_resources)."""

    name: str = ""
    repo: str = ""
    config_dir: str = ""
    js_path: str = ""
    resources_path: str = ""
    js_exists: bool = False
    resource_registered: bool = False
    resource_url: str = ""
    version: str = ""
    storage_dir_exists: bool = False
    hacs_copy: bool = False
    yaml_resource_mode: bool = False
    error: str = ""

    @property
    def installed(self) -> bool:
        return self.js_exists and self.resource_registered


@dataclass
class HaThemeStatus:
    """Estado del tema Horus (colores del historial) en /config/themes."""

    config_dir: str = ""
    themes_dir: str = ""
    theme_path: str = ""
    yaml_path: str = ""
    storage_path: str = ""
    themes_dir_exists: bool = False
    theme_exists: bool = False
    theme_up_to_date: bool = False
    colors: dict[str, str] = field(default_factory=dict)
    yaml_exists: bool = False
    frontend_themes_ok: bool = False
    frontend_themes_conflict: bool = False
    frontend_themes_detail: str = ""
    default_theme: str = ""
    default_dark_theme: str = ""
    default_theme_set: bool = False
    error: str = ""

    @property
    def installed(self) -> bool:
        return self.theme_up_to_date and self.frontend_themes_ok and self.default_theme_set


@dataclass
class HaRecorderStatus:
    """Retención del historial (integración recorder) y tamaño de la base de datos."""

    yaml_path: str = ""
    db_path: str = ""
    purge_keep_days: int = 10
    keep_days_explicit: bool = False
    auto_purge: bool = True
    custom_db_url: bool = False
    db_mb: int = -1
    free_mb: int = -1
    error: str = ""


@dataclass
class CameraVideoStatus:
    """Retención de videos de cámaras (shell_command) y tamaño de /media."""

    yaml_path: str = ""
    media_dir: str = "/media"
    media_host_dir: str = ""
    media_exists: bool = True
    command_present: bool = False
    keep_minutes: int = 0
    automation_present: bool = False
    total_mb: int = -1
    video_count: int = -1
    expired_count: int = -1
    expired_mb: int = -1
    free_mb: int = -1
    error: str = ""
    stats_error: str = ""

    @property
    def keep_days(self) -> float:
        return self.keep_minutes / 1440


@dataclass
class SelfHealStatus:
    """Diagnóstico HA / Z-Wave para autoreparación segura."""

    ha_container: str = ""
    ha_running: bool = False
    ha_port_8123_ok: bool = False
    ha_cpu_percent: float = -1.0
    ha_cpu_high: bool = False
    disk_free_pct: float = -1.0
    disk_low: bool = False
    log_discovery_keys_error: bool = False
    log_db_corrupt: bool = False
    log_zwave_ws_error: bool = False
    log_sample: list[str] = field(default_factory=list)
    zwave_service_name: str = ""
    zwave_service_active: bool = False
    zwave_process_running: bool = False
    port_3000_open: bool = False
    ha_zwave_ws_url: str = ""
    zwave_ws_url_ok: bool = False
    severity: str = "ok"  # ok | s0 | s1 | s2 | s3 | s4
    recommended_action: str = "none"
    action_detail: str = ""
    error: str = ""


@dataclass
class HealthCheckItem:
    """Fila del semáforo de estado."""

    key: str
    label: str
    level: str = "ok"  # ok | warn | fail | unknown
    detail: str = ""


@dataclass
class HealthCheckStatus:
    """Semáforo rápido tras conectar (HA, Z-Wave, disco, reloj, túnel, systemd)."""

    items: list[HealthCheckItem] = field(default_factory=list)
    checked_at: str = ""
    error: str = ""

    @property
    def overall(self) -> str:
        levels = {i.level for i in self.items}
        if self.error or "fail" in levels:
            return "fail"
        if levels & {"warn", "unknown"}:
            return "warn"
        return "ok"


@dataclass
class NetworkTestItem:
    """Resultado de una prueba de red ejecutada desde el controlador."""

    group: str
    label: str
    level: str = "ok"  # ok | warn | fail | info
    detail: str = ""


@dataclass
class NetworkTestReport:
    items: list[NetworkTestItem] = field(default_factory=list)
    error: str = ""


@dataclass
class LogSource:
    """Origen de log remoto. Los comandos usan __N__ como cantidad de líneas."""

    key: str
    label: str
    tail_cmd: str = ""
    follow_cmd: str = ""
    level_in_text: bool = True  # False: el comando ya filtra por prioridad
    available: bool = True
    detail: str = ""

    def tail_command(self, lines: int) -> str:
        return self.tail_cmd.replace("__N__", str(int(lines)))

    def follow_command(self, lines: int = 50) -> str:
        return self.follow_cmd.replace("__N__", str(int(lines)))


@dataclass
class SupportReportResult:
    zip_path: str
    html_path: str
    warnings: list[str] = field(default_factory=list)
