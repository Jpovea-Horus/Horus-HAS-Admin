import os
import shutil
import sys

APP_NAME = "Gestor Nexxo 800"
APP_VERSION = "2.0.0"

def get_base_path():
    """Retorna la ruta base de la aplicación (desempaquetada si es frozen)."""
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_executable_dir():
    """Retorna el directorio donde reside el archivo .exe o el script principal."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Rutas Locales
BASE_PATH = get_base_path()
EXE_DIR = get_executable_dir()


def get_user_data_dir() -> str:
    """Datos locales del usuario: huellas SSH, historial (override con HAS_DATA_DIR)."""
    env_dir = (os.environ.get("HAS_DATA_DIR") or "").strip()
    base = env_dir or os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_NAME
    )
    os.makedirs(base, exist_ok=True)
    return base


USER_DATA_DIR = get_user_data_dir()


def user_data_file(name: str) -> str:
    """Ruta en USER_DATA_DIR; migra el archivo antiguo desde EXE_DIR si existe."""
    new_path = os.path.join(USER_DATA_DIR, name)
    old_path = os.path.join(EXE_DIR, name)
    if not os.path.exists(new_path) and os.path.isfile(old_path):
        try:
            shutil.move(old_path, new_path)
        except OSError:
            return old_path
    return new_path

INTEGRATION_ADMIN_NETWORK = "admin_network"
INTEGRATION_BLUEPRINT = "blueprint_manager"
INTEGRATION_HELPER = "helper_manager"
INTEGRATION_HACS = "hacs"
INTEGRATION_ZWAVE_PANEL = "panel_zwave_js_ui"
INTEGRATION_CAMERA_GALLERY = "camera_gallery_card"
CAMERA_GALLERY_JS = "camera-gallery-card.js"
INTEGRATION_PLUGIN = "plugin_service"
INTEGRATION_PLUGIN_REL = os.path.join("plugin_service_energy", "plugin_service")
INTEGRATION_PLUGIN_AWS_CREDENTIALS = "plugin_service_aws_credentials"
INTEGRATION_PLUGIN_AWS_CREDENTIALS_REL = os.path.join(
    "plugin_service_energy",
    "plugin_service_aws_credentials - folder",
    "plugin_service_aws_credentials",
)
ZWAVE_PANEL_JS = "zwave-panel.js"

_DEV_INTEGRATIONS_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(EXE_DIR))),
    "Home Assistant",
    "HAS - App",
    "integrations",
)
_KNOWN_INTEGRATIONS_ROOT = r"C:\DataJpovea\Documentos\Home Assistant\HAS - App\integrations"


def _unique_paths(paths: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for p in paths:
        key = os.path.normcase(os.path.normpath(p))
        if key in seen:
            continue
        seen.add(key)
        unique.append(p)
    return unique


def _integration_looks_valid(path: str, domain: str) -> bool:
    """True if path is the integration root or the custom component folder."""
    if not path or not os.path.isdir(path):
        return False
    if os.path.isfile(os.path.join(path, "manifest.json")):
        return True
    if os.path.isfile(os.path.join(path, "custom_components", domain, "manifest.json")):
        return True
    if domain == INTEGRATION_ADMIN_NETWORK and os.path.isfile(os.path.join(path, "host", "install.sh")):
        return True
    if domain == INTEGRATION_ZWAVE_PANEL and os.path.isfile(os.path.join(path, ZWAVE_PANEL_JS)):
        return True
    if domain == INTEGRATION_CAMERA_GALLERY and os.path.isfile(os.path.join(path, CAMERA_GALLERY_JS)):
        return True
    return False


def _integration_candidate_paths(domain: str) -> list[str]:
    env_root = (os.environ.get("HAS_INTEGRATIONS_DIR") or "").strip()
    paths: list[str] = []
    if env_root:
        paths.append(os.path.join(env_root, domain))
    paths.extend(
        [
            os.path.join(_KNOWN_INTEGRATIONS_ROOT, domain),
            os.path.join(EXE_DIR, "integrations", domain),
            os.path.join(BASE_PATH, "integrations", domain),
            os.path.join(os.getcwd(), "integrations", domain),
            os.path.join(_DEV_INTEGRATIONS_ROOT, domain),
        ]
    )
    return _unique_paths(paths)


def find_integration_dir(domain: str) -> str:
    """Ruta local por defecto de una integración (admin_network / helper_manager / panel_zwave_js_ui)."""
    candidates = _integration_candidate_paths(domain)
    for path in candidates:
        if _integration_looks_valid(path, domain):
            return path
    return candidates[0] if candidates else os.path.join(os.getcwd(), "integrations", domain)


def get_local_plugin_source() -> str:
    """Ruta local por defecto de plugin_service (energy o plugin_serviceV2)."""
    env_root = (os.environ.get("HAS_INTEGRATIONS_DIR") or "").strip()
    known = os.path.join(_KNOWN_INTEGRATIONS_ROOT, INTEGRATION_PLUGIN_REL)
    candidates: list[str] = []
    if env_root:
        candidates.append(os.path.join(env_root, INTEGRATION_PLUGIN_REL))
        candidates.append(os.path.join(env_root, INTEGRATION_PLUGIN))
    candidates.extend(
        [
            known,
            os.path.join(EXE_DIR, "plugin_serviceV2"),
            os.path.join(BASE_PATH, "plugin_serviceV2"),
            os.path.join(EXE_DIR, "integrations", INTEGRATION_PLUGIN_REL),
            os.path.join(BASE_PATH, "integrations", INTEGRATION_PLUGIN_REL),
            os.path.join(os.getcwd(), "integrations", INTEGRATION_PLUGIN_REL),
            os.path.join(os.getcwd(), "plugin_serviceV2"),
            os.path.join(_DEV_INTEGRATIONS_ROOT, INTEGRATION_PLUGIN_REL),
        ]
    )
    for path in _unique_paths(candidates):
        if _integration_looks_valid(path, INTEGRATION_PLUGIN):
            return path
    return known


DEFAULT_LOCAL_SOURCE = get_local_plugin_source()


def get_local_admin_network_source() -> str:
    return find_integration_dir(INTEGRATION_ADMIN_NETWORK)


def get_local_helper_manager_source() -> str:
    return find_integration_dir(INTEGRATION_HELPER)


def get_local_helper_manager_patched_source() -> str:
    """Preferir helper_manager-1.4.1 parchado (path-traversal) si existe en el PC."""
    roots = [
        _KNOWN_INTEGRATIONS_ROOT,
        os.path.join(EXE_DIR, "integrations"),
        os.path.join(BASE_PATH, "integrations"),
        os.path.join(os.getcwd(), "integrations"),
        _DEV_INTEGRATIONS_ROOT,
    ]
    env_root = (os.environ.get("HAS_INTEGRATIONS_DIR") or "").strip()
    if env_root:
        roots.insert(0, env_root)

    for root in _unique_paths(roots):
        for rel in (
            os.path.join("helper_manager_versions", "helper_manager-1.4.1", "helper_manager"),
            INTEGRATION_HELPER,
        ):
            path = os.path.join(root, rel)
            views = os.path.join(path, "views.py")
            if os.path.isfile(views) and _file_has_horus_safe_path(views):
                return path
    return get_local_helper_manager_source()


def _file_has_horus_safe_path(path: str) -> bool:
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return "_horus_safe_path" in fh.read()
    except OSError:
        return False


def get_local_blueprint_manager_source() -> str:
    return find_integration_dir(INTEGRATION_BLUEPRINT)


def get_local_hacs_source() -> str:
    """Carpeta hacs/ o, si existe dentro, el hacs.zip del release."""
    folder = find_integration_dir(INTEGRATION_HACS)
    if _integration_looks_valid(folder, INTEGRATION_HACS):
        return folder
    bundled_zip = os.path.join(folder, "hacs.zip")
    return bundled_zip if os.path.isfile(bundled_zip) else folder


def get_local_zwave_panel_source() -> str:
    return find_integration_dir(INTEGRATION_ZWAVE_PANEL)


def get_local_camera_gallery_source() -> str:
    return find_integration_dir(INTEGRATION_CAMERA_GALLERY)


def get_local_zwave_panel_js() -> str:
    """Ruta local de zwave-panel.js dentro de integrations/panel_zwave_js_ui."""
    return os.path.join(get_local_zwave_panel_source(), ZWAVE_PANEL_JS)


def get_local_plugin_aws_credentials() -> str:
    """Archivo local plugin_service_aws_credentials (junto a plugin_service_energy)."""
    env_root = (os.environ.get("HAS_INTEGRATIONS_DIR") or "").strip()
    known = os.path.join(_KNOWN_INTEGRATIONS_ROOT, INTEGRATION_PLUGIN_AWS_CREDENTIALS_REL)
    candidates: list[str] = []
    if env_root:
        candidates.append(os.path.join(env_root, INTEGRATION_PLUGIN_AWS_CREDENTIALS_REL))
        candidates.append(os.path.join(env_root, INTEGRATION_PLUGIN_AWS_CREDENTIALS))
    candidates.extend(
        [
            known,
            os.path.join(EXE_DIR, "integrations", INTEGRATION_PLUGIN_AWS_CREDENTIALS),
            os.path.join(BASE_PATH, "integrations", INTEGRATION_PLUGIN_AWS_CREDENTIALS),
            os.path.join(os.getcwd(), "integrations", INTEGRATION_PLUGIN_AWS_CREDENTIALS),
            os.path.join(_DEV_INTEGRATIONS_ROOT, INTEGRATION_PLUGIN_AWS_CREDENTIALS_REL),
        ]
    )
    for path in _unique_paths(candidates):
        if path and os.path.isfile(path):
            return path
    return known


def get_cloudflared_exe():
    # Opción 1: Al lado del .exe
    external_exe = os.path.join(EXE_DIR, "cloudflared.exe")
    if os.path.isfile(external_exe):
        return external_exe
    
    # Opción 2: Dentro del .exe
    bundled_exe = os.path.join(BASE_PATH, "cloudflared.exe")
    if os.path.isfile(bundled_exe):
        return bundled_exe
    
    return "cloudflared" # Rely on PATH

def get_local_backups_dir() -> str:
    """Carpeta local de backups HORUS (override con HAS_BACKUPS_DIR)."""
    env_dir = (os.environ.get("HAS_BACKUPS_DIR") or "").strip()
    if env_dir:
        return env_dir
    return os.path.join(os.path.expanduser("~"), "Documents", "Backups_Horus")


def get_local_support_dir() -> str:
    """Carpeta local de informes de soporte (override con HAS_SUPPORT_DIR)."""
    env_dir = (os.environ.get("HAS_SUPPORT_DIR") or "").strip()
    if env_dir:
        return env_dir
    return os.path.join(os.path.expanduser("~"), "Documents", "Soporte_Horus")


# Rutas Remotas (Base configurable)
REMOTE_BASE_PATH = "/home/cat"

def get_remote_path(subpath):
    # Asegurar que subpath no empiece con / si REMOTE_BASE_PATH ya lo tiene
    clean_subpath = subpath.lstrip("/")
    return f"{REMOTE_BASE_PATH}/{clean_subpath}"

REMOTE_CONFIG_DIR = get_remote_path("config")
REMOTE_CUSTOM_COMPONENTS = f"{REMOTE_CONFIG_DIR}/custom_components"
REMOTE_CONFIGURATION_YAML = f"{REMOTE_CONFIG_DIR}/configuration.yaml"
REMOTE_PLUGIN_AWS_CREDENTIALS = f"{REMOTE_CONFIG_DIR}/plugin_service_aws_credentials"
REMOTE_ZWAVE_STORE = get_remote_path("zwave-js-ui-store")
REMOTE_COMPOSE_DIR = REMOTE_BASE_PATH
REMOTE_COMPOSE_FILE = f"{REMOTE_COMPOSE_DIR}/docker-compose.yml"
REMOTE_HORUS_BACKUPS_DIR = "/root/horus_backups"
