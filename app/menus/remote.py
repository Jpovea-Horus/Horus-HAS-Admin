"""ZeroTier, Cloudflare, celular y MQTT."""

from __future__ import annotations

from controller import HasControllerAPI
from exceptions import HasApiError
from ui import (
    ask,
    confirm,
    console,
    error,
    info,
    menu_options,
    panel_cellular,
    panel_clock,
    panel_cloudflare,
    panel_debian_repair,
    panel_mqtt_diagnostic,
    panel_self_heal,
    panel_zerotier,
    section,
    success,
    warning,
    working,
)


def menu_cloudflare_remote(api: HasControllerAPI) -> None:
    while True:
        section("Cloudflare Tunnel (Remoto)")
        with working("Verificando Cloudflare Tunnel…"):
            status = api.get_cloudflare_status()
        panel_cloudflare(status)

        opts = [("1", "Actualizar estado")]
        if not status.installed:
            opts.append(("2", "Instalar cloudflared"))
        else:
            opts.append(("2", "Actualizar cloudflared (apt)"))
            opts.append(("3", "Eliminar cloudflared (Uninstall)"))
        opts.append(("4", "Aplicar trusted_proxies en HA (evitar error 400)"))
        opts.append(("", ""))
        opts.append(("0", "Volver"))

        menu_options("Acciones Cloudflare", opts)
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                continue
            if op == "2" and not status.installed:
                warning(
                    "Se instalará cloudflared y se escribirán trusted_proxies en "
                    ".storage/http (stable, no pending). Home Assistant se reiniciará."
                )
                if confirm("¿Desea instalar cloudflared en el controlador?", default=False):
                    with working("Instalando cloudflared y aplicando trusted_proxies…"):
                        success(api.install_cloudflare())
            elif op == "2" and status.installed:
                warning(
                    "Se actualizará cloudflared desde el repo oficial de Cloudflare "
                    "(apt) y se reiniciará el servicio si está activo. "
                    "El túnel puede interrumpirse unos segundos."
                )
                if confirm("¿Actualizar cloudflared en el controlador?", default=True):
                    with working("Actualizando cloudflared…"):
                        success(api.update_cloudflare())
            elif op == "3" and status.installed:
                if confirm("¿Desea eliminar cloudflared del controlador?", default=False):
                    with working("Eliminando cloudflared…"):
                        success(api.remove_cloudflare())
            elif op == "4":
                warning(
                    "Se escribirá use_x_forwarded_for + 127.0.0.1/::1 en stable "
                    "y se reiniciará HA. No hace falta entrar a la UI."
                )
                if confirm("¿Aplicar trusted_proxies y reiniciar Home Assistant?", default=True):
                    with working("Escribiendo .storage/http y reiniciando HA…"):
                        success(api.ensure_ha_trusted_proxies(restart=True))
            else:
                warning("Opción no válida.")
        except Exception as exc:
            error(str(exc))

