from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import SMSForm
from .models import SMSLog
from .strategies import SMSError, active_backend, get_sms_sender

SUCCESS_NOTES = {
    "console": "Simulated only: the message was written to the container logs (docker compose logs web).",
    "email": "Delivered to the recipient's mail server.",
    "smsgate": "Your phone still has to send it, and delivery isn't confirmed yet. Check History for updates.",
    "twilio": "Twilio accepted it; delivery isn't confirmed yet. Check History for updates.",
}


def send_sms_view(request):
    if request.method == "POST":
        form = SMSForm(request.POST)
        if form.is_valid():
            to = form.cleaned_data["recipient"]
            body = form.cleaned_data["message"]
            backend = active_backend()
            try:
                # Strategy pattern: the view only knows the SMSSender interface.
                result = get_sms_sender().send(to, body)
            except SMSError as exc:
                SMSLog.objects.create(
                    recipient=to,
                    body=body,
                    status=SMSLog.FAILED,
                    backend_used=backend,
                    error_message=exc.user_message[:300],
                )
                messages.error(request, exc.user_message)
            else:
                SMSLog.objects.create(
                    recipient=to,
                    body=body,
                    status=result["status"],
                    backend_used=backend,
                    provider_sid=result.get("sid", ""),
                )
                messages.success(
                    request,
                    f"Message {result['status']} via {backend}. {SUCCESS_NOTES.get(backend, '')}",
                )
                return redirect("send_sms")  # Post/Redirect/Get avoids double sends
    else:
        form = SMSForm()
    return render(request, "sms_app/send.html", {"form": form})


def history_view(request):
    logs = SMSLog.objects.all()[:50]
    return render(request, "sms_app/history.html", {"logs": logs})


def detail_view(request, pk):
    return render(request, "sms_app/detail.html", {"log": get_object_or_404(SMSLog, pk=pk)})


def delete_view(request, pk):
    log = get_object_or_404(SMSLog, pk=pk)
    if request.method == "POST":
        log.delete()
        messages.success(request, f"Deleted the message to {log.recipient}.")
        return redirect("history")
    return render(request, "sms_app/confirm_delete.html", {"log": log})


@require_POST
def refresh_status_view(request, pk):
    log = get_object_or_404(SMSLog, pk=pk)
    if not log.can_refresh:
        messages.error(request, "This message has no status to check.")
        return redirect("history")
    try:
        # Ask the backend that sent it, even if SMS_BACKEND changed since.
        log.status = get_sms_sender(log.backend_used).fetch_status(log.provider_sid)
        log.save(update_fields=["status", "updated_at"])
    except SMSError as exc:
        messages.error(request, exc.user_message)
    else:
        messages.info(request, f"Status for {log.recipient}: {log.status}.")
    return redirect("history")
