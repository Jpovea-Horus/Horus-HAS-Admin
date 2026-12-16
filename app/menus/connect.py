"""Flujo de conexión SSH."""

from __future__ import annotations

import os
from dataclasses import dataclass

from controller import HasControllerAPI
from exceptions import SSHConnectionError, ValidationError
from session_store import load_hosts, remember_host
from ssh_access_manager import SSH_KEY_BASENAME, find_local_nexxo_keypair
from ui import ask, ask_password, confirm, error, info, menu_options, section, success, warning, working


@dataclass
class ConnectMemory:
    host_input: str = ""
    user: str = "root"
    password: str = ""
    use_cloudflare: bool = False
    auth_mode: str = "password"  # password | key
    key_path: str = ""


memory = ConnectMemory()


def clear_connect_memory() -> None:
    """Borra credenciales en memoria para forzar un nuevo flujo de conexión."""
    memory.host_input = ""
    memory.user = "root"
    memory.password = ""
    memory.use_cloudflare = False
    memory.auth_mode = "password"
    memory.key_path = ""


def connect_flow(api: HasControllerAPI) -> bool:
    section("Conexión SSH al controlador")
    recent = load_hosts()
    opts = [
        ("1", "Local (LAN / IP directa)"),
        ("2", "Remota (Cloudflare Tunnel)"),
    ]
    if recent:
        opts.append(("H", "Elegir host reciente"))
    if memory.host_input and (
        memory.password or (memory.auth_mode == "key" and memory.key_path)
    ):
        opts.append(("C", "Reconectar último (mismas credenciales)"))
    opts.extend([("R", "Refrescar"), ("0", "Salir")])
    menu_options("Tipo de conexión", opts)
    conn_type = ask("Opción", default="1").upper()

    if conn_type == "0":
        return False
    if conn_type == "R":
        return connect_flow(api)

    if conn_type == "C" and memory.host_input and (
        memory.password or (memory.auth_mode == "key" and memory.key_path)
    ):
        return _do_connect(
            api,
            memory.user,
            memory.host_input,
            memory.password,
            memory.use_cloudflare,
            key_path=memory.key_path if memory.auth_mode == "key" else "",
        )

    use_cloudflare = False
    host = ""
    user = "root"

    if conn_type == "H" and recent:
        menu_options(
            "Hosts recientes",
            [
                (
                    str(i),
                    f"{h.get('user', 'root')}@{h['host']} "
                    f"({'CF' if h.get('use_cloudflare') else 'LAN'})",
                )
                for i, h in enumerate(recent, 1)
            ],
        )
        raw = ask("Número")
        try:
            idx = int(raw) - 1
        except ValueError:
            error("Número inválido.")
            return False
        if idx < 0 or idx >= len(recent):
            error("Fuera de rango.")
            return False
        picked = recent[idx]
        host = str(picked["host"])
        user = str(picked.get("user") or "root")
        use_cloudflare = bool(picked.get("use_cloudflare"))
        info(f"Host: {user}@{host}")
    elif conn_type == "2":
        use_cloudflare = True
        info("Requiere cloudflared en el PATH (Access SSH).")
        info("Hostname completo: ssh-xx00.rhorus.com")
        host = ask("Hostname / ID del túnel SSH (o 4 últimos MAC)")
        if not host:
            error("Debe indicar un hostname o ID.")
            return False

        # Feedback inmediato si se usan 4 dígitos
        if len(host.strip()) == 4 and all(c.lower() in "0123456789abcdef" for c in host.strip()):
            from ssh_client import resolve_cloudflare_hostname
            host = resolve_cloudflare_hostname(host)
            info(f"Hostname generado: [bold]{host}[/bold]")

        user = ask("Usuario", default="root")
    else:
        host = ask("IP del controlador", default=memory.host_input if not memory.use_cloudflare else "")
        if not host:
            error("Debe indicar la IP del controlador.")
            return False
        user = ask("Usuario", default=memory.user or "root")

    return _auth_and_connect(api, user, host, use_cloudflare)


def _local_key_if_any() -> str:
    try:
        priv, _pub = find_local_nexxo_keypair()
        return priv
    except ValidationError:
        return ""


def _auth_and_connect(
    api: HasControllerAPI,
    user: str,
    host: str,
    use_cloudflare: bool,
) -> bool:
    key_path = _local_key_if_any()
    auth_mode = "password"
    password = ""
    passphrase = None

    if key_path:
        info(f"Llave local detectada: {key_path}")
        menu_options(
            "Autenticación",
            [
                ("1", "Usar contraseña"),
                ("2", f"Usar llave SSH {SSH_KEY_BASENAME} (recomendado)"),
            ],
        )
        choice = ask("Opción", default="1")
        if choice == "2":
            auth_mode = "key"
            if confirm("¿La llave tiene passphrase?", default=False):
                passphrase = ask_password("Passphrase de la llave")
            ok = _do_connect(
                api,
                user,
                host,
                "",
                use_cloudflare,
                key_path=key_path,
                key_passphrase=passphrase,
            )
            if ok:
                return True
            warning(
                "Falló el login con llave. El controlador no se modificó. "
                "Puede reintentar con contraseña."
            )
            if not confirm("¿Intentar con contraseña?", default=True):
                return False
            auth_mode = "password"

    password = ask_password("Contraseña SSH")
    if not password:
        error("Contraseña vacía.")
        return False
    return _do_connect(
        api,
        user,
        host,
        password,
        use_cloudflare,
        key_path="" if auth_mode == "password" else key_path,
    )


def _do_connect(
    api: HasControllerAPI,
    user: str,
    host: str,
    password: str,
    use_cloudflare: bool,
    key_path: str = "",
    key_passphrase: str | None = None,
) -> bool:
    using_key = bool(key_path and os.path.isfile(key_path))
    message = (
        f"Conectando a {host} vía Cloudflare Access (puede abrir el navegador para login)…"
        if use_cloudflare
        else f"Conectando a {user}@{host}…"
    )
    if using_key:
        message = message.rstrip("…") + " (llave SSH)…"
    try:
        with working(message):
            session = api.connect(
                user,
                host,
                password,
                use_cloudflare=use_cloudflare,
                key_path=key_path if using_key else None,
                key_passphrase=key_passphrase if using_key else None,
            )
        mode = "Cloudflare" if use_cloudflare else "LAN"
        auth = "llave" if using_key else "password"
        success(
            f"Conectado ({mode}, {auth}) como [bold]{session.remote_user}[/bold] en {session.host}"
        )
        if not session.has_sudo and session.remote_user != "root":
            warning("Sin privilegios sudo. Algunas operaciones de red pueden fallar.")
        memory.host_input = host
        memory.user = user
        memory.password = password if not using_key else ""
        memory.use_cloudflare = use_cloudflare
        memory.auth_mode = "key" if using_key else "password"
        memory.key_path = key_path if using_key else ""
        remember_host(host, user, use_cloudflare)
        return True
    except SSHConnectionError as exc:
        error(str(exc))
        return False


def reconnect_or_prompt(api: HasControllerAPI) -> bool:
    if memory.host_input and (
        memory.password or (memory.auth_mode == "key" and memory.key_path)
    ):
        if _do_connect(
            api,
            memory.user,
            memory.host_input,
            memory.password,
            memory.use_cloudflare,
            key_path=memory.key_path if memory.auth_mode == "key" else "",
        ):
            return True
        warning("Falló la reconexión automática.")
    if confirm("¿Abrir flujo de conexión?", default=True):
        return connect_flow(api)
    return False
