from .strategies import active_backend


def sms_backend(request):
    """Expose the active SMS strategy name to every template (header badge)."""
    return {"sms_backend": active_backend()}
