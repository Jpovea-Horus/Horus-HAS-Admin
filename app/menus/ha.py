"""Menús Home Assistant: usuarios, plugin, integraciones, config."""

from __future__ import annotations

import hashlib
import hmac

from controller import HasControllerAPI
from exceptions import HasApiError, ValidationError
from ha_config_manager import RECORDER_MAX_KEEP_DAYS, RECORDER_MIN_KEEP_DAYS
from ha_update_manager import MAX_DB_MB
from ui import (
    ask,
    ask_confirmed_path,
    ask_password,
    confirm,
    error,
    info,
    menu_options,
    panel_camera_videos,
    panel_ha_configuration,
    panel_ha_recorder,
    panel_ha_theme,
    panel_ha_users,
    panel_hacs,
    panel_helper_manager,
    panel_blueprint_manager,
    panel_hostname,
    panel_lovelace_card,
    panel_plugin_service,
    panel_admin_network,
    panel_nexxo_led,
    panel_yaml_content,
    panel_zwave_panel,
    section,
    success,
    transfer_progress,
    warning,
    working,
)

_USERS_PWD_SALT = bytes.fromhex("0a415f37ddca8118af7c0af99fe96538")
_USERS_PWD_HASH = bytes.fromhex("ba9b7ee9b2261ba37a3afadd7e21dc2425ea2421675ec3b1fda74df924edc412")
_USERS_PWD_ITER = 200_000


def _check_users_password(max_attempts: int = 3) -> bool:
    for attempt in range(1, max_attempts + 1):
        pwd = ask_password("Contraseña de administración de usuarios")
        digest = hashlib.pbkdf2_hmac("sha256", pwd.encode(), _USERS_PWD_SALT, _USERS_PWD_ITER)
        if hmac.compare_digest(digest, _USERS_PWD_HASH):
            return True
        warning(f"Contraseña incorrecta ({attempt}/{max_attempts}).")
    error("Acceso denegado.")
    return False


def menu_hostname(api: HasControllerAPI) -> None:
    section("Hostname")
    with working("Leyendo hostname…"):
        info_data = api.get_hostname()
    panel_hostname(info_data.static_hostname, info_data.pretty_hostname)
    nuevo = ask("Nuevo hostname (vacío = cancelar)", default="")
    if not nuevo:
        info("Sin cambios.")
        return
    if confirm(f"¿Cambiar hostname a '{nuevo}'?", default=False):
        try:
            with working("Cambiando hostname…"):
                api.set_hostname(nuevo)
            success(f"Hostname actualizado a [bold]{nuevo}[/bold].")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))
            if "denied" in str(exc).lower():
                warning("Pruebe con usuario root o verifique permisos en el controlador.")


