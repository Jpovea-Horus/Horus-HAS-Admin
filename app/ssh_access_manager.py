"""Gestión segura de llave SSH en el controlador (solo append a authorized_keys).

Nunca toca sshd_config ni PasswordAuthentication.
Nunca trunca ni reemplaza authorized_keys: solo backup + append idempotente.
"""

from __future__ import annotations

import base64
import hashlib
import os
import shlex
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

from exceptions import SSHCommandError, SSHConnectionError, ValidationError
from paths import USER_DATA_DIR

if TYPE_CHECKING:
    from ssh_client import SSHClient

SSH_KEY_BASENAME = "id_ed25519_nexxo"


@dataclass
class SshKeyStatus:
    """Estado local + remoto de la llave Nexxo (solo lectura / preflight)."""

    local_private: str = ""
    local_public: str = ""
    local_found: bool = False
    fingerprint: str = ""
    pubkey_line: str = ""
    session_user: str = ""
    target_user: str = ""
    authorized_keys_path: str = ""
    authorized_keys_exists: bool = False
    pubkey_already_present: bool = False
    has_sudo: bool = False
    error: str = ""


def default_key_candidates() -> list[str]:
    """Rutas candidatas (sin .pub) en orden de preferencia."""
    return [
        os.path.join(os.path.expanduser("~"), ".ssh", SSH_KEY_BASENAME),
        os.path.join(USER_DATA_DIR, "ssh", SSH_KEY_BASENAME),
    ]


def find_local_nexxo_keypair(
    private_hint: str = "",
) -> tuple[str, str]:
    """Devuelve (private, public). Lanza ValidationError si no hay par usable."""
    candidates: list[str] = []
    hint = (private_hint or "").strip()
    if hint:
        if hint.endswith(".pub"):
            hint = hint[:-4]
        candidates.append(hint)
    candidates.extend(default_key_candidates())

    seen: set[str] = set()
    for priv in candidates:
        key = os.path.normcase(os.path.normpath(priv))
        if key in seen:
            continue
        seen.add(key)
        pub = priv + ".pub"
        if os.path.isfile(priv) and os.path.isfile(pub):
            return priv, pub
    raise ValidationError(
        f"No se encontró el par {SSH_KEY_BASENAME} / {SSH_KEY_BASENAME}.pub. "
        "Ubíquelo en %USERPROFILE%\\.ssh\\ o indique la ruta."
    )


def read_pubkey_line(pub_path: str) -> str:
    raw = open(pub_path, encoding="utf-8", errors="replace").read().strip()
    if not raw:
        raise ValidationError(f"Archivo público vacío: {pub_path}")
    line = raw.splitlines()[0].strip()
    parts = line.split()
    if len(parts) < 2 or not parts[0].startswith("ssh-"):
        raise ValidationError(
            f"Formato .pub no reconocido (se espera 'ssh-ed25519 AAAA…'): {pub_path}"
        )
    return line


def pubkey_fingerprint(pubkey_line: str) -> str:
    """Fingerprint SHA256 estilo OpenSSH (sin padding)."""
    parts = pubkey_line.split()
    if len(parts) < 2:
        return ""
    try:
        blob = base64.b64decode(parts[1])
    except Exception:
        return ""
    digest = hashlib.sha256(blob).digest()
    b64 = base64.b64encode(digest).decode("ascii").rstrip("=")
    return f"SHA256:{b64}"


def load_private_key(key_path: str, passphrase: Optional[str] = None):
    """Carga Ed25519 (u otras) con Paramiko."""
    import paramiko

    errors: list[str] = []
    for loader in (
        paramiko.Ed25519Key.from_private_key_file,
        paramiko.ECDSAKey.from_private_key_file,
        paramiko.RSAKey.from_private_key_file,
    ):
        try:
            return loader(key_path, password=passphrase)
        except paramiko.PasswordRequiredException:
            raise
        except Exception as exc:
            errors.append(str(exc))
    raise SSHConnectionError(
        f"No se pudo cargar la llave privada {key_path}: {errors[-1] if errors else 'formato desconocido'}"
    )


