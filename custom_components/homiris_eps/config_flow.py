"""Config flow for the EPS / Homiris integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_TOKEN, CONF_USERNAME
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import homeassistant.helpers.config_validation as cv

from .api import EPSApiClient, EPSAuthError, EPSConnectionError
from .const import DEFAULT_TOKEN, DOMAIN
from .models import EPSSiteInfo

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)

USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
        vol.Required(CONF_TOKEN, default=DEFAULT_TOKEN): PASSWORD_SELECTOR,
    }
)


class EPSConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for EPS / Homiris."""

    VERSION = 1

    async def _async_validate_credentials(
        self, username: str, password: str, token: str
    ) -> tuple[EPSSiteInfo | None, dict[str, str]]:
        """Validate credentials against the EPS API and return site info or errors."""
        errors: dict[str, str] = {}
        api = EPSApiClient(
            session=async_get_clientsession(self.hass),
            username=username,
            password=password,
            token=token,
        )
        try:
            site = await api.async_connect()
        except EPSAuthError:
            errors["base"] = "invalid_auth"
            return None, errors
        except EPSConnectionError:
            errors["base"] = "cannot_connect"
            return None, errors
        except Exception:  # pylint: disable=broad-except
            _LOGGER.exception("Unexpected error connecting to EPS API")
            errors["base"] = "unknown"
            return None, errors

        return site, errors

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial configuration step."""
        errors: dict[str, str] = {}
        site: EPSSiteInfo | None = None

        if user_input is not None:
            site, errors = await self._async_validate_credentials(
                username=user_input[CONF_USERNAME],
                password=user_input[CONF_PASSWORD],
                token=user_input[CONF_TOKEN],
            )

        if errors or user_input is None or site is None:
            return self.async_show_form(
                step_id="user",
                data_schema=USER_DATA_SCHEMA,
                errors=errors,
            )

        await self.async_set_unique_id(site.site_id)
        self._abort_if_unique_id_configured()

        title = site.title or user_input[CONF_USERNAME]
        return self.async_create_entry(title=title, data=user_input)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Perform re-authentication when credentials expire or change."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Confirm new credentials for an existing EPS config entry."""
        reauth_entry = self._get_reauth_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            username = user_input[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            token = user_input[CONF_TOKEN]

            site, errors = await self._async_validate_credentials(
                username=username,
                password=password,
                token=token,
            )

            if not errors and site is not None:
                await self.async_set_unique_id(site.site_id)
                self._abort_if_unique_id_mismatch(reason="wrong_account")

                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_TOKEN: token,
                    },
                )

        reauth_schema = vol.Schema(
            {
                vol.Required(
                    CONF_USERNAME,
                    default=reauth_entry.data.get(CONF_USERNAME, ""),
                ): cv.string,
                vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                vol.Required(
                    CONF_TOKEN,
                    default=reauth_entry.data.get(CONF_TOKEN, DEFAULT_TOKEN),
                ): PASSWORD_SELECTOR,
            }
        )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=reauth_schema,
            errors=errors,
        )
