from django.db import models


class SMSLog(models.Model):
    """One sending attempt. `status` is the backend's state, or 'failed' if we never got one."""

    FAILED = "failed"
    FINAL_STATUSES = {"delivered", "undelivered", "failed"}

    recipient = models.CharField(max_length=254)  # phone number, or email address for the email backend
    body = models.TextField()
    status = models.CharField(max_length=20)
    backend_used = models.CharField(max_length=20)
    provider_sid = models.CharField(max_length=64, blank=True)
    error_message = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.recipient} ({self.status})"

    @property
    def can_refresh(self):
        """Only messages a status-tracking backend accepted, and that haven't reached a final state."""
        from .strategies import SENDERS

        sender = SENDERS.get(self.backend_used)
        return (
            bool(self.provider_sid)
            and self.status not in self.FINAL_STATUSES
            and bool(sender and sender.supports_status)
        )