def menu_zerotier(api: HasControllerAPI) -> None:
    section("ZeroTier")
    with working("Verificando ZeroTier…"):
        zt = api.check_zerotier()
    panel_zerotier(zt)

    if not zt.installed:
        if confirm("¿Desea instalar ZeroTier?", default=False):
            try:
                with working("Iniciando instalación de ZeroTier…"):
                    api.install_zerotier()
                success("ZeroTier instalado correctamente.")
                with working("Verificando ZeroTier…"):
                    zt = api.check_zerotier()
                panel_zerotier(zt)
            except HasApiError as exc:
                error(f"Fallo en la instalación: {exc}")
                return

    if not zt.installed:
        return

    menu_options(
        "Opciones ZeroTier",
        [
            ("1", "Unirse a una red"),
            ("2", "Salir de una red"),
            ("3", "Ver información de redes"),
            ("", ""),
            ("0", "Volver"),
        ],
    )
    op = ask("Opción")
    try:
        if op == "1":
            nwid = ask("Ingrese el Network ID (16 caracteres)")
            if len(nwid) != 16:
                warning("El Network ID debe tener exactamente 16 caracteres.")
                return
            with working(f"Uniéndose a la red {nwid}…"):
                api.join_zerotier_network(nwid)
            success("Petición de unión enviada. Recuerde autorizar el nodo en el panel de ZeroTier.")
        elif op == "2":
            if zt.networks:
                menu_options(
                    "Redes unidas",
                    [(str(i), f"{n.nwid} {n.name} {n.ip}") for i, n in enumerate(zt.networks, 1)],
                )
                raw = ask("Número o Network ID")
                nwid = raw
                if raw.isdigit():
                    idx = int(raw) - 1
                    if 0 <= idx < len(zt.networks):
                        nwid = zt.networks[idx].nwid
                if len(nwid) != 16:
                    warning("Network ID inválido.")
                    return
            else:
                nwid = ask("Network ID (16 caracteres)")
                if len(nwid) != 16:
                    warning("El Network ID debe tener exactamente 16 caracteres.")
                    return
            if confirm(f"¿Salir de la red {nwid}?", default=False):
                with working("Saliendo de la red ZeroTier…"):
                    success(api.leave_zerotier_network(nwid))
        elif op == "3":
            with working("Verificando ZeroTier…"):
                zt = api.check_zerotier()
            panel_zerotier(zt)
    except HasApiError as exc:
        error(str(exc))


