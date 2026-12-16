"""
Fachada principal de la API — Gestor Nexxo 800.

Uso programático:
    api = HasControllerAPI()
    api.connect("root", "10.0.5.111", "password")
    # Remoto Cloudflare:
    # api.connect("root", "ssh-xx00", "password", use_cloudflare=True)
    status = api.network.get_status()
    api.disconnect()
"""

from __future__ import annotations

import shlex
from typing import Callable, Optional

from backup_manager import BackupManager, MaintenanceManager
from cellular_manager import CellularManager
from cloudflare_manager import CloudflareManager
from exceptions import SSHCommandError
from ha_config_manager import HaConfigManager
from ha_theme_manager import HaThemeManager
from ha_update_manager import HaUpdateManager
from ha_users_manager import HaUsersManager
from hacs_manager import HacsManager
from hostname_manager import HostnameManager
from lovelace_card_manager import CAMERA_GALLERY, LovelaceCardManager
from hotspot_manager import HotspotManager
from mqtt_manager import MqttManager
from plugin_service_manager import PluginServiceManager
from ha_integration_manager import HaIntegrationManager
from admin_network_host_manager import AdminNetworkHostManager
from clock_manager import ClockManager
from debian_repair_manager import DebianRepairManager
from nexxo_led_manager import NexxoLedManager
from remote_backup_manager import RemoteBackupManager
from self_heal_manager import SelfHealManager
from ssh_access_manager import SshAccessManager, SshKeyStatus, test_ssh_key_login
from support_manager import SupportManager
from zwave_panel_manager import ZwavePanelManager
from models import (
    BackupEntry,
    BackupManagerStatus,
    CameraVideoStatus,
    CellularStatus,
    ClockStatus,
    SystemHealthStatus,
    HaConfigurationStatus,
    HaRecorderStatus,
    HaThemeStatus,
    HaUpdatePlan,
    HaUpdateProfile,
    HaUpdateStatus,
    HacsStatus,
    HaUser,
    HaUsersStatus,
    HostnameInfo,
    HotspotStatus,
    HorusArchive,
    HorusArchiveInfo,
    HorusBackupStatus,
    HorusJobResult,
    LovelaceCardStatus,
    MaintenanceStatus,
    MqttDiagnosticStatus,
    NetworkStatus,
    PluginServiceStatus,
    SessionInfo,
    AdminNetworkInstallStatus,
    DebianRepairStatus,
    HaIntegrationStatus,
    NexxoLedManagerStatus,
    SelfHealStatus,
    WifiDiagnoseStatus,
    ZwavePanelStatus,
    ZeroTierStatus,
    CloudflareStatus,
    HealthCheckStatus,
    LogSource,
    NetworkTestItem,
    NetworkTestReport,
    SupportReportResult,
)
from network_manager import NetworkManager
from ssh_client import SSHClient
from zerotier_check import ZeroTierCheck


