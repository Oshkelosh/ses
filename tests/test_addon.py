"""Minimal unit tests for the ses addon."""

from app.addons.notifications.ses.addon import SesAddon


def test_addon_identity():
    assert SesAddon.addon_id == "ses"
    assert SesAddon.addon_category == "notification"
