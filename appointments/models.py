from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from datetime import timedelta
from decimal import Decimal, InvalidOperation
class Hospital(models.Model):
    name    = models.CharField(max_length=200, verbose_name='Nazwa szpitala')
    city    = models.CharField(max_length=100, verbose_name='Miasto')
    address = models.CharField(max_length=255, verbose_name='Adres')

    class Meta:
        ordering = ['city', 'name']

    def __str__(self):
        return f"{self.name} ({self.city})"


class Clinic(models.Model):
    hospital       = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name='clinics')
    name           = models.CharField(max_length=200, verbose_name='Nazwa przychodni')
    specialization = models.CharField(max_length=100, verbose_name='Specjalizacja')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} – {self.hospital.name}"


class Doctor(models.Model):
    DURATION_CHOICES = [
        (15, '15 minut'),
        (30, '30 minut'),
        (45, '45 minut'),
        (60, '1 godzina'),
    ]
    user                 = models.OneToOneField(User, on_delete=models.CASCADE, related_name='doctor_profile')
    specialization       = models.CharField(max_length=100, verbose_name='Specjalizacja')
    phone                = models.CharField(max_length=20, blank=True)
    appointment_duration = models.IntegerField(choices=DURATION_CHOICES, default=30)
    clinics              = models.ManyToManyField(Clinic, blank=True, related_name='doctors',
                                                  verbose_name='Przychodnie') 

    def __str__(self):
        return f"Dr. {self.user.get_full_name()} – {self.specialization}"


class Patient(models.Model):
    user          = models.OneToOneField(User, on_delete=models.CASCADE, related_name='patient_profile')
    date_of_birth = models.DateField(null=True, blank=True)
    phone         = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return self.user.get_full_name()


class Appointment(models.Model):
    STATUS_CHOICES = [
        ('pending',   'Oczekująca'),
        ('confirmed', 'Potwierdzona'),
        ('cancelled', 'Anulowana'),
        ('done',      'Odbyta'),
    ]
    doctor    = models.ForeignKey(Doctor,  on_delete=models.CASCADE, related_name='appointments')
    patient   = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name='appointments')
    clinic    = models.ForeignKey(Clinic,  on_delete=models.SET_NULL,  # ← NOWE
                                  null=True, blank=True, related_name='appointments')
    date_time = models.DateTimeField()
    duration  = models.PositiveIntegerField(default=30)
    status    = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    notes         = models.TextField(blank=True, verbose_name="Notatki pacjenta przy rezerwacji")
    doctor_notes  = models.TextField(blank=True, verbose_name="Notatki lekarza po wizycie")
    patient_notes = models.TextField(blank=True, verbose_name="Notatki pacjenta po wizycie")

    class Meta:
        ordering = ['date_time']
        constraints = [
            models.UniqueConstraint(fields=['doctor', 'date_time'], name='unique_doctor_slot')
        ]

    def get_end_time(self):
        return self.date_time + timedelta(minutes=self.duration)

    def clean(self):
        from datetime import timedelta

        if self.status == 'cancelled' or not self.date_time:
            return

        end = self.get_end_time()

        if self.doctor_id:
            doctor_conflicts = Appointment.objects.filter(
                doctor_id=self.doctor_id,
                status__in=['pending', 'confirmed'],
            ).exclude(pk=self.pk)

            for appt in doctor_conflicts:
                if self.date_time < appt.get_end_time() and appt.date_time < end:
                    raise ValidationError(
                        f'Lekarz ma już wizytę w tym czasie: '
                        f'{appt.date_time:%H:%M}–{appt.get_end_time():%H:%M}.'
                    )

        if self.patient_id:
            patient_conflicts = Appointment.objects.filter(
                patient_id=self.patient_id,
                status__in=['pending', 'confirmed'],
            ).exclude(pk=self.pk)

            for appt in patient_conflicts:
                if self.date_time < appt.get_end_time() and appt.date_time < end:
                    raise ValidationError(
                        f'Masz już wizytę w tym czasie: '
                        f'{appt.date_time:%H:%M}–{appt.get_end_time():%H:%M}.'
                    )
    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)


    def __str__(self):
        return f"{self.patient} → {self.doctor} | {self.date_time:%Y-%m-%d %H:%M}"


