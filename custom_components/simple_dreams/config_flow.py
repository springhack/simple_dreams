"""Set up Simple Dreams from the UI."""

import voluptuous as vol
import yaml

from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import DOMAIN
from .theme import MODES, parse_overrides


class SimpleDreamsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Confirm installation of the theme."""

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
        return self.async_create_entry(title="Simple Dreams", data={})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SimpleDreamsOptionsFlow()


def _slider(maximum, unit="px"):
    return selector.NumberSelector({
        "min": 0, "max": maximum, "step": 1,
        "unit_of_measurement": unit, "mode": "slider",
    })


class SimpleDreamsOptionsFlow(OptionsFlow):
    """Configure either mode independently or edit shared card CSS."""

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(
            step_id="init", menu_options=["light", "dark", "css", "reset"]
        )

    async def async_step_light(self, user_input=None):
        return self._mode("light", user_input)

    async def async_step_dark(self, user_input=None):
        return self._mode("dark", user_input)

    def _mode(self, mode, user_input):
        options = dict(self.config_entry.options)
        values = MODES[mode] | options.get(mode, {})
        errors = {}
        if user_input is not None:
            values = MODES[mode] | user_input
            path = values["background"].strip()
            if path and (
                not path.startswith("/") or path.startswith("//")
                or any(c in path for c in '"\\\r\n')
            ):
                errors["background"] = "local_path"
            try:
                parse_overrides(values["overrides"])
            except (yaml.YAMLError, ValueError):
                errors["overrides"] = "invalid_yaml"
            if not errors:
                options[mode] = values
                return self.async_create_entry(title="", data=options)

        fields = {
            "blur": _slider(50),
            "opacity": _slider(100, "%"),
            "radius": _slider(40),
            "border": _slider(10),
            "border_opacity": _slider(100, "%"),
            "shadow": _slider(50),
            "border_color": selector.ColorRGBSelector(),
            "primary": selector.ColorRGBSelector(),
            "accent": selector.ColorRGBSelector(),
            "weather": selector.BooleanSelector(),
        }
        schema = {
            vol.Required(key, default=values[key]): field
            for key, field in fields.items()
        }
        schema[vol.Optional("background")] = selector.TextSelector()
        schema[vol.Optional("overrides")] = selector.TextSelector({"multiline": True})
        return self.async_show_form(
            step_id=mode, errors=errors,
            data_schema=self.add_suggested_values_to_schema(vol.Schema(schema), values),
        )

    async def async_step_css(self, user_input=None):
        options = dict(self.config_entry.options)
        if user_input is not None:
            options["css"] = user_input.get("css", "").strip()
            return self.async_create_entry(title="", data=options)
        schema = vol.Schema({
            vol.Optional("css"): selector.TextSelector({"multiline": True})
        })
        return self.async_show_form(
            step_id="css",
            data_schema=self.add_suggested_values_to_schema(schema, options),
        )

    async def async_step_reset(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data={})
        return self.async_show_form(step_id="reset", data_schema=vol.Schema({}))
