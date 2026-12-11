"""HTTP JSON adapters for SMS, email and push gateways; credentials stay in environment variables."""
import os
import httpx


class HttpJsonSender:
    def __init__(self, endpoint_env: str, token_env: str):
        self.endpoint = os.getenv(endpoint_env, "").strip()
        self.token = os.getenv(token_env, "").strip()

    def send(self, recipient: str, message: str) -> None:
        if not self.endpoint:
            raise RuntimeError("Notification provider endpoint is not configured")
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        response = httpx.post(self.endpoint, json={"to": recipient, "message": message}, headers=headers, timeout=8.0)
        response.raise_for_status()


def configured_senders() -> dict:
    return {
        "sms": HttpJsonSender("SMS_PROVIDER_URL", "SMS_PROVIDER_TOKEN"),
        "push": HttpJsonSender("PUSH_PROVIDER_URL", "PUSH_PROVIDER_TOKEN"),
        "email": HttpJsonSender("EMAIL_PROVIDER_URL", "EMAIL_PROVIDER_TOKEN"),
    }