class HasControllerAPI:
    """API unificada para administración de red del controlador HAS."""

    def __init__(self, timeout: int = 15):
        self.ssh = SSHClient(timeout=timeout)
        self.network = NetworkManager(self.ssh)
        self.hotspot = HotspotManager(self.ssh, self.network)
        self.hostname = HostnameManager(self.ssh)
        self.zerotier = ZeroTierCheck(self.ssh)
        self.cellular = CellularManager(self.ssh)
        self.mqtt = MqttManager(self.ssh)
        self.ha_users = HaUsersManager(self.ssh)
        self.plugin_service = PluginServiceManager(self.ssh)
        self.admin_network_ha = HaIntegrationManager(self.ssh, "admin_network")
        self.helper_manager = HaIntegrationManager(self.ssh, "helper_manager")
        self.blueprint_manager = HaIntegrationManager(self.ssh, "blueprint_manager")
        self.zwave_panel = ZwavePanelManager(self.ssh)
        self.admin_network_host = AdminNetworkHostManager(self.ssh)
        self.nexxo_led = NexxoLedManager(self.ssh)
        self.debian_repair = DebianRepairManager(self.ssh)
        self.clock = ClockManager(self.ssh)
        self.ha_config = HaConfigManager(self.ssh)
        self.ha_theme = HaThemeManager(self.ssh, self.ha_config)
        self.hacs = HacsManager(self.ssh, self.ha_config)
        self.camera_gallery = LovelaceCardManager(self.ssh, self.ha_config, CAMERA_GALLERY)
        self.self_heal = SelfHealManager(self.ssh, self.ha_config)
        self.cloudflare = CloudflareManager(self.ssh)
        self.backups = BackupManager(self.ssh)
        self.horus_backup = RemoteBackupManager(self.ssh, self.ha_config, self.self_heal)
        self.maintenance = MaintenanceManager(self.ssh)
        self.ha_update = HaUpdateManager(self.ssh, self.maintenance, self.horus_backup)
        self.support = SupportManager(self.ssh, self.ha_config, self.self_heal)
        self.ssh_access = SshAccessManager(self.ssh)
        self._session: Optional[SessionInfo] = None

    @property
    def connected(self) -> bool:
        return self.ssh.is_connected

    @property
    def session(self) -> Optional[SessionInfo]:
        return self._session

    def connect(
        self,
        user: str,
        host: str,
        password: str = "",
        port: int = 22,
        use_cloudflare: bool = False,
        key_path: Optional[str] = None,
        key_passphrase: Optional[str] = None,
    ) -> SessionInfo:
        self._session = self.ssh.connect(
            user,
            host,
            password,
            port=port,
            use_cloudflare=use_cloudflare,
            key_path=key_path,
            key_passphrase=key_passphrase,
        )
        return self._session

    def disconnect(self) -> None:
        self.ssh.disconnect()
        self._session = None

    def get_ssh_key_status(
        self,
        *,
        target_user: str = "",
        pub_path: str = "",
        private_hint: str = "",
    ) -> SshKeyStatus:
        return self.ssh_access.get_status(
            target_user=target_user,
            pub_path=pub_path,
            private_hint=private_hint,
        )

    def install_ssh_pubkey(self, pub_path: str, *, target_user: str = "") -> str:
        return self.ssh_access.install_pubkey(pub_path, target_user=target_user)

    def test_ssh_key_login(
        self,
        *,
        user: str,
        host: str,
        key_path: str,
        use_cloudflare: bool = False,
        key_passphrase: Optional[str] = None,
    ) -> str:
        """Prueba login con llave en sesión aparte (no cierra la sesión actual)."""
        return test_ssh_key_login(
            user=user,
            host=host,
            key_path=key_path,
            use_cloudflare=use_cloudflare,
            key_passphrase=key_passphrase,
            timeout=self.ssh._timeout,
        )

    def get_network_summary(self) -> NetworkStatus:
        return self.network.get_status()

    def get_hostname(self) -> HostnameInfo:
        return self.hostname.get()

    def set_hostname(self, name: str) -> str:
        return self.hostname.set(name)

    def get_ha_users_status(self) -> HaUsersStatus:
        return self.ha_users.get_status()

    def list_ha_users(self) -> list[HaUser]:
        return self.ha_users.list_users()

    def change_ha_user_password(self, username: str, new_password: str) -> str:
        return self.ha_users.change_password(username, new_password)

    def update_ha_user(
        self,
        username: str,
        *,
        new_name: str | None = None,
        is_admin: bool | None = None,
    ) -> str:
        return self.ha_users.update_user(
            username, new_name=new_name, is_admin=is_admin
        )

    def delete_ha_user(self, username: str) -> str:
        return self.ha_users.delete_user(username)

    def set_ha_user_owner(self, username: str) -> str:
        return self.ha_users.set_owner(username)

    def set_ha_user_people_visibility(self, username: str, visible: bool) -> str:
        return self.ha_users.set_people_visibility(username, visible)

    def add_ha_user(self, username: str, password: str, is_admin: bool = False) -> str:
        return self.ha_users.add_user(username, password, is_admin=is_admin)

    def check_zerotier(self) -> ZeroTierStatus:
        return self.zerotier.status()

    def install_zerotier(self) -> str:
        return self.zerotier.install()

    def join_zerotier_network(self, network_id: str) -> str:
        return self.zerotier.join(network_id)

    def get_cellular_status(self) -> CellularStatus:
        return self.cellular.get_status()

    def take_down_cellular_service(self) -> str:
        return self.cellular.take_down_service()

    def bring_up_cellular_service(self) -> str:
        return self.cellular.bring_up_service()

    def leave_zerotier_network(self, network_id: str) -> str:
        return self.zerotier.leave(network_id)

    def get_system_health(self) -> SystemHealthStatus:
        return self.ssh.get_system_health()

    def get_mqtt_diagnostic(self) -> MqttDiagnosticStatus:
        return self.mqtt.diagnose()

    def get_plugin_service_status(self) -> PluginServiceStatus:
        return self.plugin_service.get_status()

    def remove_plugin_service(self) -> str:
        return self.plugin_service.remove()

    def install_plugin_service(self, local_path: str, replace: bool = True) -> str:
        return self.plugin_service.install(local_path, replace=replace)

    def install_plugin_service_from_github(
        self,
        ref: str = "main",
        token: str | None = None,
        replace: bool = True,
    ) -> str:
        return self.plugin_service.install_from_github(
            ref=ref, token=token, replace=replace
        )

    def ensure_plugin_aws_credentials(
        self,
        local_path: str | None = None,
        replace: bool = False,
    ) -> str:
        return self.plugin_service.ensure_aws_credentials(
            local_path=local_path, replace=replace
        )

    def get_admin_network_status(self) -> AdminNetworkInstallStatus:
        host = self.admin_network_host.get_status()
        ha = self.admin_network_ha.get_status()
        entry_ok = False
        entry_detail = ""
        try:
            entry_ok, entry_detail = self.ha_config.get_admin_network_entry_status(
                host="127.0.0.1", port=host.port or 8765
            )
        except Exception as exc:
            entry_detail = f"No se pudo leer config entry: {exc}"
        return AdminNetworkInstallStatus(
            ha=ha,
            host=host,
            ha_entry_configured=entry_ok,
            ha_entry_detail=entry_detail,
        )

    def install_admin_network(self, local_path: str, replace: bool = True) -> str:
        host_msg = self.admin_network_host.install(local_path)
        ha_msg = self.admin_network_ha.install(local_path, replace=replace)
        try:
            entry_msg = self._configure_admin_network_ha_entry()
        except SSHCommandError as exc:
            entry_msg = (
                f"Host e integración OK, pero no se auto-configuró en HA: {exc}. "
                "Use la opción «Configurar integración en HA»."
            )
        return f"{host_msg}\n{ha_msg}\n{entry_msg}"

    def install_admin_network_host(self, local_path: str) -> str:
        return self.admin_network_host.install(local_path)

    def install_admin_network_ha(self, local_path: str, replace: bool = True) -> str:
        ha_msg = self.admin_network_ha.install(local_path, replace=replace)
        try:
            entry_msg = self._configure_admin_network_ha_entry()
            return f"{ha_msg}\n{entry_msg}"
        except SSHCommandError as exc:
            return (
                f"{ha_msg}\n"
                f"Integración subida, pero no se auto-configuró en HA: {exc}. "
                "Use 'Mostrar API key' y añada la integración manualmente."
            )

    def remove_admin_network_ha(self) -> str:
        msgs: list[str] = []
        try:
            msgs.append(self.ha_config.remove_admin_network_entry())
        except SSHCommandError as exc:
            msgs.append(f"Config entry: {exc}")
        msgs.append(self.admin_network_ha.remove())
        return " ".join(msgs)

    def remove_admin_network_host(self, wipe_env: bool = False) -> str:
        return self.admin_network_host.remove(wipe_env=wipe_env)

    def get_nexxo_led_status(self) -> NexxoLedManagerStatus:
        return self.nexxo_led.get_status()

    def install_nexxo_led(self) -> str:
        return self.nexxo_led.install_or_update()

    def get_admin_network_api_key(self) -> str:
        return self.admin_network_host.read_api_key()

    def configure_admin_network_ha_entry(self, force: bool = False) -> str:
        """Inyecta host/port/api_key en core.config_entries (sin reinstalar archivos)."""
        return self._configure_admin_network_ha_entry(force=force)

    def repair_ha_config_entries(self) -> str:
        """Repara KeyError discovery_keys en core.config_entries (sin borrar integraciones)."""
        return self.ha_config.repair_config_entries_schema()

    def get_self_heal_status(self) -> SelfHealStatus:
        return self.self_heal.diagnose()

    def run_self_heal(self) -> str:
        """Aplica la reparación mínima recomendada por el diagnóstico HA/Z-Wave."""
        return self.self_heal.run_auto_repair()

    def fix_zwave_ws_url(self, restart: bool = True) -> str:
        return self.self_heal.fix_zwave_ws_url(restart=restart)

    def restart_zwave_service(self) -> str:
        return self.self_heal.restart_zwave_service()

    def clean_ha_db_wal(self, restart: bool = True) -> str:
        return self.self_heal.clean_db_wal_shm(restart=restart)

    def _configure_admin_network_ha_entry(self, force: bool = False) -> str:
        status = self.admin_network_host.get_status()
        api_key = status.api_key or self.admin_network_host.read_api_key()
        return self.ha_config.ensure_admin_network_entry(
            api_key=api_key,
            host="127.0.0.1",
            port=status.port or 8765,
            force=force,
        )

    def diagnose_wifi(self) -> WifiDiagnoseStatus:
        return self.network.diagnose_wifi()

    def repair_wifi(self, force_nm_restart: bool = True) -> str:
        return self.network.repair_wifi(force_nm_restart=force_nm_restart)

    def get_hotspot_status(self) -> HotspotStatus:
        return self.hotspot.get_status()

    def install_hotspot(self, password: str, wifi_device: str | None = None) -> str:
        return self.hotspot.install(password, wifi_device=wifi_device)

    def start_hotspot(self) -> str:
        return self.hotspot.start()

    def stop_hotspot(self) -> str:
        return self.hotspot.stop()

    def remove_hotspot(self) -> str:
        return self.hotspot.remove()

    def get_hotspot_password(self) -> str:
        return self.hotspot.get_password()

    def get_debian_repair_status(self) -> DebianRepairStatus:
        return self.debian_repair.get_status()

    def run_debian_repair_step(self, step: int) -> str:
        return self.debian_repair.run_step(step)

    def run_debian_repair_full(self) -> str:
        return self.debian_repair.run_full_repair()

    def get_clock_status(self) -> ClockStatus:
        return self.clock.get_status()

    def sync_clock_ntp(self) -> tuple[bool, str]:
        return self.clock.sync_ntp()

    def set_clock_from_pc(self) -> str:
        return self.clock.set_from_pc()

    def auto_fix_clock(self) -> str:
        return self.clock.auto_fix()

    def set_timezone(self, tz: str) -> str:
        return self.clock.set_timezone(tz)

    def get_helper_manager_status(self) -> HaIntegrationStatus:
        return self.helper_manager.get_status()

    def install_helper_manager(self, local_path: str, replace: bool = True) -> str:
        return self.helper_manager.install(local_path, replace=replace)

    def remove_helper_manager(self) -> str:
        return self.helper_manager.remove()

    def helper_manager_has_path_traversal_patch(self) -> tuple[bool, str]:
        """True si views.py remoto define _horus_safe_path (parche path-traversal)."""
        status = self.helper_manager.get_status()
        if not status.component_exists:
            return False, "helper_manager no está instalado en custom_components/"
        views = f"{status.component_dir}/views.py"
        check = self.ssh.run(
            f"test -f {shlex.quote(views)} && grep -q '_horus_safe_path' "
            f"{shlex.quote(views)} && echo PATCHED || echo MISSING"
        )
        out = (check.stdout or "").strip()
        if "PATCHED" in out:
            return True, f"Parche path-traversal OK ({views})"
        if "MISSING" in out:
            return False, f"Sin _horus_safe_path en {views} (vulnerable a path traversal)"
        return False, f"No se pudo verificar {views}: {check.stderr or check.stdout or 'error'}"

    def get_blueprint_manager_status(self) -> HaIntegrationStatus:
        return self.blueprint_manager.get_status()

    def install_blueprint_manager(self, local_path: str, replace: bool = True) -> str:
        return self.blueprint_manager.install(local_path, replace=replace)

    def remove_blueprint_manager(self) -> str:
        return self.blueprint_manager.remove()

    def get_hacs_status(self) -> HacsStatus:
        return self.hacs.get_status()

    def install_hacs_from_github(self, replace: bool = True) -> str:
        return self.hacs.install_from_github(replace=replace)

    def install_hacs_from_local(self, local_path: str, replace: bool = True) -> str:
        return self.hacs.install_from_local(local_path, replace=replace)

    def remove_hacs(self) -> str:
        return self.hacs.remove()

    def get_camera_gallery_status(self) -> LovelaceCardStatus:
        return self.camera_gallery.get_status()

    def install_camera_gallery_from_github(self, restart: bool = True) -> str:
        return self.camera_gallery.install_from_github(restart=restart)

    def install_camera_gallery_from_local(self, local_path: str, restart: bool = True) -> str:
        return self.camera_gallery.install_from_local(local_path, restart=restart)

    def remove_camera_gallery(self, restart: bool = True) -> str:
        return self.camera_gallery.remove(restart=restart)

    def get_zwave_panel_status(self) -> ZwavePanelStatus:
        return self.zwave_panel.get_status()

    def install_zwave_panel(self, local_js: str, restart: bool = False) -> str:
        return self.zwave_panel.install(local_js, restart=restart)

    def remove_zwave_panel(self) -> str:
        return self.zwave_panel.remove()

    def get_ha_configuration_status(self) -> HaConfigurationStatus:
        return self.ha_config.get_status()

    def ensure_ha_http_config(self, force: bool = False) -> str:
        return self.ha_config.ensure_http_config(force=force)

    def ensure_ha_trusted_proxies(self, restart: bool = True, force: bool = False) -> str:
        return self.ha_config.ensure_trusted_proxies(restart=restart, force=force)

    def set_ha_discovery(self, enabled: bool, restart: bool = True) -> str:
        return self.ha_config.set_discovery(enabled=enabled, restart=restart)

    def restore_ha_core_integrations(self, restart: bool = True) -> str:
        return self.ha_config.restore_core_integrations(restart=restart)

    def restart_ha(self) -> str:
        return self.ha_config.restart_ha()

    def get_ha_configuration_yaml(self) -> tuple[str, str]:
        """Devuelve (path, contenido) de configuration.yaml."""
        return self.ha_config.get_full_configuration_yaml()

    def get_ha_automations_yaml(self) -> tuple[str, str]:
        """Devuelve (path, contenido) de automations.yaml."""
        return self.ha_config.get_automations_yaml()

    def check_ha_config(self) -> str:
        """Ejecuta hass --script check_config en el contenedor."""
        return self.ha_config.check_ha_config()

    def get_ha_recorder_status(self) -> HaRecorderStatus:
        """Retención del historial (recorder) y tamaño de la base de datos de HA."""
        return self.ha_config.get_recorder_status()

    def set_ha_recorder_keep_days(self, days: int, restart: bool = False) -> str:
        """Fija purge_keep_days del recorder en configuration.yaml."""
        return self.ha_config.set_recorder_keep_days(days, restart=restart)

    def get_camera_video_status(self) -> CameraVideoStatus:
        """Retención de videos de cámaras y tamaño de /media."""
        return self.ha_config.get_camera_video_status()

    def list_camera_videos(self, limit: int = 50) -> list[dict]:
        """Lista los archivos .mp4 en /media con detalles (nombre, tamaño, fecha)."""
        return self.ha_config.list_camera_videos(limit=limit)

    def set_camera_video_keep(self, minutes: int, restart: bool = False) -> str:
        """Fija el -mmin de shell_command.limpiar_videos_antiguos en configuration.yaml."""
        return self.ha_config.set_camera_video_keep(minutes, restart=restart)

    def purge_camera_videos_now(self, minutes: int) -> str:
        """Borra ya los .mp4 de /media más antiguos que `minutes`."""
        return self.ha_config.purge_camera_videos_now(minutes)

    def ensure_camera_purge_automation(self) -> str:
        """Crea la automatización que ejecuta la purga de videos cada hora."""
        return self.ha_config.ensure_camera_purge_automation()

    def ensure_ha_yaml_includes(self, restart: bool = False) -> str:
        """Repara automation/script/scene includes y crea YAML vacíos si faltan."""
        return self.ha_config.ensure_yaml_includes(restart=restart)

    def delete_ha_yaml_file(self, filename: str, recreate_config: bool = False) -> str:
        """Elimina un YAML permitido de /config (con backup)."""
        return self.ha_config.delete_ha_yaml_file(
            filename, recreate_config=recreate_config
        )

    def get_ha_theme_status(self) -> HaThemeStatus:
        return self.ha_theme.get_status()

    def apply_ha_theme(self, set_default: bool = True) -> str:
        """Escribe el tema Horus (colores del historial) y lo fija por defecto."""
        return self.ha_theme.apply(set_default=set_default)

    def remove_ha_theme(self) -> str:
        return self.ha_theme.remove()

    def get_ha_theme_yaml(self) -> tuple[str, str]:
        """Devuelve (path, contenido) de themes/horus_theme.yaml."""
        return self.ha_theme.get_theme_yaml()

    def disable_mqtt_zwave(self) -> str:
        return self.mqtt.disable_mqtt()

    def restart_mqtt_zwave_service(self) -> str:
        return self.mqtt.restart_service()

    def get_top_snapshot(self) -> str:
        return self.ssh.get_top_snapshot()

    def run_process_monitor(self) -> None:
        """Abre htop interactivo o top si htop no está instalado."""
        check = self.ssh.run("command -v htop 2>/dev/null")
        cmd = "htop" if check.stdout.strip() else "top"
        self.ssh.run_interactive_tty(cmd)

    def get_system_info(self) -> str:
        return self.ssh.get_motd()

    def refresh_system_info(self) -> str:
        return self.ssh.refresh_motd()

    def get_cloudflare_status(self) -> CloudflareStatus:
        status = self.cloudflare.get_status()
        try:
            ha = self.ha_config.get_status()
            status.ha_proxy_ok = ha.proxy_ok
            if ha.uses_storage_http:
                if ha.storage_proxy_ok:
                    status.ha_proxy_detail = ".storage/http stable (trusted_proxies OK)"
                elif ha.storage_pending:
                    status.ha_proxy_detail = (
                        ".storage/http tiene pending: en 5 min HA puede revertir (error 400)"
                    )
                elif not ha.storage_exists:
                    status.ha_proxy_detail = (
                        "Falta .storage/http con trusted_proxies (error 400 al entrar por túnel)"
                    )
                else:
                    status.ha_proxy_detail = (
                        "Falta use_x_forwarded_for / trusted_proxies en stable"
                    )
            elif ha.proxy_ok:
                status.ha_proxy_detail = "configuration.yaml (HAS legado) con trusted_proxies"
            else:
                status.ha_proxy_detail = (
                    "HAS legado sin trusted_proxies en YAML (error 400 al entrar por túnel)"
                )
        except Exception as exc:
            status.ha_proxy_detail = f"No se pudo leer HTTP de HA: {exc}"
        return status

    def install_cloudflare(self) -> str:
        installed = self.cloudflare.install()
        try:
            proxies = self.ha_config.ensure_trusted_proxies(restart=True)
        except SSHCommandError as exc:
            return (
                f"{installed} Cloudflare quedó instalado, pero no se aplicaron "
                f"trusted_proxies (error 400 al entrar a HA): {exc}"
            )
        return f"{installed} {proxies}"

    def update_cloudflare(self) -> str:
        """Actualiza cloudflared en el controlador (apt) y reinicia el servicio."""
        return self.cloudflare.update()

    def remove_cloudflare(self) -> str:
        return self.cloudflare.remove()

    def ensure_cloudflare_zwave_ingress(self, restart: bool = True) -> str:
        """Rechaza crear zwave-<host>.rhorus.com. El panel usa /zwave-ui-proxy/."""
        return self.cloudflare.ensure_zwave_ui_ingress(restart=restart)

    def get_backup_status(self) -> BackupManagerStatus:
        return self.backups.get_status()

    def list_backups(self) -> list[BackupEntry]:
        return self.backups.list_backups()

    def backup_before_update(self) -> str:
        return self.backups.backup_all()

    def backup_ha_config(self) -> str:
        return self.backups.backup_ha_config()

    def backup_zwave_store(self) -> str:
        return self.backups.backup_zwave_store()

    def delete_backup(self, path: str) -> str:
        return self.backups.delete_backup(path)

    def cleanup_old_backups(self, keep: int = 2, kind: str = "all") -> str:
        return self.backups.cleanup_keep_recent(keep=keep, kind=kind)

    def docker_prune(self) -> str:
        return self.backups.docker_prune()

    def get_horus_backup_status(self) -> HorusBackupStatus:
        return self.horus_backup.get_status()

    def create_horus_backup(self, on_phase=None) -> HorusJobResult:
        return self.horus_backup.create_archive(on_phase=on_phase)

    def download_horus_backup(
        self, remote_path: str, expected_sha: str = "", progress=None
    ) -> tuple[str, str]:
        return self.horus_backup.download_archive(
            remote_path, expected_sha=expected_sha, progress=progress
        )

    def delete_remote_horus_backup(self, remote_path: str) -> str:
        return self.horus_backup.delete_remote_archive(remote_path)

    def prune_remote_horus_backups(self, keep: int = 1) -> list[str]:
        return self.horus_backup.prune_remote(keep=keep)

    def list_local_horus_backups(self) -> list[HorusArchive]:
        return self.horus_backup.list_local_archives()

    def prune_local_horus_backups(self, device_id: str, keep: int) -> list[str]:
        return self.horus_backup.prune_local(device_id, keep)

    def inspect_horus_backup(self, local_path: str) -> HorusArchiveInfo:
        return self.horus_backup.inspect_local_archive(local_path)

    def restore_horus_backup(
        self,
        info: HorusArchiveInfo,
        restore_ha: bool = True,
        restore_zwave: bool = True,
        keep_db: bool = True,
        progress=None,
        on_phase=None,
    ) -> HorusJobResult:
        return self.horus_backup.restore(
            info,
            restore_ha=restore_ha,
            restore_zwave=restore_zwave,
            keep_db=keep_db,
            progress=progress,
            on_phase=on_phase,
        )

    def factory_reset_horus(
        self, reset_ha: bool = True, reset_zwave: bool = True, on_phase=None
    ) -> HorusJobResult:
        return self.horus_backup.factory_reset(
            reset_ha=reset_ha, reset_zwave=reset_zwave, on_phase=on_phase
        )

    def revert_horus_snapshot(self, stamp: str, on_phase=None) -> HorusJobResult:
        return self.horus_backup.revert_snapshot(stamp, on_phase=on_phase)

    def delete_horus_snapshots(self, stamp: str) -> str:
        return self.horus_backup.delete_snapshots(stamp)

    def wait_services_healthy(
        self, need_ha: bool = True, need_zwave: bool = True, on_tick=None
    ) -> tuple[bool, bool]:
        return self.horus_backup.wait_healthy(
            need_ha=need_ha, need_zwave=need_zwave, on_tick=on_tick
        )

    def reboot_controller(self) -> str:
        return self.horus_backup.reboot()

    def ping(self, host: str = "8.8.8.8") -> str:
        return self.network.ping(host)

    def get_health_check(self) -> HealthCheckStatus:
        return self.support.health_check()

    def get_log_sources(self) -> list[LogSource]:
        return self.support.log_sources()

    def read_log(
        self, source: LogSource, lines: int = 200, min_level: str = "warn", text: str = ""
    ) -> list[tuple[str, str]]:
        return self.support.read_log(source, lines=lines, min_level=min_level, text=text)

    def follow_log(
        self,
        source: LogSource,
        min_level: str = "warn",
        text: str = "",
        should_stop: Optional[Callable[[], bool]] = None,
    ):
        return self.support.follow_log(source, min_level=min_level, text=text, should_stop=should_stop)

    def run_network_tests(self) -> NetworkTestReport:
        return self.support.run_network_tests()

    def traceroute(self, host: str = "8.8.8.8") -> str:
        return self.support.traceroute(host)

    def check_port(self, host: str, port: int) -> NetworkTestItem:
        return self.support.check_port(host, port)

    def create_support_report(
        self, on_step: Optional[Callable[[str], None]] = None
    ) -> SupportReportResult:
        return self.support.build_report(
            {
                "Red": self.get_network_summary,
                "Salud del sistema": self.get_system_health,
                "HA / Z-Wave (self-heal)": self.get_self_heal_status,
                "MQTT Z-Wave JS UI": self.get_mqtt_diagnostic,
                "Configuración HA (HTTP / proxy)": self.get_ha_configuration_status,
                "Cloudflare": self.get_cloudflare_status,
                "ZeroTier": self.check_zerotier,
                "Módulo celular": self.get_cellular_status,
            },
            session=self._session,
            on_step=on_step,
        )

    def get_maintenance_status(self) -> MaintenanceStatus:
        return self.maintenance.get_status()

    def safe_cleanup(self) -> str:
        return self.maintenance.safe_cleanup()

    def delete_nested_config(self) -> str:
        return self.maintenance.delete_nested_config()

    def delete_old_archives(self) -> str:
        return self.maintenance.delete_old_archives()

    def delete_custom_component(self, name: str) -> str:
        return self.maintenance.delete_custom_component(name)

    def get_ha_update_status(self) -> HaUpdateStatus:
        return self.ha_update.get_status()

    def plan_ha_update(self, profile: HaUpdateProfile, update_zwave: bool = True) -> HaUpdatePlan:
        return self.ha_update.plan(profile, update_zwave=update_zwave)

    def ha_update_cleanup(self) -> str:
        return self.ha_update.cleanup()

    def run_ha_update(self, plan: HaUpdatePlan, on_phase=None) -> HorusJobResult:
        return self.ha_update.run(plan, on_phase=on_phase)

    def ha_update_profile_from_controller(self) -> HaUpdateProfile:
        return self.ha_update.profile_from_controller()

    def ha_update_latest_profile(self) -> HaUpdateProfile:
        return self.ha_update.latest_profile()

    def get_zwave_log_issues(self, container: str = "") -> list[str]:
        return self.ha_update.zwave_log_issues(container)