def menu_cellular(api: HasControllerAPI) -> None:
    while True:
        section("MÓDULO CELULAR / LTE")
        with working("Verificando módulo celular…"):
            status = api.get_cellular_status()
        panel_cellular(status)

        menu_options(
            "Acciones Celular",
            [
                ("1", "Dar de baja al servicio (stop + disable)"),
                ("2", "Reactivar servicio (enable + start)"),
                ("", ""),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        try:
            if op == "1":
                if not status.is_active and not status.is_enabled:
                    info("El servicio ya está de baja. No se requiere acción.")
                    continue
                warning(
                    "Se detendrá cellular.service y se quitará del arranque automático "
                    "(como en el informe ZW855)."
                )
                if confirm("¿Dar de baja al servicio celular?", default=False):
                    with working("Dando de baja cellular.service…"):
                        success(api.take_down_cellular_service())
            elif op == "2":
                if status.is_active and status.is_enabled:
                    info("El servicio ya está activo y habilitado.")
                    continue
                if confirm("¿Habilitar e iniciar cellular.service?", default=False):
                    with working("Reactivando cellular.service…"):
                        success(api.bring_up_cellular_service())
            else:
                warning("Opción no válida.")
        except HasApiError as exc:
            error(str(exc))


def menu_mqtt(api: HasControllerAPI) -> None:
    while True:
        section("Conexión MQTT — Z-Wave JS UI")
        try:
            with working("Ejecutando diagnóstico MQTT (runbook Horus)…"):
                status = api.get_mqtt_diagnostic()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_mqtt_diagnostic(status)
        menu_options(
            "Acciones MQTT",
            [
                ("1", "Actualizar diagnóstico"),
                ("2", "Deshabilitar módulo MQTT (backup + reinicio)"),
                ("", ""),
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
                if status.recommended_action == "none_already_disabled":
                    info(status.action_detail or "MQTT ya está deshabilitado.")
                    continue
                if (
                    status.recommended_action == "none_no_errors"
                    and status.mqtt_disabled is not False
                ):
                    info(status.action_detail or "No se requiere acción.")
                    continue
                if status.recommended_action == "restart_required":
                    warning(status.action_detail)
                    if confirm(f"¿Reiniciar {status.service_name} ahora?", default=True):
                        with working("Reiniciando servicio…"):
                            success(api.restart_mqtt_zwave_service())
                        with working("Ejecutando diagnóstico MQTT…"):
                            status = api.get_mqtt_diagnostic()
                        panel_mqtt_diagnostic(status)
                    continue
                if status.recommended_action == "audit_auth":
                    error(status.action_detail)
                    warning("El runbook indica NO apagar MQTT si el puerto 1883 está activo.")
                    continue
                if status.recommended_action == "verify_ha_first":
                    warning(status.action_detail)
                    if not confirm(
                        "¿Continuar de todos modos con la deshabilitación de MQTT?",
                        default=False,
                    ):
                        continue
                elif status.recommended_action != "disable_mqtt":
                    warning(status.action_detail or "Revise el diagnóstico antes de continuar.")
                    if not confirm("¿Aplicar deshabilitación de MQTT de todos modos?", default=False):
                        continue
                else:
                    warning(
                        "Se creará backup de settings.json, se pondrá mqtt.disabled=true "
                        "y se reiniciará zwave-ui.service."
                    )
                    if not confirm("¿Deshabilitar módulo MQTT?", default=False):
                        continue

                with working("Aplicando corrección…"):
                    success(api.disable_mqtt_zwave())
                with working("Actualizando diagnóstico post-corrección…"):
                    status = api.get_mqtt_diagnostic()
                panel_mqtt_diagnostic(status)
            else:
                warning("Opción no válida.")
        except HasApiError as exc:
            error(str(exc))


def menu_remote_connection(api: HasControllerAPI) -> None:
    while True:
        section("Consultar Conexión Remota")
        menu_options(
            "Conexión Remota",
            [
                ("1", "Consultar ZeroTier"),
                ("2", "Consultar Cloudflare (Remoto)"),
                ("", ""),
                ("0", "Volver al menú principal"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        if op == "1":
            menu_zerotier(api)
            ask("Pulse Enter para volver")
        elif op == "2":
            menu_cloudflare_remote(api)
        else:
            warning("Opción no válida.")


def menu_debian_apt_venv_repair(api: HasControllerAPI) -> None:
    """Corrección paso a paso: APT mirrors + python3-venv (Debian 11)."""
    from rich.panel import Panel

    while True:
        section("Corrección: APT + Python venv (Debian 11)")
        try:
            with working("Analizando APT / venv…"):
                status = api.get_debian_repair_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_debian_repair(status)
        if status.needs_repair:
            warning("Se recomienda ejecutar los pasos 1→6 en orden.")
        elif status.venv_works:
            success("venv OK: no hace falta reparar por este motivo.")

        menu_options(
            "Pasos de reparación",
            [
                ("D", "Paso 0: Diagnosticar (venv + OS + sources)"),
                ("", ""),
                ("1", "Paso 1: Backup sources.list"),
                ("2", "Paso 2: Archive mirrors (sin security)"),
                ("3", "Paso 3: apt-get update (ignorar fechas)"),
                ("4", "Paso 4: Instalar pip stack (MAIN)"),
                ("5", "Paso 5: Instalar python3.9-venv (snapshot)"),
                ("6", "Paso 6: Verificar venv final"),
                ("", ""),
                ("9", "Ejecutar reparación completa (pasos 1→6)"),
                ("", ""),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción").upper()
        if op == "0":
            break
        try:
            if op == "9":
                if not status.is_debian11:
                    error("No es Debian 11 / bullseye; abortado.")
                    continue
                if status.venv_works:
                    info("venv ya funciona; no se ejecuta la reparación completa.")
                    continue
                warning(
                    "Reescribe /etc/apt/sources.list (solo archive, sin security) "
                    "e instala python3.9-venv desde snapshot.debian.org."
                )
                if not confirm("¿Ejecutar reparación completa?", default=False):
                    continue
                with working("Ejecutando pasos 1→6 (puede tardar varios minutos)…"):
                    result = api.run_debian_repair_full()
                console.print(
                    Panel(result, title="Logs reparación completa", border_style="green")
                )
                success("Reparación completa finalizada.")
                continue

            step_map = {
                "D": 0,
                "1": 1,
                "2": 2,
                "3": 3,
                "4": 4,
                "5": 5,
                "6": 6,
            }
            if op not in step_map:
                warning("Opción no válida.")
                continue

            step = step_map[op]
            if step >= 1:
                labels = {
                    1: "¿Hacer backup de sources.list?",
                    2: "¿Reescribir sources.list a archive.debian.org?",
                    3: "¿Ejecutar apt-get update?",
                    4: "¿Instalar python3-pip / setuptools / wheel?",
                    5: "¿Descargar e instalar python3.9-venv (.deb snapshot)?",
                    6: "¿Verificar python3 -m venv?",
                }
                # Pasos destructivos (2–5) piden confirmación explícita
                default_ok = step in (1, 6)
                if not confirm(labels[step], default=default_ok):
                    continue

            with working(f"Ejecutando paso {step}…"):
                result = api.run_debian_repair_step(step)
            console.print(
                Panel(result, title=f"Logs paso {step}", border_style="cyan")
            )
            if step == 6 and "VENV_OK" in result:
                success("venv reparado. Puede reinstalar Admin Network (host).")
        except HasApiError as exc:
            error(str(exc))


def menu_self_heal(api: HasControllerAPI) -> None:
    while True:
        section("HA / Z-Wave — Self-Heal")
        try:
            with working("Ejecutando diagnóstico HA / Z-Wave…"):
                status = api.get_self_heal_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_self_heal(status)
        menu_options(
            "Acciones Self-Heal",
            [
                ("1", "Actualizar diagnóstico"),
                ("2", "Aplicar reparación recomendada (auto)"),
                ("", ""),
                ("3", "Solo reiniciar servicio Z-Wave"),
                ("4", "Solo corregir URL Z-Wave → ws://127.0.0.1:3000"),
                ("5", "Reparar discovery_keys + reiniciar HA"),
                ("6", "Limpiar DB shm/wal + iniciar HA"),
                ("", ""),
                ("7", "Reiniciar Home Assistant"),
                ("", ""),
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
                if status.recommended_action in ("none", "review_manual"):
                    info(status.action_detail or "Nada que reparar automáticamente.")
                    continue
                if not confirm(
                    f"¿Aplicar '{status.recommended_action}' ({status.severity})?",
                    default=True,
                ):
                    continue
                with working("Aplicando reparación…"):
                    success(api.run_self_heal())
                with working("Ejecutando diagnóstico HA / Z-Wave…"):
                    status = api.get_self_heal_status()
                panel_self_heal(status)
            elif op == "3":
                if confirm("¿Reiniciar servicio Z-Wave?", default=True):
                    with working("Reiniciando servicio…"):
                        success(api.restart_zwave_service())
            elif op == "4":
                if confirm(
                    "¿Detener HA, fijar URL ws://127.0.0.1:3000 e iniciar?",
                    default=True,
                ):
                    with working("Corrigiendo URL…"):
                        success(api.fix_zwave_ws_url(restart=True))
            elif op == "5":
                if confirm("¿Reparar discovery_keys y reiniciar HA?", default=True):
                    with working("Reparando schema…"):
                        success(api.repair_ha_config_entries())
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            elif op == "6":
                warning(
                    "Se detendrá HA y se moverán solo -shm/-wal (con backup). "
                    "No se borra home-assistant_v2.db."
                )
                if confirm("¿Continuar?", default=False):
                    with working("Limpiando residuos DB…"):
                        success(api.clean_ha_db_wal(restart=True))
            elif op == "7":
                if confirm("¿Reiniciar Home Assistant?", default=False):
                    with working("Reiniciando Home Assistant (hasta 1 min)…"):
                        success(api.restart_ha())
            else:
                warning("Opción no válida.")
        except HasApiError as exc:
            error(str(exc))


def menu_clock(api: HasControllerAPI) -> None:
    """Revisión y corrección de la hora del controlador."""
    from rich.panel import Panel

    while True:
        section("Corrección: Reloj / NTP")
        try:
            with working("Leyendo hora del controlador…"):
                status = api.get_clock_status()
        except HasApiError as exc:
            error(str(exc))
            break

        panel_clock(status)
        if status.needs_fix:
            warning("La hora no está sincronizada o tiene desfase: se recomienda la opción 2.")
        else:
            success("Hora correcta y NTP sincronizado.")

        menu_options(
            "Acciones reloj",
            [
                ("1", "Actualizar estado"),
                ("2", "Corrección automática (NTP; si falla, hora de este PC)"),
                ("3", "Sincronizar solo por NTP (requiere internet)"),
                ("4", "Ajustar con la hora de este PC"),
                ("5", "Cambiar zona horaria"),
                ("", ""),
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
                if not confirm("¿Corregir la hora del controlador?", default=True):
                    continue
                with working("Sincronizando hora (hasta 30 s)…"):
                    result = api.auto_fix_clock()
                console.print(Panel(result, title="Corrección de hora", border_style="green"))
            elif op == "3":
                with working("Sincronizando por NTP (hasta 30 s)…"):
                    ok, out = api.sync_clock_ntp()
                console.print(
                    Panel(out, title="NTP", border_style="green" if ok else "yellow")
                )
                if ok:
                    success("Hora sincronizada por NTP.")
                else:
                    warning("NTP no sincronizó. Revise internet / UDP 123 o use la opción 4.")
            elif op == "4":
                warning("Se copiará la hora de este PC: verifique que la hora del PC sea correcta.")
                if confirm("¿Ajustar la hora del controlador con la de este PC?", default=True):
                    with working("Ajustando hora desde este PC…"):
                        success(api.set_clock_from_pc())
            elif op == "5":
                info("Ejemplos: America/Bogota, America/Lima, America/Mexico_City, America/Santiago")
                info("Nota: Home Assistant tiene su propia zona horaria en su configuración general.")
                tz = ask("Zona horaria", default=status.timezone or "America/Bogota")
                if tz and tz != status.timezone:
                    with working("Cambiando zona horaria…"):
                        success(api.set_timezone(tz))
            else:
                warning("Opción no válida.")
        except HasApiError as exc:
            error(str(exc))
        ask("Pulse Enter para continuar")


def menu_error_correction(api: HasControllerAPI) -> None:
    while True:
        section("Modo Corrección de errores")
        menu_options(
            "Corrección",
            [
                ("1", "Service cellular - Deshabilitar o reactivar el módulo LTE/4G"),
                ("2", "Conexión MQTT (Z-Wave JS UI) - Desactivar MQTT si solo se usa Z-Wave JS"),
                ("3", "APT + Python venv (Debian 11 / BND) - Reparar repositorios y entorno Python"),
                ("4", "HA / Z-Wave Self-Heal - Diagnóstico y reparación automática HA ↔ Z-Wave"),
                ("5", "Reparar registro HA (Fix Registry/Integraciones) - Soluciona errores en la base de datos de integraciones"),
                ("6", "Limpiar residuos de Base de Datos (Fix Historial) - Arregla historiales que no cargan"),
                ("7", "Reloj / NTP - Revisar y corregir la hora del controlador"),
                ("8", "HA Cloudflare 400 (trusted_proxies) - Corrige Bad Request al entrar por túnel"),
                ("9", "Panel Z-Wave JS UI (proxy /zwave-ui-proxy/) - Sustituye el túnel zwave-*"),
                ("10", "Panel Z-Wave JS UI (reinstalar) - Sube JS, proxy y zwave_ui_proxy:"),
                ("11", "Parche helper_manager (path-traversal) - Verifica _horus_safe_path e instala 1.4.1+"),
                ("12", "HA seguridad (mín. 2026.12.2) - Solo propone update si la versión actual es menor"),
                ("", ""),
                ("0", "Volver al menú principal"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        if op == "1":
            menu_cellular(api)
        elif op == "2":
            menu_mqtt(api)
        elif op == "3":
            menu_debian_apt_venv_repair(api)
        elif op == "4":
            menu_self_heal(api)
        elif op == "5":
            warning(
                "Esta reparación añade discovery_keys faltantes al registro de HA. "
                "Soluciona integraciones que no aparecen y errores de historial."
            )
            if confirm("¿Reparar registro de integraciones y reiniciar HA?", default=True):
                try:
                    with working("Reparando schema de core.config_entries…"):
                        success(api.repair_ha_config_entries())
                    with working("Reiniciando Home Assistant para aplicar cambios…"):
                        success(api.restart_ha())
                except HasApiError as exc:
                    error(str(exc))
        elif op == "6":
            warning(
                "Se detendrá HA y se moverán solo los archivos temporales de la DB (-shm/-wal). "
                "Esto suele arreglar historiales que no cargan sin borrar tus datos."
            )
            if confirm("¿Limpiar residuos de base de datos y reiniciar HA?", default=True):
                try:
                    with working("Limpiando residuos DB…"):
                        success(api.clean_ha_db_wal(restart=True))
                except HasApiError as exc:
                    error(str(exc))
        elif op == "7":
            menu_clock(api)
        elif op == "8":
            _fix_ha_cloudflare_400(api)
        elif op == "9":
            _fix_cloudflare_zwave_ingress(api)
        elif op == "10":
            _fix_zwave_panel_lan(api)
        elif op == "11":
            _fix_helper_manager_path_traversal(api)
        elif op == "12":
            _fix_ha_security_baseline(api)
        else:
            warning("Opción no válida.")


def _fix_ha_cloudflare_400(api: HasControllerAPI) -> None:
    """Error 400 Bad Request al abrir HA por Cloudflare (trusted_proxies)."""
    warning(
        "Se escribirá use_x_forwarded_for + trusted_proxies 127.0.0.1/32 y ::1/128 "
        "en .storage/http (stable). Detener HA antes de escribir evita que lo sobrescriba. "
        "JSON debe ir con comillas válidas (escritura vía Python remoto)."
    )
    if not confirm("¿Aplicar trusted_proxies y reiniciar Home Assistant?", default=True):
        return
    try:
        with working("Escribiendo .storage/http y reiniciando HA…"):
            success(api.ensure_ha_trusted_proxies(restart=True, force=True))
    except HasApiError as exc:
        error(str(exc))


def _fix_cloudflare_zwave_ingress(api: HasControllerAPI) -> None:
    """El túnel zwave-* ya no se crea. Instala el proxy dentro de HA."""
    warning(
        "El hostname zwave-<host>.rhorus.com no se vuelve a crear. "
        "El panel queda en /zwave-ui-panel y el iframe apunta a /zwave-ui-proxy/."
    )
    _fix_zwave_panel_lan(api)


def _fix_zwave_panel_lan(api: HasControllerAPI) -> None:
    """Sube el panel y el proxy inverso. No abre :8091 ni crea zwave-*."""
    from paths import get_local_zwave_panel_source

    default_local = get_local_zwave_panel_source()
    warning(
        "Se sube zwave-panel.js (iframe solo /zwave-ui-proxy/), "
        "custom_components/zwave_ui_proxy y zwave_ui_proxy: en configuration.yaml. "
        "El query del JS pasa a ?v=4. Reinicie HA para cargar la integración."
    )
    info(f"Fuente local por defecto: {default_local or '(no encontrada)'}")
    local = ask(
        "Ruta local panel_zwave_js_ui o zwave-panel.js",
        default=default_local or "",
    )
    if not local:
        warning("Ruta vacía: cancelado.")
        return
    restart = confirm("¿Reiniciar HA tras instalar el panel (recomendado)?", default=True)
    if not confirm(f"¿Subir e instalar panel desde '{local}'?", default=True):
        return
    try:
        with working("Instalando panel Z-Wave JS UI…"):
            success(api.install_zwave_panel(local, restart=restart))
    except Exception as exc:
        error(str(exc))


def _fix_helper_manager_path_traversal(api: HasControllerAPI) -> None:
    """Parche seguridad: path traversal en helper_manager/views.py."""
    from paths import get_local_helper_manager_patched_source

    try:
        with working("Verificando parche path-traversal en helper_manager…"):
            ok, detail = api.helper_manager_has_path_traversal_patch()
    except HasApiError as exc:
        error(str(exc))
        return

    if ok:
        success(detail)
        if not confirm("¿Reinstalar de todos modos desde la copia local parchada?", default=False):
            return
    else:
        warning(detail)
        warning(
            "Sin _horus_safe_path un path manipulado puede leer/escribir fuera del "
            "directorio permitido del helper. Se recomienda instalar helper_manager 1.4.1+ parchado."
        )

    default_local = get_local_helper_manager_patched_source()
    info(f"Fuente local parchada: {default_local or '(no encontrada)'}")
    local = ask("Ruta local helper_manager parchado", default=default_local or "")
    if not local:
        warning("Ruta vacía: cancelado.")
        return
    if not confirm(f"¿Subir '{local}' → custom_components/helper_manager?", default=True):
        return
    try:
        with working("Instalando helper_manager parchado…"):
            success(api.install_helper_manager(local, replace=True))
        with working("Reverificando parche…"):
            ok2, detail2 = api.helper_manager_has_path_traversal_patch()
        if ok2:
            success(detail2)
        else:
            error(detail2)
        if confirm("¿Reiniciar Home Assistant ahora?", default=True):
            with working("Reiniciando Home Assistant…"):
                success(api.restart_ha())
    except Exception as exc:
        error(str(exc))


def _parse_ha_version_tuple(version: str) -> tuple[int, ...] | None:
    raw = (version or "").strip()
    if not raw:
        return None
    parts: list[int] = []
    for piece in raw.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts) if parts else None


def _fix_ha_security_baseline(api: HasControllerAPI) -> None:
    """Solo propone actualizar HA si está bajo el mínimo de seguridad 2026.12.2."""
    from ha_profiles import load_profiles
    from menus.ha_update import _run_profile, _show_status

    min_secure = (2026, 12, 2)
    min_label = "2026.12.2"
    try:
        with working("Leyendo versión HA / Z-Wave del controlador…"):
            st = api.get_ha_update_status()
    except HasApiError as exc:
        error(str(exc))
        return

    _show_status(st)
    current = _parse_ha_version_tuple(st.ha_version)
    if current is None:
        warning("No se pudo parsear la versión de HA. Revise el compose/contenedor.")
        return
    if current >= min_secure:
        success(
            f"HA {st.ha_version} cumple el mínimo de seguridad ({min_label}). "
            "No hace falta actualizar solo por este motivo."
        )
        return

    warning(
        f"HA {st.ha_version} < {min_label}. Se recomienda el perfil de seguridad "
        f"(mitiga riesgo orjson/CVE). Solo se actualiza si usted lo confirma."
    )
    if not confirm(
        "¿Continuar al flujo de update 2026.12.2 + Z-Wave JS UI 11.28.0?",
        default=False,
    ):
        info("Omitido. Puede hacerlo luego en el menú de actualización HA.")
        return

    profiles = [p for p in load_profiles() if p.ha == min_label]
    if not profiles:
        profiles = [p for p in load_profiles() if p.id.startswith("ha-2026.12.2")]
    if not profiles:
        error("No hay perfil 2026.12.2 en el catálogo local.")
        return
    try:
        _run_profile(api, profiles[0], st)
    except Exception as exc:
        error(str(exc))
