"""Render Simple Dreams from the bundled theme and saved preferences."""

from pathlib import Path

import yaml

DEFAULTS = {
    "blur": 0,
    "opacity": 20,
    "border_opacity": 20,
    "border_color": [255, 255, 255],
    "primary": [231, 144, 100],
    "weather": True,
    "background": "",
    "overrides": "",
}
MODES = {
    "dark": dict(DEFAULTS, radius=6, border=0, shadow=3, accent=[33, 135, 204]),
    "light": dict(DEFAULTS, radius=8, border=2, shadow=0, accent=[110, 105, 172]),
}


def parse_overrides(text):
    """Allow a flat mapping of CSS variables."""
    if not text.strip():
        return {}
    values = yaml.safe_load(text)
    if not isinstance(values, dict) or any(
        not isinstance(key, str) or not isinstance(value, (str, float, int))
        for key, value in values.items()
    ):
        raise ValueError("Expected a mapping of theme variables")
    return {key: str(value) for key, value in values.items()}


def _rgb(color):
    return ", ".join(str(int(channel)) for channel in color)


def render_theme(options):
    """Preserve the original theme when no options are configured."""
    source = Path(__file__).with_name("theme.yaml").read_bytes()
    if not options:
        return source
    document = yaml.safe_load(source)
    theme = document["Simple Dreams"]
    css = options.get("css", "").strip()
    blur_enabled = False
    for mode, values in theme["modes"].items():
        settings = MODES[mode] | options.get(mode, {})
        blur = int(settings["blur"])
        blur_enabled |= blur > 0
        values["simple-dreams-filter"] = f"blur({blur}px)" if blur else "none"
        if mode not in options:
            continue
        background = "26, 40, 55" if mode == "dark" else "255, 255, 255"
        shadow = int(settings["shadow"])
        values.update({
            "ha-card-background": f"rgba({background}, {settings['opacity'] / 100:g})",
            "ha-card-border-radius": f"{int(settings['radius'])}px",
            "ha-card-border-width": f"{int(settings['border'])}px",
            "ha-card-border-color": (
                f"rgba({_rgb(settings['border_color'])}, {settings['border_opacity'] / 100:g})"
            ),
            "ha-card-box-shadow": f"0 0 {shadow}px #0d141c" if shadow else "none",
            "primary-color": f"rgb({_rgb(settings['primary'])})",
            "accent-color": f"rgb({_rgb(settings['accent'])})",
        })
        if path := settings["background"].strip():
            values["background-image"] = f'url("{path}")'
        if not settings["weather"]:
            for key in list(values):
                if key.startswith("weather-icon-"):
                    del values[key]
        overrides = parse_overrides(settings["overrides"])
        if path or "background-image" in overrides:
            values["simple-dreams-portrait"] = "none"
        values.update(overrides)

    if blur_enabled:
        css = """ha-card {
  -webkit-backdrop-filter: var(--simple-dreams-filter, none);
  backdrop-filter: var(--simple-dreams-filter, none);
}
""" + css
    if css:
        theme["card-mod-theme"] = "Simple Dreams"
        theme["card-mod-card"] = css
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True).encode()
