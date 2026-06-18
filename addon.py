"""AWS SES email notification integration."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any, ClassVar, Dict, List

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field, SecretStr

from app.addons.notifications.base import NotificationAddon
from app.addons.notifications.helpers import post_json_webhook
from app.addons.log import info, warning
from app.addons.config_serialization import dump_addon_config


class SesConfig(BaseModel):
    access_key: str = Field(default=..., description="AWS access key ID")
    secret_key: SecretStr = Field(default=..., description="AWS secret access key")
    region: str = Field(default="us-east-1", description="AWS region for SES")
    from_address: str = Field(default=..., description="Verified SES From address")

    @classmethod
    def config_model(cls):
        return cls


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _aws_sigv4_headers(
    *,
    method: str,
    host: str,
    path: str,
    region: str,
    service: str,
    access_key: str,
    secret_key: str,
    payload: str,
) -> dict[str, str]:
    t = datetime.now(timezone.utc)
    amz_date = t.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = t.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    canonical_headers = f"host:{host}\nx-amz-date:{amz_date}\n"
    signed_headers = "host;x-amz-date"
    canonical_request = (
        f"{method}\n{path}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
    )
    algorithm = "AWS4-HMAC-SHA256"
    credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = (
        f"{algorithm}\n{amz_date}\n{credential_scope}\n"
        f"{hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()}"
    )
    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    k_signing = _sign(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    authorization = (
        f"{algorithm} Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    return {
        "Authorization": authorization,
        "X-Amz-Date": amz_date,
        "Content-Type": "application/json",
    }


class SesAddon(NotificationAddon):
    addon_id: str = "ses"
    addon_name: str = "Amazon SES"
    addon_description: str = "Send transactional emails via AWS SES."
    addon_category: str = "notification"
    version: str = "1.0.0"
    is_enabled: bool = False
    supported_channels: ClassVar[list[str]] = ["email"]

    _config: Dict[str, Any] | None = None
    _access_key: str | None = None
    _secret_key: str | None = None
    _region: str = "us-east-1"
    _from_address: str | None = None

    @classmethod
    def config_schema(cls):
        return SesConfig

    async def initialize(self, config: dict) -> None:
        validated = self.config_schema()(**config)
        self._config = dump_addon_config(validated)
        self._access_key = validated.access_key
        self._secret_key = validated.secret_key.get_secret_value()
        self._region = validated.region
        self._from_address = validated.from_address
        self.is_enabled = True
        info("SES", "Initialized (region={}, from={})", self._region, self._from_address)

    async def validate_config(self, config: dict) -> None:
        from app.core.exceptions import ValidationError

        validated = self.config_schema()(**config)
        secret_key = validated.secret_key.get_secret_value()
        if not secret_key:
            return
        host = f"email.{validated.region}.amazonaws.com"
        path = "/v2/email/account"
        headers = _aws_sigv4_headers(
            method="GET",
            host=host,
            path=path,
            region=validated.region,
            service="ses",
            access_key=validated.access_key,
            secret_key=secret_key,
            payload="",
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"https://{host}{path}", headers=headers)
        if resp.status_code == 401:
            raise ValidationError(message="Invalid secret key — check your credentials")
        if resp.status_code == 403:
            raise ValidationError(
                message="Secret key is valid but missing required permissions: ses:read"
            )
        if resp.status_code >= 400:
            raise ValidationError(message="Amazon SES rejected the credentials")

    async def shutdown(self) -> None:
        self._access_key = None
        self._secret_key = None
        self._from_address = None
        self.is_enabled = False

    async def send_email(
        self,
        to: str,
        subject: str,
        body: str,
        html: bool = False,
    ) -> Dict[str, Any]:
        if not self._access_key or not self._secret_key or not self._from_address:
            return {"success": False, "message_id": "", "error": "Not configured", "to": to}

        content: dict[str, Any] = {
            "Simple": {
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {},
            }
        }
        if html:
            content["Simple"]["Body"]["Html"] = {"Data": body, "Charset": "UTF-8"}
        else:
            content["Simple"]["Body"]["Text"] = {"Data": body, "Charset": "UTF-8"}

        payload_obj = {
            "FromEmailAddress": self._from_address,
            "Destination": {"ToAddresses": [to]},
            "Content": content,
        }
        payload = json.dumps(payload_obj)
        host = f"email.{self._region}.amazonaws.com"
        path = "/v2/email/outbound-emails"
        headers = _aws_sigv4_headers(
            method="POST",
            host=host,
            path=path,
            region=self._region,
            service="ses",
            access_key=self._access_key,
            secret_key=self._secret_key,
            payload=payload,
        )

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"https://{host}{path}",
                    headers=headers,
                    content=payload,
                )
                resp.raise_for_status()
                data = resp.json()
                return {
                    "success": True,
                    "message_id": data.get("MessageId", ""),
                    "to": to,
                }
        except Exception as exc:
            warning("SES", "send_email to={} error: {}", to, exc)
            return {"success": False, "message_id": "", "error": str(exc), "to": to}

    async def send_sms(self, to: str, body: str) -> Dict[str, Any]:
        return self.channel_not_supported("sms", to)

    async def send_push(
        self,
        to: str,
        title: str,
        body: str,
        data: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self.channel_not_supported("push", to)

    async def send_webhook(self, url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        result = await post_json_webhook(url, payload)
        if not result.get("success"):
            warning("SES", "send_webhook to={} error: {}", url, result.get("error"))
        return result

    def get_routers(self) -> List[APIRouter]:
        return []

    def get_admin_routes(self) -> List[APIRouter]:
        from app.addons.notifications.ses.routes import admin_router

        return [admin_router]

    def get_admin_templates(self) -> str:
        from pathlib import Path

        return str(Path(__file__).resolve().parent / "templates")

    def get_admin_static(self) -> str:
        from pathlib import Path

        return str(Path(__file__).resolve().parent / "static")