def menu_ha_users(api: HasControllerAPI) -> None:
    while True:
        section("Usuarios Home Assistant")
        try:
            with working("Leyendo usuarios de Home Assistant…"):
                status = api.get_ha_users_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_ha_users(status)
        if status.error and not status.users:
            ask("Pulse Enter para volver")
            break

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar listado"),
                ("2", "Crear usuario"),
                ("3", "Editar usuario (nombre / rol)"),
                ("4", "Ocultar / mostrar en Personas"),
                ("5", "Cambiar / resetear contraseña"),
                ("6", "Designar Owner"),
                ("7", "Eliminar usuario"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            elif op == "2":
                info(
                    "Se creará usuario completo en .storage/auth "
                    "(con id UUID + credencial + contraseña)."
                )
                username = ask("Nuevo usuario (minúsculas)").strip().lower()
                if not username:
                    warning("Debe indicar un usuario.")
                    continue
                pwd = ask_password("Contraseña")
                pwd2 = ask_password("Confirmar contraseña")
                if pwd != pwd2:
                    error("Las contraseñas no coinciden.")
                    continue
                is_admin = confirm("¿Usuario administrador?", default=False)
                role_txt = "administrador" if is_admin else "estándar"
                warning(
                    "Home Assistant se reiniciará unos segundos para cargar el usuario "
                    "(sin reinicio el login no funciona)."
                )
                if confirm(
                    f"¿Crear usuario '{username}' como {role_txt} y reiniciar HA?",
                    default=False,
                ):
                    with working("Creando usuario, persona y reiniciando Home Assistant…"):
                        success(api.add_ha_user(username, pwd, is_admin=is_admin))
            elif op == "3":
                username = ask("Usuario (login HA)").strip().lower()
                if not username:
                    warning("Debe indicar un usuario.")
                    continue
                target = next((u for u in status.users if u.username == username), None)
                if not target:
                    warning(f"'{username}' no aparece en el listado.")
                    continue
                if target.incomplete or not target.user_id:
                    error(
                        f"'{username}' está incompleto (sin id). "
                        "No se puede editar; elimínelo o créelo de nuevo."
                    )
                    continue
                info(
                    f"Actual: nombre='{target.name or '-'}', "
                    f"rol={'Owner' if target.is_owner else ('Admin' if target.is_admin else 'Usuario')}"
                )
                new_name_raw = ask(
                    "Nuevo nombre (vacío = no cambiar)",
                    default="",
                )
                new_name = new_name_raw.strip() if new_name_raw.strip() else None

                is_admin: bool | None = None
                if target.is_owner:
                    info("Owner: solo se puede cambiar el nombre (no el rol).")
                else:
                    if confirm("¿Cambiar el rol (Admin/Usuario)?", default=False):
                        is_admin = confirm(
                            "¿Dejarlo como administrador?",
                            default=target.is_admin,
                        )

                if new_name is None and is_admin is None:
                    info("Sin cambios.")
                    continue
                warning("Home Assistant se reiniciará para aplicar los cambios.")
                if confirm(f"¿Actualizar usuario '{username}' y reiniciar HA?", default=False):
                    with working("Editando usuario y reiniciando Home Assistant…"):
                        success(
                            api.update_ha_user(
                                username, new_name=new_name, is_admin=is_admin
                            )
                        )
            elif op == "4":
                username = ask("Usuario (login HA)").strip().lower()
                if not username:
                    warning("Debe indicar un usuario.")
                    continue
                target = next((u for u in status.users if u.username == username), None)
                if not target:
                    warning(f"'{username}' no aparece en el listado.")
                    continue
                if target.incomplete or not target.user_id:
                    error(
                        f"'{username}' está incompleto (sin id). "
                        "No se puede ocultar ni mostrar."
                    )
                    continue
                visible = not target.in_people
                if visible:
                    info(f"'{username}' está oculto; se volverá a crear su persona.")
                    question = f"¿Mostrar '{username}' en Personas y reiniciar HA?"
                else:
                    warning(
                        f"Se quitará la persona de '{username}' (Ajustes → Personas). "
                        "El login sigue funcionando, pero se pierde la entidad person.* "
                        "(presencia, rastreadores y foto)."
                    )
                    question = f"¿Ocultar '{username}' de Personas y reiniciar HA?"
                if not confirm(question, default=False):
                    continue
                with working("Aplicando cambio y reiniciando Home Assistant…"):
                    success(api.set_ha_user_people_visibility(username, visible))
            elif op == "5":
                username = ask("Usuario (login HA)").strip().lower()
                if not username:
                    warning("Debe indicar un usuario.")
                    continue
                known = {u.username for u in status.users if u.username}
                if known and username not in known:
                    warning(f"'{username}' no aparece en el listado.")
                    if not confirm("¿Continuar de todos modos?", default=False):
                        continue
                target = next((u for u in status.users if u.username == username), None)
                if target and (target.incomplete or not target.user_id):
                    error(
                        f"'{username}' está incompleto (sin id). "
                        "No se puede resetear; elimínelo o créelo de nuevo."
                    )
                    continue
                pwd = ask_password("Nueva contraseña")
                pwd2 = ask_password("Confirmar contraseña")
                if pwd != pwd2:
                    error("Las contraseñas no coinciden.")
                    continue
                if confirm(f"¿Resetear contraseña de '{username}'?", default=False):
                    warning("Home Assistant se reiniciará para aplicar la nueva contraseña.")
                    if not confirm("¿Continuar con el reinicio de HA?", default=True):
                        continue
                    with working("Aplicando cambio y reiniciando Home Assistant…"):
                        success(api.change_ha_user_password(username, pwd))
            elif op == "6":
                username = ask("Usuario a designar como Owner").strip().lower()
                if not username:
                    warning("Debe indicar un usuario.")
                    continue
                target = next((u for u in status.users if u.username == username), None)
                if not target:
                    warning(f"'{username}' no aparece en el listado.")
                    continue
                if target.incomplete or not target.user_id:
                    error(
                        f"'{username}' está incompleto (sin id). "
                        "No se puede designar Owner."
                    )
                    continue
                if target.is_owner:
                    info(f"'{username}' ya es el Owner.")
                    continue
                current_owners = [
                    u.username for u in status.users if u.is_owner and u.username
                ]
                if current_owners:
                    warning(
                        f"Owner actual: {', '.join(current_owners)}. "
                        "Se le quitará el flag is_owner (seguirá existiendo como Admin/Usuario)."
                    )
                else:
                    warning("No hay Owner ahora; se designará uno.")
                warning(
                    f"'{username}' quedará como único Owner y administrador. "
                    "Home Assistant se reiniciará."
                )
                if not confirm(f"¿Designar Owner a '{username}'?", default=False):
                    continue
                typed = ask("Escriba OWNER para confirmar").strip()
                if typed != "OWNER":
                    info("Cancelado.")
                    continue
                with working("Designando Owner y reiniciando Home Assistant…"):
                    success(api.set_ha_user_owner(username))
            elif op == "7":
                username = ask("Usuario a eliminar (login HA)").strip().lower()
                if not username:
                    warning("Debe indicar un usuario.")
                    continue
                target = next((u for u in status.users if u.username == username), None)
                if not target:
                    warning(f"'{username}' no aparece en el listado.")
                    continue
                if target.is_owner:
                    error(
                        "No se puede eliminar al usuario Owner. "
                        "Solo nombre o contraseña."
                    )
                    continue
                warning(
                    f"Se eliminará '{username}' "
                    f"(id={target.user_id or '—'}, persona vinculada si existe)."
                )
                if not confirm(f"¿ELIMINAR usuario '{username}'?", default=False):
                    continue
                typed = ask("Escriba ELIMINAR para confirmar").strip()
                if typed != "ELIMINAR":
                    info("Cancelado.")
                    continue
                warning("Home Assistant se reiniciará tras el borrado.")
                if not confirm("¿Continuar con el reinicio de HA?", default=True):
                    continue
                with working("Eliminando usuario y reiniciando Home Assistant…"):
                    success(api.delete_ha_user(username))
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_plugin_service(api: HasControllerAPI) -> None:
    from paths import get_local_plugin_aws_credentials, get_local_plugin_source

    default_local = get_local_plugin_source()
    default_aws = get_local_plugin_aws_credentials()
    while True:
        section("plugin_service (custom component)")
        try:
            with working("Verificando plugin_service…"):
                status = api.get_plugin_service_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_plugin_service(status)
        if status.plugin_exists:
            names = ", ".join(status.found_names) or status.plugin_dir
            success(f"Plugin instalado ({names}).")
        elif status.parent_exists:
            warning("No se encontró ninguna carpeta plugin_service* en custom_components/.")
        else:
            error("No se encontró custom_components/ en la ruta esperada.")
        if not status.aws_credentials_exists:
            warning(
                "Falta plugin_service_aws_credentials en /config/ "
                "(v3 necesita el token de GitHub vía Secrets Manager)."
            )

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Subir / instalar desde carpeta local"),
                ("3", "Descargar e instalar desde GitHub (Recomendado)"),
                ("4", "Subir AWS credentials (1 vez)"),
                ("5", "Eliminar plugin_service"),
                ("6", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            elif op == "2":
                if not status.parent_exists:
                    error("No se puede instalar: falta custom_components/.")
                    continue
                info("La carpeta local puede llamarse plugin_serviceV2; en remoto será plugin_service.")
                local = ask_confirmed_path("plugin_service", default_local)
                if not local:
                    warning("Ruta vacía.")
                    continue
                default_local = local
                if status.plugin_exists:
                    warning("Ya existe plugin_service en el controlador; se reemplazará.")
                    if not confirm("¿Eliminar la versión remota y subir la nueva?", default=True):
                        continue
                else:
                    if not confirm(f"¿Subir '{local}' → plugin_service?", default=True):
                        continue
                with working("Subiendo por SFTP (puede tardar)…") as w, api.ssh.reporting_transfers(transfer_progress(w)):
                    success(api.install_plugin_service(local, replace=True))
                _offer_aws_credentials_if_missing(api, default_aws)
                if confirm("¿Desea reiniciar Home Assistant ahora para aplicar cambios?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            elif op == "3":
                if not status.parent_exists:
                    error("No se puede instalar: falta custom_components/.")
                    continue
                if status.plugin_exists:
                    warning("Ya existe plugin_service; se reemplazará por la versión de GitHub.")
                    if not confirm("¿Reinstalar desde GitHub?", default=True):
                        continue
                
                try:
                    with working("Descargando desde GitHub y subiendo al controlador (puede tardar)…") as w, \
                            api.ssh.reporting_transfers(transfer_progress(w)):
                        success(api.install_plugin_service_from_github(replace=True))
                    _offer_aws_credentials_if_missing(api, default_aws)
                    if confirm("¿Desea reiniciar Home Assistant ahora para aplicar cambios?", default=True):
                        with working("Reiniciando Home Assistant (hasta 1 min)…"):
                            success(api.restart_ha())
                except Exception as exc:
                    error(f"Error al descargar de GitHub: {exc}")
            elif op == "4":
                local = ask_confirmed_path(
                    "plugin_service_aws_credentials", default_aws
                )
                if not local:
                    warning("Ruta vacía.")
                    continue
                default_aws = local
                if status.aws_credentials_exists:
                    warning(
                        "Ya existe en /config/; por defecto no se reemplaza "
                        "(1 vez y para siempre)."
                    )
                    if not confirm("¿Reemplazar el archivo remoto?", default=False):
                        info("Sin cambios.")
                        continue
                    replace = True
                else:
                    if not confirm(
                        f"¿Subir '{local}' → /config/plugin_service_aws_credentials?",
                        default=True,
                    ):
                        continue
                    replace = False
                with working("Subiendo AWS credentials…"):
                    success(api.ensure_plugin_aws_credentials(local, replace=replace))
            elif op == "5":
                if not status.plugin_exists:
                    info("No hay nada que eliminar.")
                    continue
                warning(f"Se ejecutará: rm -rf {status.plugin_dir}")
                if confirm("¿Eliminar plugin_service del controlador?", default=False):
                    with working("Eliminando…"):
                        success(api.remove_plugin_service())
            elif op == "6":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def _offer_aws_credentials_if_missing(api: HasControllerAPI, default_aws: str) -> None:
    """Tras instalar v3, avisa si faltan AWS credentials y ofrece subirlas."""
    try:
        with working("Verificando plugin_service…"):
            st = api.get_plugin_service_status()
    except HasApiError:
        return
    if st.aws_credentials_exists:
        return
    warning(
        "Faltan AWS credentials en /config/. Sin ellas, v3 no puede leer el token "
        "de GitHub vía Secrets Manager."
    )
    if not confirm("¿Subir plugin_service_aws_credentials ahora?", default=True):
        return
    local = ask_confirmed_path("plugin_service_aws_credentials", default_aws)
    if not local:
        warning("Ruta vacía; se omite la subida.")
        return
    with working("Subiendo AWS credentials…"):
        success(api.ensure_plugin_aws_credentials(local, replace=False))


def menu_admin_network(api: HasControllerAPI) -> None:
    from paths import get_local_admin_network_source

    default_local = get_local_admin_network_source()
    while True:
        section("Admin Network (admin de red)")
        try:
            with working("Verificando Admin Network…"):
                status = api.get_admin_network_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_admin_network(status)
        if status.host.service_active and status.ha.component_exists:
            if status.ha_entry_configured:
                success("Host, integración HA y config entry presentes.")
            else:
                success("Host e integración HA presentes.")
                warning("Falta config entry en HA (use opción 6).")
        elif status.host.service_active:
            warning("Servicio host OK; falta copiar la integración a custom_components.")
        elif status.ha.component_exists:
            warning("Integración HA copiada; falta el servicio host (nmcli).")
        else:
            warning("Admin Network no está instalado en este controlador.")

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Instalar TODO (host + integración HA + config entry) - Instalación completa del administrador"),
                ("3", "Instalar solo servicio host"),
                ("4", "Instalar solo integración HA"),
                ("5", "Mostrar API key (enmascarada / completa)"),
                ("6", "Configurar integración en HA (inyectar API key) - Vincula el host con Home Assistant"),
                ("7", "Reparar core.config_entries (KeyError discovery_keys) - Soluciona errores en la base de datos de HA"),
                ("8", "Diagnosticar WiFi (wlan unavailable) - Verifica el estado de la radio y la interfaz"),
                ("9", "Reparar WiFi ahora - Intenta recuperar la conexión inalámbrica"),
                ("10", "Eliminar TODO (integración + servicio host)"),
                ("11", "Eliminar solo servicio host"),
                ("12", "Eliminar solo integración HA"),
                ("13", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            elif op == "2":
                local = ask_confirmed_path("admin_network", default_local)
                if not local:
                    warning("Ruta vacía.")
                    continue
                default_local = local
                warning(
                    "Se instalará el servicio en el SO (/opt/admin_network), "
                    "se copiará custom_components/admin_network y se inyectará "
                    "la API key en Home Assistant."
                )
                if not confirm("¿Instalar Admin Network completo?", default=True):
                    continue
                with working("Subiendo host e integración (pip/venv puede tardar)…") as w, \
                        api.ssh.reporting_transfers(transfer_progress(w)):
                    success(api.install_admin_network(local, replace=True))
                if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
                info(
                    "Tras reiniciar, Admin Network debería aparecer ya configurado "
                    "en Dispositivos y Servicios (127.0.0.1:8765)."
                )
            elif op == "3":
                local = ask_confirmed_path("admin_network (o host/)", default_local)
                if not local:
                    warning("Ruta vacía.")
                    continue
                default_local = local
                if confirm("¿Instalar solo el servicio host?", default=True):
                    with working("Subiendo y ejecutando install.sh en el controlador…") as w, \
                            api.ssh.reporting_transfers(transfer_progress(w)):
                        success(api.install_admin_network_host(local))
            elif op == "4":
                local = ask_confirmed_path("admin_network", default_local)
                if not local:
                    warning("Ruta vacía.")
                    continue
                default_local = local
                if confirm("¿Subir integración HA (reemplaza si existe)?", default=True):
                    with working("Subiendo custom_components/admin_network…") as w, \
                            api.ssh.reporting_transfers(transfer_progress(w)):
                        success(api.install_admin_network_ha(local, replace=True))
                    if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                        with working("Reiniciando Home Assistant (hasta 1 min)…"):
                            success(api.restart_ha())
            elif op == "5":
                from local_config import mask_secret

                with working("Leyendo API key…"):
                    key = api.get_admin_network_api_key()
                info(f"API key (enmascarada): {mask_secret(key)}")
                if confirm("¿Mostrar la API key completa en pantalla?", default=False):
                    warning("Visible en pantalla / historial del terminal.")
                    success(f"API key: {key}")
            elif op == "6":
                if not status.host.env_exists and not status.host.api_key:
                    error("No hay API key en el host. Instale el servicio host primero.")
                    continue
                if confirm(
                    "¿Inyectar host/port/API key en core.config_entries de HA?",
                    default=True,
                ):
                    with working("Configurando integración en Home Assistant…"):
                        success(api.configure_admin_network_ha_entry(force=True))
                    if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                        with working("Reiniciando Home Assistant (hasta 1 min)…"):
                            success(api.restart_ha())
            elif op == "7":
                warning(
                    "NO borre core.config_entries completo (perdería todas las "
                    "integraciones). Esta reparación solo añade discovery_keys/subentries "
                    "faltantes a las entries existentes."
                )
                if confirm("¿Reparar schema de core.config_entries ahora?", default=True):
                    with working("Reparando schema de core.config_entries…"):
                        success(api.repair_ha_config_entries())
                    if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                        with working("Reiniciando Home Assistant (hasta 1 min)…"):
                            success(api.restart_ha())
            elif op == "8":
                with working("Diagnosticando WiFi…"):
                    diag = api.diagnose_wifi()
                if diag.healthy:
                    success(f"{diag.detail} (radio={diag.radio})")
                else:
                    warning(f"{diag.detail} (radio={diag.radio})")
                if diag.devices_raw:
                    info(diag.devices_raw)
                if not status.host.wifi_watchdog_active:
                    warning(
                        "Watchdog WiFi no activo. Reinstale el servicio host "
                        "para prevenir caídas overnight."
                    )
            elif op == "9":
                warning(
                    "Puede reiniciar NetworkManager (eth/ZT se reconectan solos). "
                    "La sesión SSH por ZeroTier/LAN suele recuperarse."
                )
                if confirm("¿Reparar WiFi ahora?", default=True):
                    with working("Aplicando recovery WiFi…"):
                        success(api.repair_wifi(force_nm_restart=True))
            elif op == "10":
                if not status.ha.component_exists and not status.host.dir_exists:
                    info("No hay nada que eliminar.")
                    continue
                if confirm("¿Eliminar Admin Network COMPLETO (HA + Host)?", default=False):
                    wipe = confirm("¿Borrar también /etc/admin_network.env (API key)?", default=False)
                    try:
                        with working("Eliminando integración HA…"):
                            success(api.remove_admin_network_ha())
                    except Exception as e:
                        error(f"Error HA: {e}")

                    try:
                        with working("Eliminando servicio host…"):
                            success(api.remove_admin_network_host(wipe_env=wipe))
                    except Exception as e:
                        error(f"Error Host: {e}")
            elif op == "11":
                if not status.host.dir_exists and not status.host.service_active:
                    info("No hay servicio host que eliminar.")
                    continue
                wipe = confirm("¿Borrar también /etc/admin_network.env (API key)?", default=False)
                if confirm("¿Eliminar servicio host admin_network?", default=False):
                    with working("Eliminando servicio host…"):
                        success(api.remove_admin_network_host(wipe_env=wipe))
            elif op == "12":
                if not status.ha.component_exists and not status.ha_entry_configured:
                    info("No hay integración HA que eliminar.")
                    continue
                if confirm(
                    "¿Eliminar custom_components/admin_network y su config entry?",
                    default=False,
                ):
                    with working("Eliminando integración HA…"):
                        success(api.remove_admin_network_ha())
            elif op == "13":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_helper_manager(api: HasControllerAPI) -> None:
    from paths import get_local_helper_manager_source

    default_local = get_local_helper_manager_source()
    while True:
        section("Helper Manager (admin auxiliares)")
        try:
            with working("Verificando Helper Manager…"):
                status = api.get_helper_manager_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_helper_manager(status)
        if status.component_exists:
            success("Integración presente en custom_components/.")
        elif status.parent_exists:
            warning("Falta helper_manager en custom_components/.")
        else:
            error("No se encontró custom_components/ en la ruta esperada.")

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Subir / instalar desde carpeta local"),
                ("3", "Eliminar helper_manager"),
                ("4", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op == "2":
                local = ask_confirmed_path("helper_manager", default_local)
                if not local:
                    warning("Ruta vacía.")
                    continue
                default_local = local
                if status.component_exists:
                    warning("Ya existe; se reemplazará.")
                if not confirm(f"¿Subir '{local}' → helper_manager?", default=True):
                    continue
                with working("Subiendo por SFTP…") as w, api.ssh.reporting_transfers(transfer_progress(w)):
                    success(api.install_helper_manager(local, replace=True))
                if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
                info(
                    "En HA: Ajustes > Dispositivos y Servicios > Añadir > "
                    "Horus Helper Manager."
                )
            elif op == "3":
                if not status.component_exists:
                    info("No hay nada que eliminar.")
                    continue
                if confirm("¿Eliminar custom_components/helper_manager?", default=False):
                    with working("Eliminando helper_manager…"):
                        success(api.remove_helper_manager())
            elif op == "4":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_blueprint_manager(api: HasControllerAPI) -> None:
    from paths import get_local_blueprint_manager_source

    default_local = get_local_blueprint_manager_source()
    while True:
        section("Blueprint Manager (gestor de planos)")
        try:
            with working("Verificando Blueprint Manager…"):
                status = api.get_blueprint_manager_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_blueprint_manager(status)
        if status.component_exists:
            success("Integración presente en custom_components/.")
        elif status.parent_exists:
            warning("Falta blueprint_manager en custom_components/.")
        else:
            error("No se encontró custom_components/ en la ruta esperada.")

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Subir / instalar desde carpeta local"),
                ("3", "Eliminar blueprint_manager"),
                ("4", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op == "2":
                local = ask_confirmed_path("blueprint_manager", default_local)
                if not local:
                    warning("Ruta vacía.")
                    continue
                default_local = local
                if not api.get_helper_manager_status().component_exists:
                    warning(
                        "Falta helper_manager en el controlador: Blueprint Manager depende "
                        "de él y HA no lo cargará. Instálelo primero (opción 3 del Gestor)."
                    )
                    if not confirm("¿Subir blueprint_manager de todos modos?", default=False):
                        continue
                if status.component_exists:
                    warning("Ya existe; se reemplazará.")
                if not confirm(f"¿Subir '{local}' → blueprint_manager?", default=True):
                    continue
                with working("Subiendo por SFTP…") as w, api.ssh.reporting_transfers(transfer_progress(w)):
                    success(api.install_blueprint_manager(local, replace=True))
                if confirm("¿Reiniciar Home Assistant ahora para aplicar cambios?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
                info(
                    "En HA: Ajustes > Dispositivos y Servicios > Añadir > "
                    "Horus Blueprint Manager. Luego recargue el navegador (Ctrl+F5)."
                )
            elif op == "3":
                if not status.component_exists:
                    info("No hay nada que eliminar.")
                    continue
                if confirm("¿Eliminar custom_components/blueprint_manager?", default=False):
                    with working("Eliminando blueprint_manager…"):
                        success(api.remove_blueprint_manager())
            elif op == "4":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_hacs(api: HasControllerAPI) -> None:
    from paths import get_local_hacs_source

    default_local = get_local_hacs_source()
    while True:
        section("HACS (Home Assistant Community Store)")
        try:
            with working("Verificando HACS…"):
                status = api.get_hacs_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_hacs(status)
        integ = status.integration
        if status.ha_compatible is False:
            error(
                f"HA {status.ha_version} no soporta HACS actual "
                f"(mínimo {status.min_ha_version})."
            )
        elif integ.component_exists:
            success("HACS presente en custom_components/.")
        else:
            warning("Falta hacs en custom_components/.")

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Instalar descargando desde GitHub (en el controlador)"),
                ("3", "Subir / instalar desde carpeta local o hacs.zip"),
                ("4", "Eliminar HACS"),
                ("5", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op in ("2", "3"):
                if integ.component_exists:
                    warning("Ya existe; se reemplazará.")
                if op == "2":
                    if not confirm(
                        "¿Descargar el último release de HACS en el controlador?",
                        default=True,
                    ):
                        continue
                    with working("Descargando hacs.zip desde GitHub en el controlador…"):
                        success(api.install_hacs_from_github(replace=True))
                else:
                    local = ask_confirmed_path("HACS (carpeta o hacs.zip)", default_local)
                    if not local:
                        warning("Ruta vacía.")
                        continue
                    default_local = local
                    if not confirm(f"¿Subir '{local}' → hacs?", default=True):
                        continue
                    with working("Subiendo por SFTP…") as w, api.ssh.reporting_transfers(transfer_progress(w)):
                        success(api.install_hacs_from_local(local, replace=True))
                if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
                info(
                    "En HA: Ajustes > Dispositivos y Servicios > Añadir > HACS, "
                    "y autorice el código en github.com/login/device."
                )
            elif op == "4":
                if not integ.component_exists:
                    info("No hay nada que eliminar.")
                    continue
                if status.entry_configured:
                    warning(
                        "HACS sigue añadido en HA: elimine primero la integración "
                        "desde Dispositivos y Servicios para evitar errores."
                    )
                if confirm("¿Eliminar custom_components/hacs?", default=False):
                    with working("Eliminando HACS…"):
                        success(api.remove_hacs())
            elif op == "5":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_zwave_panel(api: HasControllerAPI) -> None:
    from paths import get_local_zwave_panel_source

    default_local = get_local_zwave_panel_source()
    while True:
        section("Z-Wave JS UI (panel lateral)")
        try:
            with working("Verificando panel Z-Wave JS UI…"):
                status = api.get_zwave_panel_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_zwave_panel(status)
        if status.installed:
            success("Panel Z-Wave JS UI presente (JS, panel_custom y zwave_ui_proxy).")
        elif status.js_exists or status.yaml_ok or status.proxy_installed or status.proxy_yaml_ok:
            warning("Instalación incompleta: falta JS, panel_custom o zwave_ui_proxy.")
        else:
            warning("El panel Z-Wave JS UI no está instalado en este controlador.")

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Instalar / actualizar panel"),
                ("3", "Eliminar panel Z-Wave"),
                ("4", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op == "2":
                local = ask_confirmed_path(
                    "panel_zwave_js_ui (o zwave-panel.js)",
                    default_local,
                )
                if not local:
                    warning("Ruta vacía.")
                    continue
                default_local = local
                if status.installed:
                    warning("Ya existe; se reemplazará el JS y se verificará el YAML.")
                if not confirm(
                    f"¿Subir '{local}', registrar panel_custom y zwave_ui_proxy:?",
                    default=True,
                ):
                    continue
                with working("Subiendo JS, proxy y parcheando configuration.yaml…"):
                    success(api.install_zwave_panel(local, restart=False))
                if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            elif op == "3":
                if (
                    not status.js_exists
                    and not status.yaml_ok
                    and not status.has_iframe_zwave
                    and not status.proxy_yaml_ok
                    and not status.proxy_installed
                ):
                    info("No hay nada que eliminar.")
                    continue
                if confirm("¿Eliminar el panel Z-Wave (JS + YAML)?", default=False):
                    with working("Eliminando panel Z-Wave…"):
                        success(api.remove_zwave_panel())
            elif op == "4":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_ha_configuration(api: HasControllerAPI) -> None:
    while True:
        section("Configuración HTTP, Proxy y Discovery")
        try:
            with working("Analizando configuración de Home Assistant…"):
                status = api.get_ha_configuration_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_ha_configuration(status)
        if status.proxy_ok:
            success("trusted_proxies listos: el túnel no debería devolver 400.")
        else:
            warning("Faltan trusted_proxies. Al entrar por Cloudflare, HA responderá 400.")
        if status.uses_storage_http and status.has_http_block:
            warning("Queda bloque http: en YAML; en HAS nuevas se ignora, conviene quitarlo.")
        if status.discovery_enabled:
            warning(
                "Discovery activo: HAS escanea la red (zeroconf/ssdp/dhcp) "
                "y puede llenar 'Discovered'."
            )
        else:
            success("Discovery desactivado: no se escanean dispositivos nuevos en red.")
        if status.core_missing:
            warning(
                f"Faltan integraciones core ({', '.join(status.core_missing)}). "
                "Restáurelas en Home Assistant → Gestor de "
                "Integraciones → 9 Revisión Integraciones Nativas (no use la opción 5 "
                "de este menú: esa activa Discovery)."
            )
        if status.yaml_includes_ok:
            success("Includes automation/script/scene OK.")
        else:
            warning(
                "Includes incompletos: las automatizaciones pueden dar timeout al guardar. "
                "Use opción 9 para reparar."
            )
            for issue in status.yaml_issues[:4]:
                warning(f"  • {issue}")

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Eliminar bloque http legado (YAML) - Quita config antigua de red/proxy en configuration.yaml"),
                ("3", "Aplicar trusted_proxies (.storage/http stable) - Corrige error 400 al usar proxy o Cloudflare"),
                ("4", "Reiniciar Home Assistant"),
                ("", ""),
                (
                    "5",
                    "Desactivar Discovery (escaneo de red) - Detiene búsqueda automática de nuevos dispositivos"
                    if status.discovery_enabled
                    else "Activar Discovery (escaneo de red) - Permite detectar nuevos dispositivos automáticamente",
                ),
                ("6", "Ver configuration.yaml"),
                ("7", "Ver automations.yaml"),
                ("8", "Validar sintaxis (hass check_config) - Verifica errores en el YAML antes de reiniciar"),
                ("9", "Reparar includes (automation/script/scene) - Asegura que los archivos externos estén vinculados"),
                ("10", "Reparar registro HA (Fix KeyError discovery_keys) - Soluciona errores internos de la base de datos de HA"),
                ("", ""),
                ("11", "Eliminar YAML (submenú)"),
                ("12", "Colores del historial (tema Horus) - Estandariza colores de puertas, movimiento, luces e interruptores"),
                ("13", "Historial y base de datos (Recorder) - Días que HA guarda el historial y tamaño de la DB"),
                ("14", "Videos de cámaras (/media) - Tiempo que se guardan los videos y tamaño de la carpeta"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op == "2":
                if status.http_ok and status.exists and not status.is_empty:
                    info("No hay bloque http legado. No se requieren cambios.")
                    continue
                if status.has_http_block:
                    warning("Se eliminará la sección 'http:' y se creará backup .bak.horus.")
                else:
                    warning("Se escribirá plantilla base de configuration.yaml sin bloque http.")
                if confirm("¿Aplicar limpieza de configuration.yaml?", default=False):
                    with working("Escribiendo configuration.yaml…"):
                        success(api.ensure_ha_http_config())
                    if confirm("¿Desea reiniciar Home Assistant ahora para aplicar cambios?", default=True):
                        with working("Reiniciando Home Assistant (hasta 1 min)…"):
                            success(api.restart_ha())
            elif op == "3":
                warning(
                    "Se escribe en stable (no pending). Si nadie confirma en la UI, "
                    "pending se revierte a los 5 minutos y vuelve el 400."
                )
                if confirm("¿Aplicar trusted_proxies y reiniciar HA?", default=True):
                    with working("Parcheando .storage/http y reiniciando HA…"):
                        success(api.ensure_ha_trusted_proxies(restart=True))
            elif op == "4":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            elif op == "5":
                if status.discovery_enabled:
                    warning(
                        "Se reemplazará default_config por componentes sin "
                        "dhcp/ssdp/zeroconf/usb/bluetooth. "
                        "Se creará backup .bak.horus.discovery y se reiniciará HA."
                    )
                    if confirm("¿Desactivar Discovery (escaneo de red)?", default=False):
                        with working("Desactivando Discovery y reiniciando HA…"):
                            success(api.set_ha_discovery(enabled=False, restart=True))
                else:
                    warning(
                        "Se restaurará default_config (incluye escaneo de red). "
                        "Se reiniciará HA."
                    )
                    if confirm("¿Activar Discovery de nuevo?", default=False):
                        with working("Activar Discovery de nuevo y reiniciar HA…"):
                            success(api.set_ha_discovery(enabled=True, restart=True))
            elif op == "6":
                with working("Leyendo configuration.yaml…"):
                    path, content = api.get_ha_configuration_yaml()
                panel_yaml_content(content, path)
                ask("Pulse Enter para continuar")
            elif op == "7":
                with working("Leyendo automations.yaml…"):
                    path, content = api.get_ha_automations_yaml()
                panel_yaml_content(content, path)
                ask("Pulse Enter para continuar")
            elif op == "8":
                info(
                    "Validando con hass --script check_config "
                    "(puede tardar 1–3 min; útil tras timeout de automatizaciones)…"
                )
                with working("Validando configuración (check_config, 1–3 min)…"):
                    result = api.check_ha_config()
                if result.startswith("Errores detectados"):
                    error(result)
                    warning(
                        "Corrija el YAML indicado, luego use opción 8 de nuevo "
                        "y recargue/reinicie HA para que las automatizaciones aparezcan."
                    )
                else:
                    success(result)
                if confirm("¿Reiniciar Home Assistant ahora?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
                ask("Pulse Enter para continuar")
            elif op == "9":
                warning(
                    "Se añadirán includes faltantes y se crearán "
                    "automations/scripts/scenes.yaml vacíos si no existen. "
                    "Backup: .bak.horus.includes"
                )
                if confirm("¿Reparar includes ahora?", default=True):
                    with working("Reparando includes…"):
                        success(api.ensure_ha_yaml_includes(restart=False))
                    if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                        with working("Reiniciando Home Assistant (hasta 1 min)…"):
                            success(api.restart_ha())
            elif op == "10":
                warning(
                    "Esta reparación añade discovery_keys faltantes al registro de HA. "
                    "Soluciona integraciones que no aparecen."
                )
                if confirm("¿Reparar registro de integraciones y reiniciar HA?", default=True):
                    with working("Reparando schema de core.config_entries…"):
                        success(api.repair_ha_config_entries())
                    with working("Reiniciando Home Assistant para aplicar cambios…"):
                        success(api.restart_ha())
            elif op == "11":
                _menu_delete_ha_yaml(api)
            elif op == "12":
                menu_ha_theme(api)
            elif op == "13":
                menu_ha_recorder(api)
            elif op == "14":
                menu_camera_videos(api)
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_ha_recorder(api: HasControllerAPI) -> None:
    while True:
        section("Historial y base de datos (Recorder)")
        try:
            with working("Leyendo configuración del Recorder…"):
                status = api.get_ha_recorder_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_ha_recorder(status)
        if status.db_mb > MAX_DB_MB:
            warning(
                f"La base de datos supera {MAX_DB_MB} MB. Reduzca los días de retención "
                "(recomendado 7 o menos en controladores con eMMC/SD)."
            )
        info(
            "HA borra el historial más antiguo cada noche (04:12). El archivo .db no se "
            "achica al instante: HA lo compacta el segundo domingo de cada mes."
        )

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Cambiar días de retención (purge_keep_days)"),
                ("3", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op == "2":
                if status.error:
                    error(status.error)
                    continue
                raw = ask(
                    f"Días de historial a guardar ({RECORDER_MIN_KEEP_DAYS}–{RECORDER_MAX_KEEP_DAYS})",
                    default=str(status.purge_keep_days),
                ).strip()
                if not raw.isdigit():
                    warning("Indique un número de días.")
                    continue
                days = int(raw)
                if days > status.purge_keep_days:
                    warning("Más días = base de datos más grande y más escrituras en disco.")
                if not confirm(
                    f"¿Guardar {days} días de historial? (backup .bak.horus.recorder)",
                    default=True,
                ):
                    continue
                with working("Escribiendo configuration.yaml…"):
                    success(api.set_ha_recorder_keep_days(days, restart=False))
                if confirm("¿Validar configuración (check_config, 1–3 min)?", default=False):
                    with working("Validando configuración (check_config, 1–3 min)…"):
                        result = api.check_ha_config()
                    if result.startswith("Errores detectados"):
                        error(result)
                        warning("No reinicie HA hasta corregir los errores.")
                        ask("Pulse Enter para continuar")
                        continue
                    success(result)
                if confirm("¿Reiniciar Home Assistant ahora para aplicar?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            elif op == "3":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def _parse_retention_minutes(raw: str) -> int | None:
    """'3' o '1.5' = días, '12h' = horas. None si no es válido."""
    text = raw.strip().lower().replace(",", ".")
    factor = 1440
    if text.endswith("h"):
        text, factor = text[:-1].strip(), 60
    elif text.endswith("d"):
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError:
        return None
    minutes = round(value * factor)
    return minutes if minutes > 0 else None


def menu_camera_videos(api: HasControllerAPI) -> None:
    while True:
        section("Cámaras — retención de videos (/media)")
        try:
            with working("Midiendo carpeta de videos…"):
                status = api.get_camera_video_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_camera_videos(status)
        if status.command_present and not status.automation_present:
            warning(
                "Existe el shell_command pero ninguna automatización lo llama: "
                "los videos no se borran. Use la opción 4."
            )
        if not status.media_host_dir and status.media_exists:
            warning(
                f"{status.media_dir} no está montado en el host: los videos viven dentro del "
                "contenedor y se pierden al actualizar Home Assistant."
            )

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Cambiar tiempo de retención de videos"),
                ("3", "Purgar ahora los videos vencidos"),
                ("4", "Descargar videos"),
                ("5", "Crear automatización de purga (cada hora)"),
                ("6", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op == "2":
                # ... (rest of option 2 logic)
                if status.error:
                    error(status.error)
                    continue
                current = (
                    f"{status.keep_days:g}" if status.command_present else "3"
                )
                raw = ask(
                    "Retención en días (ej. 3, 0.5) o en horas (ej. 12h)",
                    default=current,
                ).strip()
                minutes = _parse_retention_minutes(raw)
                if minutes is None:
                    warning("Valor no válido. Ejemplos: 3, 1.5, 12h.")
                    continue
                if not confirm(
                    f"¿Guardar videos {minutes} min ({minutes / 1440:g} días)? "
                    "(backup .bak.horus.camera)",
                    default=True,
                ):
                    continue
                with working("Escribiendo configuration.yaml…"):
                    success(api.set_camera_video_keep(minutes, restart=False))
                if not status.automation_present and confirm(
                    "No hay automatización que ejecute la purga. ¿Crearla ahora?", default=True
                ):
                    with working("Escribiendo automations.yaml…"):
                        success(api.ensure_camera_purge_automation())
                if confirm("¿Reiniciar Home Assistant ahora para aplicar?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            elif op == "3":
                if not status.command_present or status.error:
                    warning("Configure primero la retención (opción 2).")
                    continue
                if status.expired_count == 0:
                    info("No hay videos vencidos que borrar.")
                    continue
                detail = (
                    f"{status.expired_count} video(s), ~{status.expired_mb} MB"
                    if status.expired_count > 0
                    else "los videos vencidos"
                )
                if confirm(
                    f"¿Borrar {detail} con más de {status.keep_days:g} días? No se puede deshacer.",
                    default=False,
                ):
                    with working("Borrando videos vencidos…"):
                        success(api.purge_camera_videos_now(status.keep_minutes))
            elif op == "4":
                menu_download_camera_videos(api)
            elif op == "5":
                if status.automation_present:
                    info("La automatización de purga ya existe.")
                    continue
                with working("Escribiendo automations.yaml…"):
                    success(api.ensure_camera_purge_automation())
                if confirm("¿Reiniciar Home Assistant ahora para aplicar?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            elif op == "6":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_download_camera_videos(api: HasControllerAPI) -> None:
    """Submenú para listar y descargar videos del controlador."""
    import os

    while True:
        section("Descargar videos de cámaras")
        with working("Listando videos recientes…"):
            videos = api.list_camera_videos(limit=20)

        if not videos:
            info("No se encontraron videos .mp4 en la carpeta /media.")
            ask("Pulse Enter para volver")
            break

        options = []
        for i, v in enumerate(videos, 1):
            options.append((str(i), f"{v['date']} · {v['size_mb']} MB · {v['name']}"))
        options.append(("0", "Volver"))

        menu_options("Seleccione el video a descargar (20 más recientes)", options)
        op = ask("Opción")
        if op == "0":
            break

        try:
            idx = int(op) - 1
            if not 0 <= idx < len(videos):
                warning("Opción no válida.")
                continue
        except ValueError:
            warning("Opción no válida.")
            continue

        video = videos[idx]
        local_dir = ask("Carpeta de descarga en este PC (vacío = carpeta actual)", default=".")
        if not local_dir:
            local_dir = "."

        local_path = os.path.join(local_dir, video["name"])
        if os.path.exists(local_path):
            if not confirm(f"El archivo '{video['name']}' ya existe. ¿Sobreescribir?", default=False):
                continue

        try:
            with working(f"Descargando {video['name']}…") as w, api.ssh.reporting_transfers(transfer_progress(w)):
                sftp = api.ssh.open_sftp()
                try:
                    sftp.get(video["path"], local_path)
                finally:
                    sftp.close()
            success(f"Video descargado correctamente en: [bold]{os.path.abspath(local_path)}[/bold]")
            ask("Pulse Enter para continuar")
        except Exception as exc:
            error(f"Error al descargar video: {exc}")
            ask("Pulse Enter para continuar")


def menu_ha_theme(api: HasControllerAPI) -> None:
    while True:
        section("Colores del historial (tema Horus)")
        try:
            with working("Verificando tema Horus…"):
                status = api.get_ha_theme_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_ha_theme(status)
        if status.installed:
            success("Tema Horus aplicado y fijado por defecto.")
        elif status.frontend_themes_conflict:
            error(
                "configuration.yaml tiene un bloque frontend/themes distinto; "
                "corríjalo a mano antes de aplicar."
            )
        else:
            warning("Colores estándar Horus no aplicados por completo.")
        info(
            "Los colores van por grupo (puertas, movimiento…). Para mover una entidad "
            "de grupo: HA → entidad → Ajustes → 'Mostrar como'."
        )

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Aplicar colores estándar Horus (y fijar tema por defecto)"),
                ("3", "Ver horus_theme.yaml"),
                ("4", "Eliminar tema Horus (volver a colores nativos)"),
                ("5", "Reiniciar Home Assistant"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op == "2":
                warning(
                    "Se escribirá themes/horus_theme.yaml, se añadirá el include de themes "
                    "en configuration.yaml si falta (backup .bak.horus.themes) y se fijará "
                    "'horus' como tema por defecto para todos los usuarios."
                )
                if not confirm("¿Aplicar colores estándar Horus?", default=True):
                    continue
                with working("Aplicando tema Horus…"):
                    success(api.apply_ha_theme(set_default=True))
                if confirm("¿Validar configuración (check_config, 1–3 min)?", default=True):
                    with working("Validando configuración (check_config, 1–3 min)…"):
                        result = api.check_ha_config()
                    if result.startswith("Errores detectados"):
                        error(result)
                        warning("No reinicie HA hasta corregir los errores.")
                        ask("Pulse Enter para continuar")
                        continue
                    success(result)
                if confirm("¿Reiniciar Home Assistant ahora para cargar el tema?", default=True):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
                    info(
                        "En el navegador: Ctrl+F5. Los usuarios con tema personalizado en su "
                        "perfil deben elegir 'Predeterminado del servidor' o 'horus'."
                    )
            elif op == "3":
                with working("Leyendo tema…"):
                    path, content = api.get_ha_theme_yaml()
                panel_yaml_content(content, path)
                ask("Pulse Enter para continuar")
            elif op == "4":
                if not status.theme_exists and not status.default_theme_set:
                    info("No hay tema Horus instalado.")
                    continue
                if confirm("¿Eliminar tema Horus (con backup)?", default=False):
                    with working("Eliminando tema Horus…"):
                        success(api.remove_ha_theme())
                    if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                        with working("Reiniciando Home Assistant (hasta 1 min)…"):
                            success(api.restart_ha())
            elif op == "5":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def _menu_delete_ha_yaml(api: HasControllerAPI) -> None:
    """Submenú: eliminar YAML de /config con backup."""
    while True:
        section("Eliminar YAML de Home Assistant")
        menu_options(
            "¿Qué archivo eliminar?",
            [
                ("1", "automations.yaml"),
                ("2", "scripts.yaml"),
                ("3", "scenes.yaml"),
                ("4", "configuration.yaml (peligroso)"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        mapping = {
            "1": "automations.yaml",
            "2": "scripts.yaml",
            "3": "scenes.yaml",
            "4": "configuration.yaml",
        }
        filename = mapping.get(op)
        if not filename:
            warning("Opción no válida.")
            continue
        try:
            warning(f"Se creará backup .bak.horus.delete.* y se eliminará {filename}.")
            if filename == "configuration.yaml":
                warning(
                    "Sin configuration.yaml HA puede no arrancar bien. "
                    "Se recomienda recrear la plantilla base después."
                )
            if not confirm(f"¿Eliminar {filename}?", default=False):
                continue
            typed = ask("Escriba ELIMINAR para confirmar").strip()
            if typed != "ELIMINAR":
                info("Cancelado.")
                continue
            recreate = False
            if filename == "configuration.yaml":
                recreate = confirm(
                    "¿Recrear plantilla base de configuration.yaml con includes?",
                    default=True,
                )
            with working(f"Eliminando {filename}…"):
                success(api.delete_ha_yaml_file(filename, recreate_config=recreate))
            if confirm("¿Reiniciar Home Assistant ahora?", default=True):
                with working("Reiniciando Home Assistant (hasta 1 min)…"):
                    success(api.restart_ha())
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_nexxo_led(api: HasControllerAPI) -> None:
    while True:
        section("Nexxo LED Manager")
        try:
            with working("Verificando Nexxo LED Manager…"):
                status = api.get_nexxo_led_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_nexxo_led(status)
        
        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Instalar / Actualizar Nexxo LED Manager"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            elif op == "2":
                if confirm("¿Ejecutar instalación/actualización desde GitHub?", default=True):
                    with working("Instalando Nexxo LED Manager (GitHub)…"):
                        success(api.install_nexxo_led())
            else:
                warning("Opción no válida.")
        except HasApiError as exc:
            error(str(exc))


def menu_camera_gallery(api: HasControllerAPI) -> None:
    from paths import get_local_camera_gallery_source

    default_local = get_local_camera_gallery_source()
    while True:
        section("Camera Gallery Card (tarjeta Lovelace)")
        try:
            with working("Verificando Camera Gallery Card…"):
                status = api.get_camera_gallery_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_lovelace_card(status)
        if status.installed:
            success("Camera Gallery Card instalada (JS + recurso Lovelace).")
        elif status.js_exists or status.resource_registered:
            warning("Instalación incompleta: falta el JS o el recurso. Reinstale.")
        else:
            warning("Camera Gallery Card no está instalada en este controlador.")

        menu_options(
            "Acciones",
            [
                ("1", "Actualizar verificación"),
                ("2", "Instalar / actualizar descargando desde GitHub (en el controlador)"),
                ("3", "Subir / instalar desde carpeta local o camera-gallery-card.js"),
                ("4", "Eliminar Camera Gallery Card"),
                ("5", "Retención y tamaño de los videos (/media)"),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op in ("2", "3"):
                if status.installed:
                    warning("Ya existe; se reemplazará el JS y se actualizará el recurso.")
                if op == "2":
                    if not confirm(
                        "¿Descargar el último release y reiniciar Home Assistant?",
                        default=True,
                    ):
                        continue
                    with working("Descargando desde GitHub y reiniciando HA (hasta 1 min)…"):
                        success(api.install_camera_gallery_from_github(restart=True))
                else:
                    local = ask_confirmed_path(
                        "camera_gallery_card (o camera-gallery-card.js)", default_local
                    )
                    if not local:
                        warning("Ruta vacía.")
                        continue
                    default_local = local
                    if not confirm(f"¿Subir '{local}' y reiniciar Home Assistant?", default=True):
                        continue
                    with working("Subiendo JS y reiniciando HA (hasta 1 min)…"):
                        success(api.install_camera_gallery_from_local(local, restart=True))
                info(
                    "Recargue el navegador (Ctrl+F5) y añada la tarjeta desde "
                    "Editar panel → Añadir tarjeta → Camera Gallery Card."
                )
            elif op == "4":
                if not status.js_exists and not status.resource_registered:
                    info("No hay nada que eliminar.")
                    continue
                if confirm(
                    "¿Eliminar Camera Gallery Card (JS + recurso) y reiniciar HA?",
                    default=False,
                ):
                    with working("Eliminando Camera Gallery Card…"):
                        success(api.remove_camera_gallery(restart=True))
            elif op == "5":
                menu_camera_videos(api)
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_ha_native_integrations(api: HasControllerAPI) -> None:
    try:
        with working("Analizando integraciones core de Home Assistant…"):
            status = api.get_ha_configuration_status()
    except HasApiError as exc:
        error(str(exc))
        return

    while True:
        section("Revisión Integraciones Nativas")
        if status.core_missing:
            warning(
                f"Faltan integraciones core: {', '.join(status.core_missing)}. "
                "No aparecen en HA; use la opción 1 para restaurarlas sin Discovery."
            )
        else:
            success("Integraciones core cargadas (Historial, Logbook, Energía, Backup…).")
        menu_options(
            "Revisión Integraciones Nativas",
            [
                (
                    "1",
                    "Restaurar integraciones core sin Discovery - "
                    "Recupera Historial, Logbook, Energía y Backup",
                ),
                (
                    "2",
                    "Reparar registro HA (Fix KeyError discovery_keys) - "
                    "Soluciona integraciones que no aparecen",
                ),
                ("", ""),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                if not status.core_missing:
                    info("Las integraciones core ya están cargadas. No se requieren cambios.")
                    continue
                warning(
                    f"Se añadirán: {', '.join(status.core_missing)} "
                    "(sin dhcp/ssdp/zeroconf/usb/bluetooth). "
                    "Backup .bak.horus.core y reinicio de HA."
                )
                if confirm("¿Restaurar integraciones core y reiniciar HA?", default=True):
                    with working("Escribiendo configuration.yaml y reiniciando HA…"):
                        success(api.restore_ha_core_integrations(restart=True))
                    break
            elif op == "2":
                warning(
                    "Esta reparación añade discovery_keys faltantes al registro de HA. "
                    "Soluciona integraciones que no aparecen."
                )
                if confirm("¿Reparar registro de integraciones y reiniciar HA?", default=True):
                    with working("Reparando schema de core.config_entries…"):
                        success(api.repair_ha_config_entries())
                    with working("Reiniciando Home Assistant para aplicar cambios…"):
                        success(api.restart_ha())
                    break
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_ha_integrations(api: HasControllerAPI) -> None:
    while True:
        section("Gestor de Integraciones")
        menu_options(
            "Gestor de Integraciones",
            [
                ("1", "plugin_service (conexion energy)"),
                ("2", "Admin Network (administrador de Redes)"),
                ("3", "Helper Manager (administrador de Auxiliares)"),
                ("4", "Z-Wave JS UI (panel lateral :8091)"),
                ("5", "Blueprint Manager (gestor de planos)"),
                ("6", "HACS (Home Assistant Community Store)"),
                ("7", "Nexxo LED Manager (gestor de LEDs)"),
                ("8", "Camera Gallery Card (galería de cámaras en Lovelace, sin HACS)"),
                ("", ""),
                (
                    "9",
                    "Revisión Integraciones Nativas - "
                    "Recupera Historial, Logbook, Energía y repara el registro de HA",
                ),
                ("", ""),
                ("10", "Reiniciar Home Assistant"),
                ("", ""),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                menu_plugin_service(api)
            elif op == "2":
                menu_admin_network(api)
            elif op == "3":
                menu_helper_manager(api)
            elif op == "4":
                menu_zwave_panel(api)
            elif op == "5":
                menu_blueprint_manager(api)
            elif op == "6":
                menu_hacs(api)
            elif op == "7":
                menu_nexxo_led(api)
            elif op == "8":
                menu_camera_gallery(api)
            elif op == "9":
                menu_ha_native_integrations(api)
            elif op == "10":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except ValidationError as exc:
            error(str(exc))
        except HasApiError as exc:
            error(str(exc))


def menu_ha_admin(api: HasControllerAPI) -> None:
    while True:
        section("Home Assistant")
        menu_options(
            "Administrar Home Assistant",
            [
                ("1", "Usuarios (crear / editar / eliminar / Owner / Personas)"),
                ("2", "Configuración HTTP, Proxy y Discovery"),
                ("3", "Gestor de Integraciones (energy, red, auxiliares, zwave)"),
                ("4", "Actualizar Home Assistant + Z-Wave JS UI (versiones validadas)"),
                ("5", "Correcciones de seguridad (SSH, proxy, panel, parches)"),
                ("", ""),
                ("0", "Volver al menú principal"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        if op == "1":
            if _check_users_password():
                menu_ha_users(api)
        elif op == "2":
            menu_ha_configuration(api)
        elif op == "3":
            menu_ha_integrations(api)
        elif op == "4":
            from menus.ha_update import menu_ha_update

            menu_ha_update(api)
        elif op == "5":
            from menus.security import menu_security_hardening

            menu_security_hardening(api)
        else:
            warning("Opción no válida.")