class SshAccessManager:
    """Instala / consulta la pubkey Nexxo en authorized_keys (append-only)."""

    def __init__(self, ssh: SSHClient):
        self.ssh = ssh

    def get_status(
        self,
        *,
        target_user: str = "",
        pub_path: str = "",
        private_hint: str = "",
    ) -> SshKeyStatus:
        whoami = ""
        if self.ssh.is_connected:
            whoami = (self.ssh.run("whoami").stdout or "").strip()
        is_root = whoami == "root" or getattr(self.ssh, "is_root", False)
        has_sudo = is_root
        if self.ssh.is_connected and not is_root:
            has_sudo = self.ssh.run(
                "sudo -n true 2>/dev/null; echo $?"
            ).stdout.strip().endswith("0")
        status = SshKeyStatus(
            session_user=whoami or self.ssh.user,
            has_sudo=has_sudo,
        )
        try:
            priv, pub = find_local_nexxo_keypair(private_hint or pub_path)
            if pub_path and os.path.isfile(pub_path):
                pub = pub_path if pub_path.endswith(".pub") else pub_path + ".pub"
                if not os.path.isfile(pub) and os.path.isfile(pub_path):
                    pub = pub_path
            status.local_private = priv
            status.local_public = pub
            status.local_found = True
            status.pubkey_line = read_pubkey_line(pub)
            status.fingerprint = pubkey_fingerprint(status.pubkey_line)
        except ValidationError as exc:
            status.error = str(exc)

        who = (target_user or "").strip() or self._remote_whoami()
        status.target_user = who
        home = self._home_for_user(who)
        ak = f"{home}/.ssh/authorized_keys"
        status.authorized_keys_path = ak
        exists = self.ssh.run(f"test -f {shlex.quote(ak)} && echo OK").stdout.strip() == "OK"
        status.authorized_keys_exists = exists
        if status.pubkey_line and exists:
            status.pubkey_already_present = self._pubkey_present(ak, status.pubkey_line)
        return status

    def install_pubkey(
        self,
        pub_path: str,
        *,
        target_user: str = "",
    ) -> str:
        """Backup + append idempotente. No toca sshd ni borra claves previas."""
        line = read_pubkey_line(pub_path)
        who = (target_user or "").strip() or self._remote_whoami()
        home = self._home_for_user(who)
        ssh_dir = f"{home}/.ssh"
        ak = f"{ssh_dir}/authorized_keys"
        stamp = time.strftime("%Y%m%d_%H%M%S")
        bak = f"{ak}.bak.horus.{stamp}"

        if self._pubkey_present(ak, line):
            return (
                f"La clave ya está en {ak} (usuario {who}). "
                "No se modificó nada. Password SSH intacta."
            )

        script = f"""
import os, pathlib, sys
home = {home!r}
ssh_dir = pathlib.Path(home) / '.ssh'
ak = ssh_dir / 'authorized_keys'
bak = pathlib.Path({bak!r})
line = {line!r}
ssh_dir.mkdir(mode=0o700, exist_ok=True)
try:
    os.chmod(ssh_dir, 0o700)
except OSError:
    pass
if ak.is_file():
    data = ak.read_text(encoding='utf-8', errors='replace')
    if any(l.strip() == line for l in data.splitlines()):
        print('ALREADY')
        raise SystemExit(0)
    bak.write_bytes(ak.read_bytes())
    print('BACKUP', bak)
else:
    data = ''
    print('NO_PREV')
with ak.open('a', encoding='utf-8') as fh:
    if data and not data.endswith('\\n'):
        fh.write('\\n')
    fh.write(line + '\\n')
try:
    os.chmod(ak, 0o600)
except OSError:
    pass
# ownership if installing for another user as root
try:
    import pwd
    pw = pwd.getpwnam({who!r})
    os.chown(ssh_dir, pw.pw_uid, pw.pw_gid)
    os.chown(ak, pw.pw_uid, pw.pw_gid)
    if bak.is_file():
        os.chown(bak, pw.pw_uid, pw.pw_gid)
except Exception as exc:
    print('CHOWN_WARN', exc)
# verify
text = ak.read_text(encoding='utf-8', errors='replace')
if not any(l.strip() == line for l in text.splitlines()):
    print('VERIFY_FAIL')
    raise SystemExit(2)
print('OK', ak)
"""
        session_user = self._remote_whoami()
        # Mismo usuario: escribe sin sudo. Otro usuario (y no somos root): requiere sudo.
        use_sudo = (who != session_user) and not getattr(self.ssh, "is_root", False)

        b64 = base64.b64encode(script.encode("utf-8")).decode("ascii")
        # bash -c para que sudo aplique a todo el pipeline (no solo a echo).
        inner = f"echo {shlex.quote(b64)} | base64 -d | python3"
        res = self.ssh.run(
            f"bash -c {shlex.quote(inner)}",
            use_sudo=use_sudo,
            timeout=30,
        )
        out = (res.stdout or "").strip()
        if not res.ok or "VERIFY_FAIL" in out:
            raise SSHCommandError(
                f"No se pudo añadir la clave a {ak}: {(res.stderr or out or 'error')[:300]}"
            )
        if "ALREADY" in out:
            return f"La clave ya estaba en {ak}. Password SSH intacta."
        msgs = [
            f"Clave añadida a {ak} (usuario {who}).",
            "PasswordAuthentication NO se modificó.",
            "authorized_keys NO se reemplazó (solo append).",
        ]
        if "BACKUP" in out:
            msgs.append(f"Backup: {bak}")
        return " ".join(msgs)

    def _remote_whoami(self) -> str:
        return (self.ssh.run("whoami").stdout or "").strip() or self.ssh.user

    def _home_for_user(self, user: str) -> str:
        q = shlex.quote(user)
        res = self.ssh.run(f"getent passwd {q} | cut -d: -f6", use_sudo=True)
        home = (res.stdout or "").strip().splitlines()
        home_path = home[0].strip() if home else ""
        if home_path:
            return home_path
        if user == "root":
            return "/root"
        return f"/home/{user}"

    def _pubkey_present(self, ak_path: str, pubkey_line: str) -> bool:
        # Comparar por el blob base64 (campo 2) para tolerar comentario distinto
        parts = pubkey_line.split()
        blob = parts[1] if len(parts) >= 2 else pubkey_line
        script = f"""
import pathlib
p = pathlib.Path({ak_path!r})
if not p.is_file():
    print('NO')
    raise SystemExit(0)
blob = {blob!r}
for line in p.read_text(encoding='utf-8', errors='replace').splitlines():
    bits = line.split()
    if len(bits) >= 2 and bits[1] == blob:
        print('YES')
        raise SystemExit(0)
print('NO')
"""
        b64 = base64.b64encode(script.encode("utf-8")).decode("ascii")
        inner = f"echo {shlex.quote(b64)} | base64 -d | python3"
        res = self.ssh.run(
            f"bash -c {shlex.quote(inner)}",
            use_sudo=True,
            timeout=20,
        )
        return "YES" in (res.stdout or "")


def test_ssh_key_login(
    *,
    user: str,
    host: str,
    key_path: str,
    use_cloudflare: bool = False,
    key_passphrase: Optional[str] = None,
    timeout: int = 15,
) -> str:
    """Abre una sesión Paramiko aparte (no cierra la del Gestor) solo con llave."""
    from ssh_client import SSHClient

    probe = SSHClient(timeout=timeout)
    try:
        session = probe.connect(
            user=user,
            host=host,
            password="",
            use_cloudflare=use_cloudflare,
            key_path=key_path,
            key_passphrase=key_passphrase,
        )
        return (
            f"Login con llave OK: {session.remote_user}@{session.host} "
            f"(sudo={'sí' if session.has_sudo else 'no'})."
        )
    finally:
        probe.disconnect()
