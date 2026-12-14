"""Strategy pattern for sending messages.

- SMSSender is the strategy interface: send(to, body) -> dict.
- ConsoleSMSSender, EmailSender, SMSGateSMSSender and TwilioSMSSender are the
  concrete, interchangeable strategies.
- get_sms_sender() is the context/selector: it reads SMS_BACKEND and returns the
  matching strategy, so views never depend on a specific provider.

Every failure becomes an SMSError with a message that is safe to show to the
user. Credentials and raw provider responses are never shown; details go to
the server log only.
"""
import logging
import smtplib
from abc import ABC, abstractmethod

import requests
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


class SMSError(Exception):
    """Base class. `user_message` is safe to display."""

    def __init__(self, user_message):
        super().__init__(user_message)
        self.user_message = user_message


class SMSConfigurationError(SMSError):
    """Missing or rejected credentials, or an unknown backend."""


class SMSProviderError(SMSError):
    """The provider refused the request or answered unexpectedly."""


class SMSConnectionError(SMSError):
    """Couldn't reach the provider (network down, timeout)."""


def _require(names, backend):
    missing = [n for n in names if not getattr(settings, n, "")]
    if missing:
        logger.error("%s backend settings missing: %s", backend, ", ".join(missing))
        raise SMSConfigurationError(
            f"SMS_BACKEND={backend} isn't set up. Missing settings: {', '.join(missing)}. "
            "Add them to .env, or switch to SMS_BACKEND=console."
        )


class SMSSender(ABC):
    name = ""
    supports_status = False  # True if fetch_status() can ask the provider for updates

    @abstractmethod
    def send(self, to: str, body: str) -> dict:
        """Send one message. Return {"status": str, "sid": str}. Raise SMSError on failure."""

    def fetch_status(self, sid: str) -> str:
        raise SMSProviderError("This backend can't check delivery status.")


class ConsoleSMSSender(SMSSender):
    """Free default: writes the message to the container logs only."""

    name = "console"

    def send(self, to, body):
        logger.info("[ConsoleSMSSender] To: %s | Body: %s", to, body)
        return {"status": "sent (simulated)", "sid": ""}


class EmailSender(SMSSender):
    """Free alternative: delivers the message by email through Gmail SMTP."""

    name = "email"

    def __init__(self):
        _require(("EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD"), self.name)

    def send(self, to, body):
        try:
            send_mail("New message from SMS app", body, settings.DEFAULT_FROM_EMAIL, [to])
        except smtplib.SMTPAuthenticationError as exc:
            raise SMSConfigurationError(
                "Gmail rejected the login. Use a Gmail App Password in EMAIL_HOST_PASSWORD."
            ) from exc
        except smtplib.SMTPException as exc:
            logger.warning("SMTP error: %s", exc)
            raise SMSProviderError("The email server rejected the message.") from exc
        except OSError as exc:
            logger.warning("SMTP connection error: %s", exc)
            raise SMSConnectionError("Couldn't reach the email server. Try again in a moment.") from exc
        return {"status": "sent (email)", "sid": ""}


class SMSGateSMSSender(SMSSender):
    """SMSGate (https://sms-gate.app): your own Android phone as an SMS gateway."""

    name = "smsgate"
    supports_status = True

    def __init__(self):
        _require(("SMSGATE_USERNAME", "SMSGATE_PASSWORD"), self.name)

    def _request(self, method, path, **kwargs):
        """Call the gateway and return its parsed JSON, or raise an SMSError."""
        url = settings.SMSGATE_BASE_URL.rstrip("/") + path
        auth = (settings.SMSGATE_USERNAME, settings.SMSGATE_PASSWORD)
        try:
            response = requests.request(
                method, url, auth=auth, timeout=settings.SMSGATE_TIMEOUT_SECONDS, **kwargs
            )
        except requests.exceptions.Timeout as exc:
            logger.warning("Gateway timeout: %s", exc)
            raise SMSConnectionError(
                "The SMS gateway took too long to respond. Try again in a moment."
            ) from exc
        except requests.exceptions.RequestException as exc:
            logger.warning("Gateway connection error: %s", exc)
            raise SMSConnectionError(
                "Couldn't reach the SMS gateway. Check your internet connection and SMSGATE_BASE_URL."
            ) from exc

        if response.status_code in (401, 403):
            raise SMSConfigurationError(
                "The SMS gateway rejected the username or password. "
                "Copy them again from the SMSGate app's Cloud Server section."
            )
        if response.status_code == 404:
            raise SMSProviderError("The gateway couldn't find that message.")
        if response.status_code >= 500:
            logger.warning("Gateway server error %s: %s", response.status_code, response.text[:200])
            raise SMSProviderError("The SMS gateway is having problems. Try again later.")
        if not response.ok:
            logger.warning("Gateway rejected request %s: %s", response.status_code, response.text[:200])
            raise SMSProviderError(
                f"The gateway rejected the message (HTTP {response.status_code}). "
                "Check the phone number and message, then try again."
            )
        try:
            return response.json()
        except ValueError as exc:
            raise SMSProviderError("The SMS gateway sent back an unexpected response.") from exc

    def send(self, to, body):
        data = self._request(
            "POST", "/messages", json={"textMessage": {"text": body}, "phoneNumbers": [to]}
        )
        message_id = data.get("id")
        if not message_id:
            logger.warning("Gateway response had no message id: %s", data)
            raise SMSProviderError("The SMS gateway didn't confirm the message. Please try again.")
        return {"status": str(data.get("state") or "pending").lower(), "sid": str(message_id)}

    def fetch_status(self, sid):
        state = self._request("GET", f"/messages/{sid}").get("state")
        if not state:
            raise SMSProviderError("The gateway didn't report a status for that message.")
        return str(state).lower()


class TwilioSMSSender(SMSSender):
    """Optional paid backend. Needs a Twilio account."""

    name = "twilio"
    supports_status = True

    def __init__(self):
        _require(("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER"), self.name)
        from twilio.rest import Client  # imported lazily: only needed for this backend

        self.client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        self.from_number = settings.TWILIO_PHONE_NUMBER

    def _call(self, fn):
        from twilio.base.exceptions import TwilioException

        try:
            return fn()
        except TwilioException as exc:
            logger.warning("Twilio error: %s", exc)
            raise SMSProviderError("Twilio rejected the request. Check your Twilio settings.") from exc
        except requests.exceptions.RequestException as exc:
            raise SMSConnectionError("Couldn't reach Twilio. Try again in a moment.") from exc

    def send(self, to, body):
        msg = self._call(lambda: self.client.messages.create(to=to, from_=self.from_number, body=body))
        return {"status": str(msg.status or "queued").lower(), "sid": msg.sid}

    def fetch_status(self, sid):
        return str(self._call(lambda: self.client.messages(sid).fetch().status)).lower()


SENDERS = {cls.name: cls for cls in (ConsoleSMSSender, EmailSender, SMSGateSMSSender, TwilioSMSSender)}


def active_backend() -> str:
    return settings.SMS_BACKEND


def get_sms_sender(name=None) -> SMSSender:
    """Return the strategy for `name` (default: SMS_BACKEND). Raises SMSConfigurationError."""
    name = name or active_backend()
    if name not in SENDERS:
        raise SMSConfigurationError(
            f"Unknown SMS_BACKEND '{name}'. Use one of: {', '.join(SENDERS)}."
        )
    return SENDERS[name]()
