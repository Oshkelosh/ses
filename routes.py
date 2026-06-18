"""AWS SES addon routes."""

from __future__ import annotations

from typing import Any

from app.addons.notifications.shared_routes import build_notification_routers


def _parse_ses_config_form(form: Any) -> tuple[dict[str, Any], bool]:
    return (
        {
            "access_key": form.get("access_key", ""),
            "secret_key": form.get("secret_key", ""),
            "region": form.get("region", "us-east-1"),
            "from_address": form.get("from_address", ""),
        },
        form.get("is_enabled") == "on",
    )


admin_router, jinja_env = build_notification_routers(
    "ses",
    template_name="ses_config.html",
    page_title="Amazon SES Settings",
    secret_keys=("secret_key",),
    parse_config_form=_parse_ses_config_form,
)
