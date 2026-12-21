"""Config flow for the BYD HV BOX integration."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_CELL_VOLTAGES, CONF_ID_PREFIX, DOMAIN
from .sensor import validate_connection

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _title(host: str) -> str:
    return f"BYD Battery-Box HV ({host})"


def _login_schema(defaults: Mapping[str, Any], *, host: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if host:
        fields[vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, ""))] = str
    fields[vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, ""))] = str
    fields[vol.Required(CONF_PASSWORD, default=defaults.get(CONF_PASSWORD, ""))] = PASSWORD
    return vol.Schema(fields)


class BydHvBoxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a BYD Battery-Box HV through the user interface."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> BydHvBoxOptionsFlow:
        return BydHvBoxOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(host.lower())
            self._abort_if_unique_id_configured()
            result = await self.hass.async_add_executor_job(
                validate_connection,
                host,
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            if result == "ok":
                return self.async_create_entry(
                    title=_title(host),
                    data={
                        CONF_HOST: host,
                        CONF_ID_PREFIX: host,
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_CELL_VOLTAGES: user_input[CONF_CELL_VOLTAGES],
                    },
                )
            errors["base"] = result

        defaults = user_input or {}
        schema = _login_schema(defaults, host=True).extend(
            {
                vol.Required(
                    CONF_CELL_VOLTAGES,
                    default=defaults.get(CONF_CELL_VOLTAGES, False),
                ): bool
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Take over an existing YAML configuration without contacting the battery."""
        host = import_data[CONF_HOST]
        await self.async_set_unique_id(host.lower())
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=_title(host),
            data={
                CONF_HOST: host,
                CONF_ID_PREFIX: host,
                CONF_USERNAME: import_data[CONF_USERNAME],
                CONF_PASSWORD: import_data[CONF_PASSWORD],
                CONF_CELL_VOLTAGES: import_data.get(CONF_CELL_VOLTAGES, False),
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address or the credentials of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            result = await self.hass.async_add_executor_job(
                validate_connection,
                host,
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            if result == "ok":
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_HOST: host,
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        # Keep the IDs of the sensors, even if the address changes.
                        CONF_ID_PREFIX: entry.data.get(
                            CONF_ID_PREFIX, entry.data[CONF_HOST]
                        ),
                    },
                )
            errors["base"] = result

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_login_schema(user_input or entry.data, host=True),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """The battery rejected the stored login."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            result = await self.hass.async_add_executor_job(
                validate_connection,
                entry.data[CONF_HOST],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            if result == "ok":
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                    },
                )
            errors["base"] = result

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=_login_schema(user_input or entry.data, host=False),
            errors=errors,
            description_placeholders={"host": entry.data[CONF_HOST]},
        )


class BydHvBoxOptionsFlow(OptionsFlowWithReload):
    """Switch the cell and module monitoring on or off."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        entry = self.config_entry
        current = entry.options.get(
            CONF_CELL_VOLTAGES, entry.data.get(CONF_CELL_VOLTAGES, False)
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {vol.Required(CONF_CELL_VOLTAGES, default=current): bool}
            ),
        )