class WorkingHours(models.Model):
    DAY_CHOICES = [
        (0, 'Poniedziałek'), (1, 'Wtorek'), (2, 'Środa'),
        (3, 'Czwartek'), (4, 'Piątek'), (5, 'Sobota'), (6, 'Niedziela'),
    ]
    doctor      = models.ForeignKey(Doctor,  on_delete=models.CASCADE, related_name='working_hours')
    clinic      = models.ForeignKey(Clinic,  on_delete=models.CASCADE,  # ← NOWE
                                    related_name='working_hours', null=True, blank=True)
    day_of_week = models.IntegerField(choices=DAY_CHOICES)
    start_time  = models.TimeField()
    end_time    = models.TimeField()

    class Meta:
        ordering = ['day_of_week', 'start_time']

    def clean(self):
        if not self.doctor_id or self.day_of_week is None or not self.start_time or not self.end_time:
            return

        overlapping = WorkingHours.objects.filter(
            doctor_id=self.doctor_id,
            clinic_id=self.clinic_id,
            day_of_week=self.day_of_week,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
        ).exclude(pk=self.pk)

        if overlapping.exists():
            existing = overlapping.first()
            raise ValidationError(
                f'Ten blok nakłada się z istniejącym: '
                f'{existing.start_time:%H:%M}–{existing.end_time:%H:%M}.'
            )



    def __str__(self):
        clinic_str = f" @ {self.clinic.name}" if self.clinic else ""
        return f"{self.get_day_of_week_display()}: {self.start_time:%H:%M}–{self.end_time:%H:%M}{clinic_str}"



class Medicine(models.Model):
    """Słownik leków – wypełniany przez admina."""
    name           = models.CharField(max_length=200, verbose_name='Nazwa leku')
    active_substance = models.CharField(max_length=200, blank=True, verbose_name='Substancja czynna')
    form           = models.CharField(max_length=100, blank=True, verbose_name='Postać (tabletka, syrop…)')
    requires_prescription = models.BooleanField(default=True, verbose_name='Na receptę')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Prescription(models.Model):
    """Recepta wystawiona przez lekarza po wizycie."""
    STATUS_CHOICES = [
        ('issued',    'Wystawiona'),
        ('dispensed', 'Zrealizowana'),
        ('cancelled', 'Anulowana'),
    ]
    appointment = models.OneToOneField(
        Appointment, on_delete=models.CASCADE, related_name='prescription',
        verbose_name='Wizyta'
    )
    issued_at   = models.DateTimeField(auto_now_add=True)
    valid_until = models.DateField(verbose_name='Ważna do')
    status      = models.CharField(max_length=10, choices=STATUS_CHOICES, default='issued')
    notes       = models.TextField(blank=True, verbose_name='Uwagi')

    class Meta:
        ordering = ['-issued_at']

    def __str__(self):
        return f"Recepta #{self.pk} – {self.appointment.patient}"

    def clean(self):
        if self.appointment.status != 'done':
            raise ValidationError('Receptę można wystawić tylko po odbytej wizycie.')


class PrescriptionItem(models.Model):
    """Pojedynczy lek na recepcie."""
    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name='items')
    medicine     = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name='prescription_items')
    dosage       = models.CharField(max_length=100, verbose_name='Dawkowanie (np. 2×1 tabletka)')
    quantity     = models.CharField(max_length=50,  verbose_name='Ilość (np. 1 opakowanie)')
    notes        = models.TextField(blank=True, verbose_name='Uwagi do leku')

    def __str__(self):
        return f"{self.medicine.name} – {self.dosage}"


class LabResult(models.Model):
    """Wynik badania laboratoryjnego powiązany z wizytą."""
    TYPE_CHOICES = [
        ('blood',    'Morfologia krwi'),
        ('urine',    'Badanie moczu'),
        ('imaging',  'Obrazowanie (RTG/USG/MRI)'),
        ('culture',  'Posiew'),
        ('other',    'Inne'),
    ]
    appointment  = models.ForeignKey(
        Appointment, on_delete=models.CASCADE, related_name='lab_results',
        verbose_name='Wizyta'
    )
    test_type    = models.CharField(max_length=10, choices=TYPE_CHOICES, default='other', verbose_name='Rodzaj badania')
    test_name    = models.CharField(max_length=200, verbose_name='Nazwa badania')
    result_text  = models.TextField(blank=True, verbose_name='Wynik (opis)')
    result_value = models.CharField(max_length=100, blank=True, verbose_name='Wartość liczbowa')
    unit         = models.CharField(max_length=30, blank=True, verbose_name='Jednostka')
    reference_range = models.CharField(max_length=100, blank=True, verbose_name='Zakres referencyjny')
    is_abnormal  = models.BooleanField(default=False, verbose_name='Wynik nieprawidłowy')
    ordered_at   = models.DateTimeField(auto_now_add=True)
    resulted_at  = models.DateTimeField(null=True, blank=True, verbose_name='Data wyniku')

    class Meta:
        ordering = ['-ordered_at']

    def __str__(self):
        return f"{self.test_name} ({self.appointment.patient})"


