"""Serve Simple Dreams artwork and maintain its Home Assistant theme."""

from hashlib import sha256
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError

from .theme import render_theme

DOMAIN = "simple_dreams"
_ROOT = Path(__file__).parent
_THEME = "simple_dreams_managed.yaml"
_LOGGER = logging.getLogger(__name__)


def _managed(content: bytes) -> bytes:
    digest = sha256(content).hexdigest()
    return f"# Managed by Simple Dreams: {digest}\n".encode() + content


def _sync_theme(path: Path, options=None, *, remove: bool = False) -> bool:
    """Only update or delete unmodified files created by this integration."""
    try:
        old = path.read_bytes()
    except FileNotFoundError:
        old = None
    if old is not None and old != _managed(old.partition(b"\n")[2]):
        if remove:
            _LOGGER.warning("Leaving modified theme in place at %s", path)
            return False
        raise ConfigEntryError(f"Move the modified file {path} outside themes first")
    if remove:
        if old is None:
            return False
        path.unlink()
        return True

    new = _managed(render_theme(options))
    if old == new:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        staged = Path(temp.name)
        try:
            temp.write(new)
            temp.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Register the static directory once per HTTP server lifetime."""
    if DOMAIN not in hass.data:
        await hass.http.async_register_static_paths(
            [StaticPathConfig("/simple_dreams", str(_ROOT / "static"), False)]
        )
        hass.data[DOMAIN] = True

    await _async_apply(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_apply))
    return True


async def _async_apply(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Regenerate the managed file after an options change."""
    path = Path(hass.config.path("themes", _THEME))
    await hass.async_add_executor_job(_sync_theme, path, entry.options)
    await hass.services.async_call("frontend", "reload_themes", blocking=True)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Keep the theme on disk across reloads and shutdown."""
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the generated theme on explicit removal."""
    path = Path(hass.config.path("themes", _THEME))
    if await hass.async_add_executor_job(lambda: _sync_theme(path, remove=True)):
        await hass.services.async_call("frontend", "reload_themes", blocking=True)
