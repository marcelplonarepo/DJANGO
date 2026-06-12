from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from django.utils import timezone

from .models import WorkingHours, Appointment


# ─────────────────────────────────────────────
#  Walidacja nakładania się godzin pracy (było już wcześniej)
# ─────────────────────────────────────────────

@receiver(pre_save, sender=WorkingHours)
def working_hours_overlap_check(sender, instance, **kwargs):
    """Walidacja nakładania się bloków godzin pracy lekarza."""
    instance.clean()


# ─────────────────────────────────────────────
#  Pomocnik: zapamiętaj stary status przed zapisem
#  (zastępuje trigger BEFORE UPDATE w PostgreSQL)
# ─────────────────────────────────────────────

@receiver(pre_save, sender=Appointment)
def appointment_remember_old_status(sender, instance, **kwargs):
    """Zapamiętuje stary status wizyty, żeby post_save wiedział co się zmieniło."""
    if instance.pk:
        try:
            instance._old_status = Appointment.objects.get(pk=instance.pk).status
        except Appointment.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None  # nowy rekord


# ─────────────────────────────────────────────
#  Logowanie zmian statusu
#  (zastępuje trigger trg_appointment_status_change + proc_log_appointment_status_change)
# ─────────────────────────────────────────────

def _get_status_label(status):
    labels = {
        'pending':   'Oczekująca',
        'confirmed': 'Potwierdzona',
        'cancelled': 'Anulowana',
        'done':      'Odbyta',
    }
    return labels.get(status, status)


@receiver(post_save, sender=Appointment)
def appointment_log_status_change(sender, instance, created, **kwargs):
    """Zapisuje log zmiany statusu wizyty."""
    from .models import AppointmentStatusLog

    old_status = getattr(instance, '_old_status', None)

    if created:
        # Nowa wizyta — logujemy jako '' -> 'pending'
        AppointmentStatusLog.objects.create(
            appointment=instance,
            old_status='',
            new_status=instance.status,
            note=f'Automatyczny log: wizyta utworzona → {_get_status_label(instance.status)}',
        )
        return

    if old_status is not None and old_status != instance.status:
        AppointmentStatusLog.objects.create(
            appointment=instance,
            old_status=old_status,
            new_status=instance.status,
            note=(
                f'Automatyczny log: '
                f'{_get_status_label(old_status)} → {_get_status_label(instance.status)}'
            ),
        )


# ─────────────────────────────────────────────
#  Powiadomienia
#  (zastępuje proc_create_appointment_notifications)
# ─────────────────────────────────────────────

def _create_notification(user, ntype, title, message, appointment):
    from .models import Notification
    Notification.objects.create(
        user=user,
        type=ntype,
        title=title,
        message=message,
        appointment=appointment,
    )


@receiver(post_save, sender=Appointment)
def appointment_notifications(sender, instance, created, **kwargs):
    """Tworzy powiadomienia dla pacjenta i lekarza."""
    try:
        patient_user = instance.patient.user
        doctor_user  = instance.doctor.user
    except Exception:
        return  # brak powiązanego użytkownika (np. dane testowe)

    doctor_name  = doctor_user.get_full_name()
    patient_name = patient_user.get_full_name()

    from django.utils.timezone import localtime
    dt_label = localtime(instance.date_time).strftime('%d.%m.%Y o %H:%M')

    old_status = getattr(instance, '_old_status', None)

    # ── Nowa wizyta ──────────────────────────────
    if created:
        _create_notification(
            patient_user, 'appointment_new',
            'Wizyta umówiona',
            f'Twoja wizyta u Dr. {doctor_name} została umówiona na {dt_label}.',
            instance,
        )
        _create_notification(
            doctor_user, 'appointment_new',
            'Nowa wizyta w kalendarzu',
            f'Pacjent {patient_name} umówił wizytę na {dt_label}.',
            instance,
        )
        return

    # ── Zmiana statusu ───────────────────────────
    if old_status is None or old_status == instance.status:
        return

    if instance.status == 'confirmed':
        _create_notification(
            patient_user, 'appointment_confirmed',
            'Wizyta potwierdzona',
            f'Dr. {doctor_name} potwierdził(a) Twoją wizytę dnia {dt_label}.',
            instance,
        )

    elif instance.status == 'cancelled':
        _create_notification(
            patient_user, 'appointment_cancelled',
            'Wizyta anulowana',
            f'Wizyta dnia {dt_label} została anulowana.',
            instance,
        )

    elif instance.status == 'done':
        _create_notification(
            patient_user, 'appointment_done',
            'Wizyta odbyta',
            (
                f'Twoja wizyta u Dr. {doctor_name} została oznaczona jako odbyta. '
                f'Możesz teraz wystawić ocenę.'
            ),
            instance,
        )
        # Prośba o ocenę
        _create_notification(
            patient_user, 'review_request',
            'Oceń wizytę',
            f'Jak oceniasz wizytę u Dr. {doctor_name} z dnia {dt_label}?',
            instance,
        )


# ─────────────────────────────────────────────
#  Automatyczna płatność po oznaczeniu wizyty jako "done"
#  (zastępuje proc_create_payment_on_done)
# ─────────────────────────────────────────────

@receiver(post_save, sender=Appointment)
def appointment_create_payment_on_done(sender, instance, created, **kwargs):
    """Tworzy rekord płatności (pending) gdy wizyta zostaje oznaczona jako odbyta."""
    from .models import Payment

    if created:
        return

    old_status = getattr(instance, '_old_status', None)
    if old_status == instance.status:
        return

    if instance.status == 'done':
        Payment.objects.get_or_create(
            appointment=instance,
            defaults={
                'amount': 0,
                'method': 'cash',
                'status': 'pending',
            },
        )