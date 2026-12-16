"""Correcciones de seguridad (separadas del modo Corrección de errores)."""

from __future__ import annotations

from controller import HasControllerAPI
from exceptions import HasApiError, SSHConnectionError, ValidationError
from ssh_access_manager import (
    SSH_KEY_BASENAME,
    default_key_candidates,
    find_local_nexxo_keypair,
    pubkey_fingerprint,
    read_pubkey_line,
)
from ui import (
    ask,
    ask_password,
    confirm,
    error,
    info,
    menu_options,
    section,
    success,
    warning,
    working,
)


def menu_security_hardening(api: HasControllerAPI) -> None:
    while True:
        section("Correcciones de seguridad")
        menu_options(
            "Seguridad",
            [
                ("1", "Llave SSH id_ed25519_nexxo - Solo AÑADE pubkey (password intacta)"),
                ("2", "HA Cloudflare 400 (trusted_proxies)"),
                ("3", "Panel Z-Wave JS UI (proxy; no crea zwave-*)"),
                ("4", "Panel Z-Wave JS UI (reinstalar proxy)"),
                ("5", "Parche helper_manager (path-traversal)"),
                ("6", "HA seguridad (mín. 2026.12.2)"),
                ("7", "Estado rápido de seguridad (solo lectura)"),
                ("", ""),
                ("0", "Volver"),
            ],
        )
        op = ask("Opción")
        if op == "0":
            break
        if op == "1":
            _menu_ssh_key(api)
        elif op == "2":
            from menus.remote import _fix_ha_cloudflare_400

            _fix_ha_cloudflare_400(api)
        elif op == "3":
            from menus.remote import _fix_cloudflare_zwave_ingress

            _fix_cloudflare_zwave_ingress(api)
        elif op == "4":
            from menus.remote import _fix_zwave_panel_lan

            _fix_zwave_panel_lan(api)
        elif op == "5":
            from menus.remote import _fix_helper_manager_path_traversal

            _fix_helper_manager_path_traversal(api)
        elif op == "6":
            from menus.remote import _fix_ha_security_baseline

            _fix_ha_security_baseline(api)
        elif op == "7":
            _show_security_status(api)
            ask("Pulse Enter para continuar")
        else:
            warning("Opción no válida.")


def _warn_ssh_key_banner() -> None:
    warning("═══ RIESGO SSH — LEA ANTES DE CONTINUAR ═══")
    warning("Esta opción SOLO AÑADE la clave pública a authorized_keys.")
    warning("NO desactiva la contraseña SSH (PasswordAuthentication).")
    warning("NO borra ni sustituye authorized_keys (solo append + backup).")
    warning(
        "Un error aquí NO debería cortar el acceso por password; "
        "aun así revise fingerprint y usuario destino."
    )
    warning(
        "NUNCA use esta app para desactivar PasswordAuthentication "
        "ni editar sshd_config en el controlador."
    )
    info(
        "Si pierde la llave en el PC, siga entrando con contraseña. "
        "La sesión actual del Gestor no se cierra durante la prueba."
    )


def _menu_ssh_key(api: HasControllerAPI) -> None:
    section("Llave SSH id_ed25519_nexxo")
    _warn_ssh_key_banner()
    if not confirm(
        "¿He leído los avisos y quiero continuar con la revisión de la llave?",
        default=False,
    ):
        info("Cancelado. No se modificó nada en el controlador.")
        return

    hint = ""
    try:
        priv, pub = find_local_nexxo_keypair()
    except ValidationError:
        info("Candidatos: " + " | ".join(default_key_candidates()))
        hint = ask(
            f"Ruta a {SSH_KEY_BASENAME} o {SSH_KEY_BASENAME}.pub",
            default=default_key_candidates()[0],
        )
        try:
            priv, pub = find_local_nexxo_keypair(hint)
        except ValidationError as exc:
            error(str(exc))
            return

    session = api.session
    session_user = (session.remote_user if session else "") or api.ssh.user
    has_sudo = bool(session and session.has_sudo)

    target = session_user
    info(f"Usuario de la sesión actual: {session_user}")
    if has_sudo or session_user == "root":
        alt = ask(
            "Usuario destino en authorized_keys (sesión / root / cat)",
            default=session_user,
        ).strip()
        if alt:
            target = alt
    else:
        info(f"Sin sudo: solo se puede escribir authorized_keys de '{session_user}'.")

    try:
        with working("Leyendo estado local y remoto…"):
            st = api.get_ssh_key_status(
                target_user=target,
                private_hint=priv,
                pub_path=pub,
            )
    except HasApiError as exc:
        error(str(exc))
        return

    fp = st.fingerprint or pubkey_fingerprint(st.pubkey_line or read_pubkey_line(pub))
    info(f"Llave local: {st.local_private or priv}")
    info(f"Pública:     {st.local_public or pub}")
    info(f"Fingerprint: {fp or '(no calculado)'}")
    info(f"Remoto:      {st.authorized_keys_path} (existe={st.authorized_keys_exists})")
    if st.pubkey_already_present:
        success("La pubkey ya está en authorized_keys. No hace falta escribir.")
        if confirm("¿Probar login con la llave en una sesión aparte?", default=True):
            _probe_key_login(api, target, priv)
        return

    if st.error and not st.local_found:
        error(st.error)
        return

    warning(f"Se añadirá UNA línea a {st.authorized_keys_path} del usuario '{target}'.")
    warning("La autenticación por contraseña seguirá igual. No se toca sshd_config.")
    if not confirm(
        f"¿Añadir esta clave (fingerprint {fp or '?'}) a authorized_keys de '{target}'? "
        "(password seguirá funcionando)",
        default=False,
    ):
        info("Cancelado. No se escribió nada.")
        return
    if not confirm(
        "Confirmación final: ¿append idempotente + backup .bak.horus.*? "
        "Escriba solo si el fingerprint y el usuario son correctos.",
        default=False,
    ):
        info("Cancelado. No se escribió nada.")
        return

    try:
        with working("Backup + append de authorized_keys…"):
            msg = api.install_ssh_pubkey(st.local_public or pub, target_user=target)
        success(msg)
    except (HasApiError, ValidationError) as exc:
        error(str(exc))
        warning("Password SSH no se modificó. La sesión actual sigue abierta.")
        return

    if confirm("¿Probar login con la llave ahora (sesión aparte)?", default=True):
        _probe_key_login(api, target, priv)
    info(
        "Para conectar desde el Gestor con esta llave: al conectar elija "
        f"'Usar llave SSH' si aparece {SSH_KEY_BASENAME}."
    )