class LabResultFile(models.Model):
    """Plik (PDF/obraz) dołączony do wyniku badania."""
    lab_result  = models.ForeignKey(LabResult, on_delete=models.CASCADE, related_name='files')
    file        = models.FileField(upload_to='lab_results/', verbose_name='Plik')
    description = models.CharField(max_length=200, blank=True, verbose_name='Opis')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Plik #{self.pk} – {self.lab_result.test_name}"


class Payment(models.Model):
    """Płatność za wizytę – tworzona automatycznie przez sygnał."""
    METHOD_CHOICES = [
        ('cash',   'Gotówka'),
        ('card',   'Karta'),
        ('nfz',    'NFZ'),
        ('online', 'Online'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Oczekująca'),
        ('paid',    'Opłacona'),
        ('refunded','Zwrócona'),
    ]
    appointment = models.OneToOneField(
        Appointment, on_delete=models.CASCADE, related_name='payment',
        verbose_name='Wizyta'
    )
    amount     = models.DecimalField(max_digits=8, decimal_places=2, default=0, verbose_name='Kwota (PLN)')
    method     = models.CharField(max_length=10, choices=METHOD_CHOICES, default='cash')
    status     = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at    = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def clean(self):
        if self.amount is not None:
            try:
                amount = Decimal(str(self.amount))
            except (InvalidOperation, ValueError):
                raise ValidationError('Kwota płatności musi być liczbą.')
            if amount < 0:
                raise ValidationError('Kwota płatności nie może być ujemna.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Płatność #{self.pk} – {self.amount} PLN ({self.get_status_display()})"

class Invoice(models.Model):
    """Faktura 1:1 z płatnością."""
    payment       = models.OneToOneField(Payment, on_delete=models.CASCADE, related_name='invoice')
    invoice_number = models.CharField(max_length=50, unique=True, verbose_name='Numer faktury')
    issued_at     = models.DateTimeField(auto_now_add=True)
    buyer_name    = models.CharField(max_length=200, verbose_name='Nabywca')
    buyer_address = models.TextField(blank=True, verbose_name='Adres nabywcy')
    nip           = models.CharField(max_length=20, blank=True, verbose_name='NIP')
    notes         = models.TextField(blank=True)

    def __str__(self):
        return f"Faktura {self.invoice_number}"


class DoctorReview(models.Model):
    """Ocena lekarza wystawiona przez pacjenta po odbytej wizycie."""
    appointment = models.OneToOneField(
        Appointment, on_delete=models.CASCADE, related_name='review',
        verbose_name='Wizyta'
    )
    rating      = models.PositiveSmallIntegerField(
        choices=[(i, f'{i} ★') for i in range(1, 6)],
        verbose_name='Ocena (1–5)'
    )
    comment     = models.TextField(blank=True, verbose_name='Komentarz')
    created_at  = models.DateTimeField(auto_now_add=True)
    is_visible  = models.BooleanField(default=True, verbose_name='Widoczna publicznie')

    class Meta:
        ordering = ['-created_at']

    def clean(self):
        if self.appointment.status != 'done':
            raise ValidationError('Ocenę można wystawić tylko po odbytej wizycie.')

    def __str__(self):
        return f"Ocena {self.rating}★ – {self.appointment.doctor} od {self.appointment.patient}"


class Notification(models.Model):
    """Powiadomienia dla użytkowników – tworzone przez sygnały."""
    TYPE_CHOICES = [
        ('appointment_new',       'Nowa wizyta'),
        ('appointment_confirmed', 'Wizyta potwierdzona'),
        ('appointment_cancelled', 'Wizyta anulowana'),
        ('appointment_done',      'Wizyta odbyta'),
        ('payment_pending',       'Oczekująca płatność'),
        ('lab_result',            'Nowy wynik badania'),
        ('prescription',          'Nowa recepta'),
        ('review_request',        'Prośba o ocenę'),
        ('system',                'Systemowe'),
    ]
    user        = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    type        = models.CharField(max_length=30, choices=TYPE_CHOICES, default='system')
    title       = models.CharField(max_length=200)
    message     = models.TextField()
    is_read     = models.BooleanField(default=False)
    created_at  = models.DateTimeField(auto_now_add=True)
    appointment = models.ForeignKey(
        Appointment, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='notifications'
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_type_display()}] {self.title} → {self.user.username}"


class AppointmentStatusLog(models.Model):
    """
    Historia zmian statusu wizyty.
    Pseudo-trigger: wypełniany przez sygnał pre_save na Appointment.
    """
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='status_logs')
    old_status  = models.CharField(max_length=10, blank=True)
    new_status  = models.CharField(max_length=10)
    changed_at  = models.DateTimeField(auto_now_add=True)
    changed_by  = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='status_changes'
    )
    note        = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['-changed_at']

    def __str__(self):
        return f"#{self.appointment_id}: {self.old_status} → {self.new_status}"