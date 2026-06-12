from django.contrib import admin
from .models import (
    Doctor, Patient, Appointment, WorkingHours,
    Hospital, Clinic,
    Medicine, Prescription, PrescriptionItem,
    LabResult, LabResultFile,
    Payment, Invoice,
    DoctorReview, Notification, AppointmentStatusLog,
)



@admin.register(Hospital)
class HospitalAdmin(admin.ModelAdmin):
    list_display = ['name', 'city', 'address']
    list_filter  = ['city']

@admin.register(Clinic)
class ClinicAdmin(admin.ModelAdmin):
    list_display = ['name', 'specialization', 'hospital']
    list_filter  = ['hospital__city', 'specialization']

@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ['user', 'specialization', 'phone']

@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ['user', 'date_of_birth', 'phone']

@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display   = ['patient', 'doctor', 'date_time', 'status', 'duration']
    list_filter    = ['status', 'doctor']
    date_hierarchy = 'date_time'

@admin.register(WorkingHours)
class WorkingHoursAdmin(admin.ModelAdmin):
    list_display = ['doctor', 'day_of_week', 'start_time', 'end_time']
    list_filter  = ['doctor', 'day_of_week']


# ── Nowe ─────────────────────────────────────────────

@admin.register(Medicine)
class MedicineAdmin(admin.ModelAdmin):
    list_display  = ['name', 'active_substance', 'form', 'requires_prescription']
    list_filter   = ['requires_prescription']
    search_fields = ['name', 'active_substance']


class PrescriptionItemInline(admin.TabularInline):
    model = PrescriptionItem
    extra = 1

@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ['pk', 'appointment', 'status', 'issued_at', 'valid_until']
    list_filter  = ['status']
    inlines      = [PrescriptionItemInline]


class LabResultFileInline(admin.TabularInline):
    model = LabResultFile
    extra = 0

@admin.register(LabResult)
class LabResultAdmin(admin.ModelAdmin):
    list_display = ['test_name', 'test_type', 'appointment', 'is_abnormal', 'ordered_at']
    list_filter  = ['test_type', 'is_abnormal']
    inlines      = [LabResultFileInline]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['pk', 'appointment', 'amount', 'method', 'status', 'created_at']
    list_filter  = ['status', 'method']

@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ['invoice_number', 'payment', 'buyer_name', 'issued_at']
    search_fields = ['invoice_number', 'buyer_name', 'nip']

@admin.register(DoctorReview)
class DoctorReviewAdmin(admin.ModelAdmin):
    list_display = ['appointment', 'rating', 'is_visible', 'created_at']
    list_filter  = ['rating', 'is_visible']

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ['user', 'type', 'title', 'is_read', 'created_at']
    list_filter  = ['type', 'is_read']

@admin.register(AppointmentStatusLog)
class AppointmentStatusLogAdmin(admin.ModelAdmin):
    list_display = ['appointment', 'old_status', 'new_status', 'changed_at', 'changed_by']
    list_filter  = ['new_status', 'old_status']
    readonly_fields = ['appointment', 'old_status', 'new_status', 'changed_at', 'changed_by']