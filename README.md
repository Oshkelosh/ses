# Amazon SES (`ses`)

Send transactional emails via AWS Simple Email Service (SES v2 API).

## Overview

| | |
|---|---|
| Addon ID | `ses` |
| Category | notification |
| Channels | email |
| Version | 1.0.0 |
| Category guide | [../README.md](../README.md) |

Only **one** notification provider per channel can be active at a time.

## Enable and configure

1. Install this package under `app/addons/notifications/ses/`
2. Open **Admin → Notifications → Amazon SES** at `/admin/notifications/ses`
3. Enter IAM credentials, region, and verified from-address
4. Enable the provider checkbox and save

## Configuration schema

| Field | Type | Description |
|-------|------|-------------|
| `access_key` | string | AWS access key ID |
| `secret_key` | secret | AWS secret access key |
| `region` | string | SES region (e.g. `us-east-1`, `eu-west-1`) |
| `from_address` | string | Verified SES sender address |

Secrets are stored in `addon_configs`, not in `.env`.

## Routes

### Admin

| Method | Path | Description |
|--------|------|-------------|
| GET | `/admin/notifications/ses` | Config form |
| POST | `/admin/notifications/ses/save` | Save config |

### Public API

None — core calls `send_email()` directly.

## Provider setup

1. In the [AWS Console](https://console.aws.amazon.com/ses/), verify your **From** email or domain in the same region you configure.
2. If your account is in the SES sandbox, verify recipient addresses or request production access.
3. Create an IAM user with `ses:SendEmail` (or `ses:SendRawEmail`) on the chosen region.
4. Copy the access key and secret into admin config.
5. Set **region** to match where the identity was verified.

Uses `POST https://email.{region}.amazonaws.com/v2/email/outbound-emails` with AWS Signature Version 4 via `httpx`.

SMS and push are not supported.

## Package layout

```
ses/
├── README.md
├── addon.py
├── routes.py
└── templates/
    └── ses_config.html
```

## See also

- [Notification addon development](../README.md)
- [Oshkelosh addon guide](../../README.md)
