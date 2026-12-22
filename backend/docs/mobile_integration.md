# NIRA Backend – Android / Mobile Integration Guide

This document describes the current backend HTTP API contract and local network setup for integrating the **Expo React Native (`mobile/`)** client with the NIRA backend.

> [!IMPORTANT]
> The current backend provides **health checks** and **application-level assistant ON/OFF state control**. It does not yet implement authentication, persistent assistant state across server restarts, AI voice/reasoning endpoints, or live telephony call handling.

---

## 1. Base URL Configuration

Configure the API base URL in `mobile/.env.local` using `EXPO_PUBLIC_API_BASE_URL` (see `mobile/.env.example`) rather than hardcoding a machine IP address. When `EXPO_PUBLIC_API_BASE_URL` is omitted, `mobile/src/config/api.ts` defaults to `http://10.0.2.2:8000` on Android and `http://127.0.0.1:8000` on iOS/Web, and the Backend URL can also be overridden at runtime inside the mobile Settings modal.

### Local Development Targets

| Client Environment | Base URL | Notes |
| --- | --- | --- |
| **Local machine (curl / browser / Swagger / Expo Web)** | `http://127.0.0.1:8000` | Connects directly on the host machine (`NIRA_CORS_ORIGINS` allows `localhost:8081` / `19006` by default). |
| **Android Emulator** | `http://10.0.2.2:8000` | Android Emulator maps `10.0.2.2` to the host computer's loopback (`127.0.0.1`). |
| **Physical Android Device (same Wi-Fi / LAN)** | `http://<HOST_LAN_IP>:8000` | `localhost` / `127.0.0.1` on a phone refers to **the phone itself**, not your development computer. Use your development machine's current LAN IP (obtained via `ipconfig` on Windows or `ip addr` / `ifconfig` on macOS/Linux), and bind Uvicorn to `0.0.0.0` (see below). |

> [!WARNING]
> **Security Notice:** Do **not** expose this backend to the public internet (e.g., via port forwarding or public cloud deployment without TLS and authentication). Authentication and authorization are not yet implemented.

---

## 2. Expected Request Headers

For all JSON endpoints:

| Header | Value | Required |
| --- | --- | --- |
| `Accept` | `application/json` | Recommended |
| `Content-Type` | `application/json` | Only when sending a JSON request body |

---

## 3. API Endpoints

Default API prefix (`NIRA_API_PREFIX`): `/api/v1` (except `/health`, which is mounted at root).

### 3.1 Health Check

- **Method:** `GET`
- **Path:** `/health`
- **Description:** Verifies backend availability and returns non-sensitive application metadata.

**Example Success Response (`200 OK`):**

```json
{
  "status": "ok",
  "app": "NIRA",
  "version": "0.1.0",
  "environment": "development"
}
```

### 3.2 Get Assistant Status

- **Method:** `GET`
- **Path:** `/api/v1/assistant/status`
- **Description:** Returns the current in-memory application-level ON/OFF state. Starts `inactive` on server startup.

**Example Success Response (`200 OK` – Inactive):**

```json
{
  "is_active": false,
  "status": "inactive",
  "message": "NIRA assistant is inactive",
  "updated_at": "2026-12-04T15:44:55.869975Z"
}
```

**Example Success Response (`200 OK` – Active):**

```json
{
  "is_active": true,
  "status": "active",
  "message": "NIRA assistant is active",
  "updated_at": "2026-12-04T15:44:56.709765Z"
}
```

### 3.3 Activate Assistant

- **Method:** `POST`
- **Path:** `/api/v1/assistant/activate`
- **Request Body:** None required
- **Description:** Sets the application-level assistant state to `active`. Repeated calls are idempotent and return `200 OK` with the active payload. Does **not** handle live telephony calls yet.

**Example Success Response (`200 OK`):**

```json
{
  "is_active": true,
  "status": "active",
  "message": "NIRA assistant is active",
  "updated_at": "2026-12-04T15:44:56.709765Z"
}
```

### 3.4 Deactivate Assistant

- **Method:** `POST`
- **Path:** `/api/v1/assistant/deactivate`
- **Request Body:** None required
- **Description:** Sets the application-level assistant state to `inactive`. Repeated calls are idempotent and return `200 OK` with the inactive payload.

**Example Success Response (`200 OK`):**

```json
{
  "is_active": false,
  "status": "inactive",
  "message": "NIRA assistant is inactive",
  "updated_at": "2026-12-04T15:44:56.738689Z"
}
```

---

## 4. Standardized Error Responses

All errors use a unified JSON envelope (`ErrorResponse`) and never expose internal stack traces.

### HTTP / Routing Error (e.g., `404 Not Found`, `405 Method Not Allowed`)

```json
{
  "error": {
    "code": "HTTP_ERROR",
    "message": "Method Not Allowed",
    "details": null
  }
}
```

### Request Validation Error (`422 Unprocessable Content`)

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "details": [
      {
        "loc": ["body", "field_name"],
        "message": "Input should be a valid integer",
        "type": "int_parsing"
      }
    ]
  }
}
```

### Unexpected Server Error (`500 Internal Server Error`)

```json
{
  "error": {
    "code": "INTERNAL_SERVER_ERROR",
    "message": "An unexpected internal server error occurred.",
    "details": null
  }
}
```

---

## 5. Connection Troubleshooting

1. **`Connection refused` on physical Android device:**
   - Do **not** use `http://localhost:8000` or `http://127.0.0.1:8000` on the device; on Android, `localhost` refers to the Android device itself.
   - Start Uvicorn bound to LAN interfaces during local testing on a trusted network:
     ```powershell
     uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
     ```
   - Ensure both your development computer and the Android device are on the same local Wi-Fi network (without AP/client isolation enabled).
   - Check Windows Defender Firewall / host firewall rules to allow inbound TCP traffic on port `8000` on your private network profile.
2. **`Connection refused` on Android Emulator:**
   - Use `http://10.0.2.2:8000` instead of `localhost`.
3. **Android Cleartext HTTP Blocked (`ERR_CLEARTEXT_NOT_PERMITTED`):**
   - For local `http://` development traffic only, ensure Android debug network security config allows cleartext traffic for local dev hosts; use HTTPS in staging/production.
4. **Unexpected `404 Not Found`:**
   - `/health` is at the root (`/health`), whereas assistant endpoints include the `/api/v1` prefix (`/api/v1/assistant/status`, `/api/v1/assistant/activate`, `/api/v1/assistant/deactivate`).
   - Remember `/activate` and `/deactivate` require `POST`, while `/status` and `/health` use `GET`.