def _probe_key_login(api: HasControllerAPI, user: str, key_path: str) -> None:
    host = api.ssh.host
    use_cf = api.ssh.use_cloudflare
    passphrase = None
    try:
        with working("Probando login con llave (sesión aparte)…"):
            msg = api.test_ssh_key_login(
                user=user,
                host=host,
                key_path=key_path,
                use_cloudflare=use_cf,
                key_passphrase=passphrase,
            )
        success(msg)
    except SSHConnectionError as exc:
        if "passphrase" in str(exc).lower():
            passphrase = ask_password("Passphrase de la llave (vacío = ninguna)")
            try:
                with working("Reintentando login con passphrase…"):
                    msg = api.test_ssh_key_login(
                        user=user,
                        host=host,
                        key_path=key_path,
                        use_cloudflare=use_cf,
                        key_passphrase=passphrase or None,
                    )
                success(msg)
                return
            except SSHConnectionError as exc2:
                error(str(exc2))
        else:
            error(str(exc))
        warning(
            "La prueba con llave falló. El acceso por password sigue disponible. "
            "No se revirtió el append (es idempotente)."
        )


def _show_security_status(api: HasControllerAPI) -> None:
    section("Estado rápido de seguridad")
    session = api.session
    if session:
        info(
            f"SSH sesión: {session.remote_user}@{session.host} · "
            f"sudo={'sí' if session.has_sudo else 'NO'}"
        )
    try:
        with working("Llave SSH…"):
            st = api.get_ssh_key_status()
        if st.local_found:
            flag = "presente" if st.pubkey_already_present else "AUSENTE en remoto"
            info(f"Pubkey {SSH_KEY_BASENAME}: local OK · remoto {flag} ({st.fingerprint})")
        else:
            warning(st.error or f"Sin {SSH_KEY_BASENAME} local")
    except HasApiError as exc:
        warning(f"Llave SSH: {exc}")

    try:
        with working("trusted_proxies / Cloudflare…"):
            cf = api.get_cloudflare_status()
        (success if cf.ha_proxy_ok else warning)(
            f"HA proxy/trusted_proxies: {cf.ha_proxy_detail or ('OK' if cf.ha_proxy_ok else 'revisar')}"
        )
        info(f"Z-Wave túnel: {cf.zwave_ingress_detail or 'el panel usa /zwave-ui-proxy/'}")
        if cf.installed:
            info(f"cloudflared: {cf.version or 'instalado'} · túneles={len(cf.running_tunnels)}")
        else:
            warning("cloudflared no instalado")
    except HasApiError as exc:
        warning(f"Cloudflare: {exc}")

    try:
        with working("helper_manager path-traversal…"):
            ok, detail = api.helper_manager_has_path_traversal_patch()
        (success if ok else warning)(detail)
    except HasApiError as exc:
        warning(f"helper_manager: {exc}")

    try:
        with working("Versión HA…"):
            hu = api.get_ha_update_status()
        ver = hu.ha_version or "?"
        info(f"HA Core: {ver}")
    except HasApiError as exc:
        warning(f"HA versión: {exc}")
