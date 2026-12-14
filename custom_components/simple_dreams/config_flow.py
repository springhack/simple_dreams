"""Set up Simple Dreams from the UI."""

from homeassistant.config_entries import ConfigFlow
import voluptuous as vol

from . import DOMAIN


class SimpleDreamsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Confirm installation of the theme."""

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
        return self.async_create_entry(title="Simple Dreams", data={})
