from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from .decorators import patient_required, doctor_required
from django.contrib.auth.forms import AuthenticationForm
from .forms import RegisterForm
from .models import Appointment, Doctor, Patient
from django.contrib import messages
from .forms import BookAppointmentForm
from django.shortcuts import get_object_or_404
from django.db import transaction
from .models import WorkingHours
from .forms  import WorkingHoursForm, DoctorSettingsForm
import json
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from datetime import date, datetime
from .utils import get_available_slots
from .forms import DoctorClinicsForm
from .models import Hospital, Clinic
from django.core.exceptions import ValidationError
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST
from .forms import HospitalForm, ClinicForm

def index_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'appointments/index.html')


def register_view(request):
    if request.user.is_authenticated:     
        return redirect('dashboard')
    if request.method == 'POST':
        form = RegisterForm(request.POST)

        print("=== REJESTRACJA ===")
        print("POST data:", request.POST)
        print("Form valid:", form.is_valid())

        if not form.is_valid():
            print("Błędy formularza:", form.errors)
            return render(request, 'appointments/register.html', {'form': form})

        try:
            with transaction.atomic(): 
                user = form.save(commit=False)
                user.first_name = form.cleaned_data['first_name']
                user.last_name = form.cleaned_data['last_name']
                user.email = form.cleaned_data['email']
                user.save()
                print("✓ User zapisany:", user.pk, user.username)

                role = form.cleaned_data['role']
                phone = form.cleaned_data.get('phone', '')
                print("Rola:", role)

                if role == 'doctor':
                    doc = Doctor.objects.create(
                        user=user,
                        specialization=form.cleaned_data['specialization'],
                        phone=phone,
                    )
                    print("✓ Doctor zapisany:", doc.pk)
                else:
                    pat = Patient.objects.create(user=user, phone=phone)
                    print("✓ Patient zapisany:", pat.pk)

        except Exception as e:
            print("❌ BŁĄD:", e)
            form.add_error(None, f'Błąd rejestracji: {e}')
            return render(request, 'appointments/register.html', {'form': form})

        login(request, user)
        return redirect('dashboard')

    else:
        form = RegisterForm()

    return render(request, 'appointments/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:       
        return redirect('dashboard')
    if request.method == 'POST':
        form = AuthenticationForm(data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            return redirect('dashboard')
    else:
        form = AuthenticationForm()

    return render(request, 'appointments/login.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def dashboard_view(request):
    """Przekierowuje do panelu zależnie od roli."""
    user = request.user

    if hasattr(user, 'doctor_profile'):
        return redirect('doctor_dashboard')
    elif hasattr(user, 'patient_profile'):
        return redirect('patient_dashboard')
    else:
        return redirect('admin_panel_home')


@patient_required
def patient_dashboard(request):
    patient = request.user.patient_profile
    upcoming = patient.appointments.filter(
        status__in=['pending', 'confirmed']
    ).select_related('doctor__user', 'clinic__hospital').order_by('date_time')

    past = patient.appointments.filter(
        status__in=['done', 'cancelled']
    ).select_related('doctor__user').prefetch_related('review').order_by('-date_time')[:10]

    return render(request, 'appointments/patient_dashboard.html', {
        'upcoming': upcoming,
        'past':     past,
    })


@patient_required
def book_appointment(request):
    patient = request.user.patient_profile

    if request.method == 'POST':
        form = BookAppointmentForm(request.POST)
        if form.is_valid():
            appointment         = form.save(commit=False)
            appointment.patient = patient
            appointment.duration = form.cleaned_data['doctor'].appointment_duration

            from django.utils import timezone
            from datetime import timedelta
            dt  = appointment.date_time
            dur = appointment.duration
            end = dt + timedelta(minutes=dur)

            patient_conflict = Appointment.objects.filter(
                patient=patient,
                status__in=['pending', 'confirmed'],
            ).exclude(pk=appointment.pk if appointment.pk else None)

            conflict_found = None
            for appt in patient_conflict:
                appt_end = appt.date_time + timedelta(minutes=appt.duration)
                if dt < appt_end and appt.date_time < end:
                    conflict_found = appt
                    break

            if conflict_found:
                form.add_error(
                    'date_time',
                    f'Masz już wizytę w tym czasie: '
                    f'{conflict_found.date_time:%d.%m.%Y %H:%M}–'
                    f'{(conflict_found.date_time + timedelta(minutes=conflict_found.duration)):%H:%M} '
                    f'u Dr. {conflict_found.doctor.user.get_full_name()}.'
                )
                return render(request, 'appointments/book_appointment.html', {'form': form})

            clinic_id = request.POST.get('clinic_id')
            if clinic_id:
                try:
                    appointment.clinic = Clinic.objects.get(pk=clinic_id)
                except Clinic.DoesNotExist:
                    pass

            appointment.save()
            messages.success(request, 'Wizyta została umówiona! ✅')
            return redirect('patient_dashboard')
    else:
        form = BookAppointmentForm()

    return render(request, 'appointments/book_appointment.html', {'form': form})

@patient_required
def cancel_appointment(request, pk):
    patient = request.user.patient_profile
    appointment = get_object_or_404(Appointment, pk=pk, patient=patient)

    if appointment.status in ('pending', 'confirmed'):
        appointment.status = 'cancelled'
        appointment.save()
        messages.success(request, 'Wizyta została anulowana.')
    else:
        messages.error(request, 'Tej wizyty nie można anulować.')

    return redirect('patient_dashboard')


@doctor_required
def doctor_dashboard(request):
    doctor = request.user.doctor_profile

    date_str = request.GET.get('date')
    appointments = doctor.appointments.select_related(
        'patient__user').order_by('date_time')

    if date_str:
        try:
            from datetime import datetime
            filter_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            appointments = appointments.filter(date_time__date=filter_date)
        except ValueError:
            pass
    else:
        from django.utils import timezone
        appointments = appointments.filter(
            date_time__date__gte=timezone.now().date())

    return render(request, 'appointments/doctor_dashboard.html', {
        'appointments': appointments,
        'date_str':     date_str or '',
        'medicines':    __import__('appointments.models', fromlist=['Medicine']).Medicine.objects.all(),
    })


@doctor_required
def change_appointment_status(request, pk, status):
    ALLOWED = ['confirmed', 'cancelled', 'done']
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    if status not in ALLOWED:
        if is_ajax:
            return JsonResponse({'error': 'Nieprawidłowy status.'}, status=400)
        messages.error(request, 'Nieprawidłowy status.')
        return redirect('doctor_dashboard')

    doctor = request.user.doctor_profile
    appointment = get_object_or_404(Appointment, pk=pk, doctor=doctor)

    appointment.status = status
    appointment.save(update_fields=['status'])

    if is_ajax:
        return JsonResponse({'ok': True, 'status': status, 'label': appointment.get_status_display()})

    messages.success(request, f'Status zmieniony na: {appointment.get_status_display()}')
    return redirect('doctor_dashboard')


@require_POST
@doctor_required
def save_doctor_notes(request, pk):
    """Zapisuje notatki lekarza po wizycie (status=done)."""
    try:
        doctor = request.user.doctor_profile
        appointment = get_object_or_404(Appointment, pk=pk, doctor=doctor)

        if appointment.status != 'done':
            return JsonResponse(
                {'error': f'Status wizyty: {appointment.status}. Notatki tylko dla odbytych.'},
                status=400
            )

        notes = request.POST.get('doctor_notes', '').strip()
        Appointment.objects.filter(pk=appointment.pk).update(doctor_notes=notes)
        return JsonResponse({'ok': True})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@require_POST
@patient_required
def save_patient_notes(request, pk):
    """Pacjent dodaje własną notatkę po wizycie (status=done)."""
    try:
        patient = request.user.patient_profile
        appointment = get_object_or_404(Appointment, pk=pk, patient=patient)

        if appointment.status != 'done':
            return JsonResponse(
                {'error': f'Status wizyty: {appointment.status}. Notatki tylko dla odbytych.'},
                status=400
            )

        notes = request.POST.get('patient_notes', '').strip()
        Appointment.objects.filter(pk=appointment.pk).update(patient_notes=notes)
        return JsonResponse({'ok': True})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@doctor_required
def doctor_schedule(request):
    doctor   = request.user.doctor_profile
    clinics  = doctor.clinics.select_related('hospital').all()

    settings_form = DoctorSettingsForm(instance=doctor)
    clinics_form  = DoctorClinicsForm(instance=doctor)

    def build_schedule_data():
        return {
            clinic.pk: {
                'clinic': clinic,
                'form':   WorkingHoursForm(prefix=f"clinic_{clinic.pk}"),
                'hours':  WorkingHours.objects.filter(doctor=doctor, clinic=clinic),
            }
            for clinic in clinics
        }

    schedule_data = build_schedule_data()

    if request.method == 'POST':

        if 'settings' in request.POST:
            settings_form = DoctorSettingsForm(request.POST, instance=doctor)
            if settings_form.is_valid():
                settings_form.save()
                messages.success(request, 'Ustawienia zapisane.')

        elif 'save_clinics' in request.POST:
            clinics_form = DoctorClinicsForm(request.POST, instance=doctor)
            if clinics_form.is_valid():
                clinics_form.save()
                messages.success(request, 'Przychodnie zapisane.')
                clinics = doctor.clinics.select_related('hospital').all()
                schedule_data = build_schedule_data()

        elif 'add_hours' in request.POST:
            clinic_id = request.POST.get('clinic_id')
            clinic = get_object_or_404(Clinic, pk=clinic_id, doctors=doctor)

            form = WorkingHoursForm(
                request.POST,
                prefix=f"clinic_{clinic_id}",
                instance=WorkingHours(
                    doctor=doctor,
                    clinic=clinic
                )
            )

            if form.is_valid():
                try:
                    form.save()
                    messages.success(request, f'Dodano godziny dla {clinic.name}.')
                except ValidationError as e:
                    messages.error(request, f'Kolizja godzin: {e.messages[0]}')
            else:
                messages.error(request, 'Błąd formularza lub kolizja godzin.')

            schedule_data[clinic.pk]['form'] = form
            schedule_data[clinic.pk]['hours'] = WorkingHours.objects.filter(
                doctor=doctor,
                clinic=clinic
            )

    hospitals = Hospital.objects.prefetch_related('clinics').order_by('city', 'name')

    return render(request, 'appointments/doctor_schedule.html', {
        'settings_form': settings_form,
        'clinics_form':  clinics_form,
        'schedule_data': schedule_data.values(),
        'hospitals':     hospitals,
    })


@doctor_required
def delete_working_hours(request, pk):
    doctor = request.user.doctor_profile
    wh     = get_object_or_404(WorkingHours, pk=pk, doctor=doctor)
    clinic_name = wh.clinic.name if wh.clinic else ''
    wh.delete()
    messages.success(request, f'Usunięto blok godzin{" dla " + clinic_name if clinic_name else ""}.')
    return redirect('doctor_schedule')

@doctor_required
@require_GET
def api_doctor_events(request):
    """Zwraca wizyty lekarza jako eventy dla FullCalendar."""
    doctor = request.user.doctor_profile
    appointments = doctor.appointments.select_related('patient__user').filter(
        status__in=['pending', 'confirmed', 'done']
    )

    STATUS_COLORS = {
        'pending':   '#f59e0b',
        'confirmed': '#16a34a',
        'done':      '#6b7280',
        'cancelled': '#ef4444',
    }

    events = []
    for a in appointments:
        events.append({
            'id':    a.pk,
            'title': f"{a.patient.user.get_full_name()} ({a.get_status_display()})",
            'start': a.date_time.strftime('%Y-%m-%dT%H:%M:%S'),
            'color': STATUS_COLORS.get(a.status, '#3b82f6'),
            'extendedProps': {
                'status':        a.status,
                'notes':         getattr(a, 'notes', ''),
                'doctor_notes':  getattr(a, 'doctor_notes', ''),
                'patient_notes': getattr(a, 'patient_notes', ''),
                'duration':      a.duration,
            }
        })

    return JsonResponse(events, safe=False)


@require_GET
def api_available_slots(request):
    from .models import Doctor, Clinic
    from datetime import datetime, date

    doctor_id  = request.GET.get('doctor_id')
    date_str   = request.GET.get('date')
    clinic_id  = request.GET.get('clinic_id') 

    if not doctor_id or not date_str:
        return JsonResponse({'error': 'Brak parametrów'}, status=400)

    try:
        doctor      = Doctor.objects.get(pk=doctor_id)
        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except (Doctor.DoesNotExist, ValueError):
        return JsonResponse({'error': 'Nieprawidłowe dane'}, status=400)

    if target_date < date.today():
        return JsonResponse({'slots': [], 'duration': doctor.appointment_duration})

    clinic = None
    if clinic_id:
        try:
            clinic = Clinic.objects.get(pk=clinic_id)
        except Clinic.DoesNotExist:
            pass

    slots = get_available_slots(doctor, target_date, clinic=clinic)

    if request.user.is_authenticated and hasattr(request.user, 'patient_profile'):
        from datetime import timedelta, time as dtime
        patient = request.user.patient_profile
        patient_appts = Appointment.objects.filter(
            patient=patient,
            status__in=['pending', 'confirmed'],
            date_time__date=target_date,
        )
        busy = []
        for a in patient_appts:
            busy.append((a.date_time.time(), (a.date_time + timedelta(minutes=a.duration)).time()))

        def slot_free(slot_str):
            h, m   = map(int, slot_str.split(':'))
            s_time = dtime(h, m)
            s_end  = (datetime.combine(target_date, s_time) + timedelta(minutes=doctor.appointment_duration)).time()
            for (b_start, b_end) in busy:
                if s_time < b_end and b_start < s_end:
                    return False
            return True

        slots = [s for s in slots if slot_free(s)]

    return JsonResponse({'slots': slots, 'duration': doctor.appointment_duration})
    
    
@require_GET
def api_cities(request):
    """Lista miast z dostępnymi lekarzami."""
    from .models import Hospital
    cities = Hospital.objects.filter(
        clinics__doctors__isnull=False
    ).values_list('city', flat=True).distinct().order_by('city')
    return JsonResponse(list(cities), safe=False)


@require_GET
def api_hospitals(request):
    """Szpitale w danym mieście z lekarzami."""
    from .models import Hospital
    city = request.GET.get('city', '')
    qs = Hospital.objects.filter(clinics__doctors__isnull=False)
    if city:
        qs = qs.filter(city=city)
    data = list(qs.distinct().values('id', 'name', 'city', 'address'))
    return JsonResponse(data, safe=False)


@require_GET
def api_clinics(request):
    """Przychodnie w danym szpitalu z lekarzami."""
    hospital_id = request.GET.get('hospital_id', '')
    qs = Clinic.objects.filter(doctors__isnull=False)
    if hospital_id:
        qs = qs.filter(hospital_id=hospital_id)
    data = list(qs.distinct().values('id', 'name', 'specialization'))
    return JsonResponse(data, safe=False)


@require_GET
def api_doctors(request):
    """Lekarze w danej przychodni."""
    clinic_id = request.GET.get('clinic_id', '')
    qs = Doctor.objects.select_related('user').filter(working_hours__isnull=False)
    if clinic_id:
        qs = qs.filter(clinics__id=clinic_id)
    data = [
        {
            'id':       d.pk,
            'name':     f"Dr. {d.user.get_full_name()}",
            'duration': d.appointment_duration,
            'duration_display': d.get_appointment_duration_display(),
        }
        for d in qs.distinct()
    ]
    return JsonResponse(data, safe=False)


@staff_member_required
def admin_panel_home(request):
    from .models import Medicine
    hospitals_count = Hospital.objects.count()
    clinics_count   = Clinic.objects.count()
    medicines_count = Medicine.objects.count()

    hospitals = Hospital.objects.prefetch_related('clinics').order_by('city', 'name')[:5]
    clinics   = Clinic.objects.select_related('hospital').order_by('hospital__city', 'hospital__name', 'name')[:5]

    return render(request, 'appointments/admin_panel/home.html', {
        'hospitals_count': hospitals_count,
        'clinics_count':   clinics_count,
        'medicines_count': medicines_count,
        'hospitals': hospitals,
        'clinics':   clinics,
    })



@staff_member_required
def hospital_list(request):
    q = request.GET.get('q', '').strip()

    hospitals = Hospital.objects.prefetch_related('clinics').order_by('city', 'name')

    if q:
        hospitals = hospitals.filter(
            models.Q(name__icontains=q) |
            models.Q(city__icontains=q) |
            models.Q(address__icontains=q)
        )

    return render(request, 'appointments/admin_panel/hospital_list.html', {
        'hospitals': hospitals,
        'q': q,
    })


@staff_member_required
def hospital_create(request):
    if request.method == 'POST':
        form = HospitalForm(request.POST)
        if form.is_valid():
            hospital = form.save()
            messages.success(request, f'Dodano szpital: {hospital.name}.')
            return redirect('hospital_list')
    else:
        form = HospitalForm()

    return render(request, 'appointments/admin_panel/hospital_form.html', {
        'form': form,
        'title': 'Dodaj szpital',
    })


@staff_member_required
def hospital_update(request, pk):
    hospital = get_object_or_404(Hospital, pk=pk)

    if request.method == 'POST':
        form = HospitalForm(request.POST, instance=hospital)
        if form.is_valid():
            form.save()
            messages.success(request, 'Szpital został zapisany.')
            return redirect('hospital_list')
    else:
        form = HospitalForm(instance=hospital)

    return render(request, 'appointments/admin_panel/hospital_form.html', {
        'form': form,
        'title': 'Edytuj szpital',
        'hospital': hospital,
    })


@staff_member_required
def hospital_detail(request, pk):
    hospital = get_object_or_404(Hospital.objects.prefetch_related('clinics'), pk=pk)
    clinics = hospital.clinics.all()

    return render(request, 'appointments/admin_panel/hospital_detail.html', {
        'hospital': hospital,
        'clinics': clinics,
    })


@staff_member_required
@require_POST
def hospital_delete(request, pk):
    hospital = get_object_or_404(Hospital, pk=pk)
    name = hospital.name
    hospital.delete()
    messages.success(request, f'Usunięto szpital: {name}.')
    return redirect('hospital_list')



@staff_member_required
def clinic_list(request):
    q = request.GET.get('q', '').strip()

    clinics = Clinic.objects.select_related('hospital').order_by('hospital__city', 'hospital__name', 'name')

    if q:
        clinics = clinics.filter(
            models.Q(name__icontains=q) |
            models.Q(specialization__icontains=q) |
            models.Q(hospital__name__icontains=q) |
            models.Q(hospital__city__icontains=q)
        )

    return render(request, 'appointments/admin_panel/clinic_list.html', {
        'clinics': clinics,
        'q': q,
    })


@staff_member_required
def clinic_create(request):
    if request.method == 'POST':
        form = ClinicForm(request.POST)
        if form.is_valid():
            clinic = form.save()
            messages.success(request, f'Dodano przychodnię: {clinic.name}.')
            return redirect('clinic_list')
    else:
        form = ClinicForm()

    return render(request, 'appointments/admin_panel/clinic_form.html', {
        'form': form,
        'title': 'Dodaj przychodnię',
    })


@staff_member_required
def clinic_update(request, pk):
    clinic = get_object_or_404(Clinic, pk=pk)

    if request.method == 'POST':
        form = ClinicForm(request.POST, instance=clinic)
        if form.is_valid():
            form.save()
            messages.success(request, 'Przychodnia została zapisana.')
            return redirect('clinic_list')
    else:
        form = ClinicForm(instance=clinic)

    return render(request, 'appointments/admin_panel/clinic_form.html', {
        'form': form,
        'title': 'Edytuj przychodnię',
        'clinic': clinic,
    })


@staff_member_required
@require_POST
def clinic_delete(request, pk):
    clinic = get_object_or_404(Clinic, pk=pk)
    name = clinic.name
    clinic.delete()
    messages.success(request, f'Usunięto przychodnię: {name}.')
    return redirect('clinic_list')



@login_required
def notifications_view(request):
    notifs = request.user.notifications.order_by('-created_at')
    unread = notifs.filter(is_read=False)
    unread.update(is_read=True)
    return render(request, 'appointments/notifications.html', {'notifications': notifs})




@patient_required
def add_review(request, appointment_pk):
    from .models import DoctorReview, Appointment
    appointment = get_object_or_404(
        Appointment, pk=appointment_pk,
        patient=request.user.patient_profile, status='done'
    )
    if hasattr(appointment, 'review'):
        messages.info(request, 'Już wystawiłeś ocenę tej wizyty.')
        return redirect('patient_dashboard')

    if request.method == 'POST':
        rating  = int(request.POST.get('rating', 0))
        comment = request.POST.get('comment', '').strip()
        if 1 <= rating <= 5:
            DoctorReview.objects.create(
                appointment=appointment,
                rating=rating,
                comment=comment,
            )
            messages.success(request, 'Ocena wystawiona. Dziękujemy!')
        else:
            messages.error(request, 'Wybierz ocenę od 1 do 5.')
        return redirect('patient_dashboard')

    return render(request, 'appointments/add_review.html', {'appointment': appointment})




@patient_required
def patient_prescriptions(request):
    from .models import Prescription
    prescriptions = Prescription.objects.filter(
        appointment__patient=request.user.patient_profile
    ).select_related('appointment__doctor__user').prefetch_related('items__medicine')
    return render(request, 'appointments/patient_prescriptions.html',
                  {'prescriptions': prescriptions})


@doctor_required
def doctor_add_prescription(request, appointment_pk):
    from .models import Prescription, PrescriptionItem, Medicine, Appointment
    appointment = get_object_or_404(
        Appointment, pk=appointment_pk,
        doctor=request.user.doctor_profile, status='done'
    )

    medicines = Medicine.objects.all()

    if request.method == 'POST':
        from datetime import date, timedelta
        valid_days = int(request.POST.get('valid_days', 30))
        notes      = request.POST.get('notes', '')
        rx = Prescription.objects.create(
            appointment=appointment,
            valid_until=date.today() + timedelta(days=valid_days),
            notes=notes,
        )
        med_ids  = request.POST.getlist('medicine_id')
        dosages  = request.POST.getlist('dosage')
        qtys     = request.POST.getlist('quantity')
        for med_id, dosage, qty in zip(med_ids, dosages, qtys):
            if med_id and dosage:
                PrescriptionItem.objects.create(
                    prescription=rx,
                    medicine_id=med_id,
                    dosage=dosage,
                    quantity=qty or '1',
                )
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'ok': True, 'rx_id': rx.pk})
        messages.success(request, 'Recepta wystawiona.')
        return redirect('doctor_dashboard')

    return render(request, 'appointments/doctor_add_prescription.html', {
        'appointment': appointment,
        'medicines':   medicines,
    })




@patient_required
def patient_lab_results(request):
    from .models import LabResult
    results = LabResult.objects.filter(
        appointment__patient=request.user.patient_profile
    ).select_related('appointment__doctor__user').order_by('-ordered_at')
    return render(request, 'appointments/patient_lab_results.html', {'results': results})


@doctor_required
def doctor_add_lab_result(request, appointment_pk):
    from .models import LabResult, Appointment
    appointment = get_object_or_404(
        Appointment, pk=appointment_pk, doctor=request.user.doctor_profile
    )

    if request.method == 'POST':
        lr = LabResult.objects.create(
            appointment=appointment,
            test_type=request.POST.get('test_type', 'other'),
            test_name=request.POST.get('test_name', ''),
            result_text=request.POST.get('result_text', ''),
            result_value=request.POST.get('result_value', ''),
            unit=request.POST.get('unit', ''),
            reference_range=request.POST.get('reference_range', ''),
            is_abnormal=request.POST.get('is_abnormal') == 'on',
        )
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'ok': True, 'lr_id': lr.pk})
        messages.success(request, 'Wynik badania dodany.')
        return redirect('doctor_dashboard')

    return render(request, 'appointments/doctor_add_lab_result.html', {
        'appointment': appointment,
        'test_types':  [('blood','Morfologia krwi'),('urine','Badanie moczu'),
                        ('imaging','Obrazowanie'),('culture','Posiew'),('other','Inne')],
    })

    return render(request, 'appointments/doctor_add_lab_result.html', {
        'appointment': appointment,
        'test_types':  [('blood','Morfologia krwi'),('urine','Badanie moczu'),
                        ('imaging','Obrazowanie'),('culture','Posiew'),('other','Inne')],
    })





@doctor_required
def api_appointment_detail(request, pk):
    """Zwraca recepty i wyniki badań dla konkretnej wizyty (AJAX dla lekarza)."""
    from .models import Prescription, LabResult, Payment

    doctor      = request.user.doctor_profile
    appointment = get_object_or_404(Appointment, pk=pk, doctor=doctor)

    payment_data = None
    try:
        pay = Payment.objects.get(appointment=appointment)
        payment_data = {
            'pk':            pay.pk,
            'amount':        str(pay.amount),
            'method':        pay.method,
            'method_display': pay.get_method_display(),
            'status':        pay.status,
            'status_display': pay.get_status_display(),
            'paid_at':       pay.paid_at.strftime('%d.%m.%Y %H:%M') if pay.paid_at else None,
        }
    except Payment.DoesNotExist:
        pass

    prescriptions = []
    for rx in Prescription.objects.filter(appointment=appointment).prefetch_related('items__medicine'):
        items = [
            {'medicine': item.medicine.name, 'dosage': item.dosage, 'quantity': item.quantity}
            for item in rx.items.all()
        ]
        prescriptions.append({
            'id': rx.pk,
            'status': rx.get_status_display(),
            'valid_until': str(rx.valid_until),
            'notes': rx.notes,
            'items': items,
        })

    lab_results = []
    for lr in LabResult.objects.filter(appointment=appointment):
        lab_results.append({
            'id': lr.pk,
            'test_name':  lr.test_name,
            'test_type':  lr.get_test_type_display(),
            'result_value': lr.result_value,
            'unit':         lr.unit,
            'reference_range': lr.reference_range,
            'result_text':  lr.result_text,
            'is_abnormal':  lr.is_abnormal,
            'ordered_at':   lr.ordered_at.strftime('%d.%m.%Y'),
        })

    return JsonResponse({
        'prescriptions': prescriptions,
        'lab_results':   lab_results,
        'payment':       payment_data,
    })


@require_POST
@patient_required
def patient_pay_appointment(request, payment_pk):
    """Pacjent opłaca wizytę — zmienia status płatności na 'paid'."""
    from .models import Payment
    from django.utils import timezone
    payment = get_object_or_404(
        Payment, pk=payment_pk,
        appointment__patient=request.user.patient_profile,
        status='pending',
    )
    try:
        Payment.objects.filter(pk=payment.pk).update(
            status='paid',
            paid_at=timezone.now(),
        )
        return JsonResponse({'ok': True})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@patient_required
def patient_payments(request):
    from .models import Payment
    payments = Payment.objects.filter(
        appointment__patient=request.user.patient_profile,
        status__in=['pending', 'paid'],
    ).select_related('appointment__doctor__user').order_by('-created_at')
    return render(request, 'appointments/patient_payments.html', {'payments': payments})




@staff_member_required
def medicine_list(request):
    from .models import Medicine
    q = request.GET.get('q', '').strip()
    medicines = Medicine.objects.order_by('name')
    if q:
        from django.db.models import Q
        medicines = medicines.filter(
            Q(name__icontains=q) | Q(active_substance__icontains=q)
        )
    return render(request, 'appointments/admin_panel/medicine_list.html', {
        'medicines': medicines, 'q': q,
    })


@staff_member_required
def medicine_create(request):
    from .models import Medicine
    if request.method == 'POST':
        name     = request.POST.get('name', '').strip()
        subst    = request.POST.get('active_substance', '').strip()
        form_val = request.POST.get('form', '').strip()
        rx       = request.POST.get('requires_prescription') == 'on'
        if name:
            Medicine.objects.create(
                name=name, active_substance=subst,
                form=form_val, requires_prescription=rx,
            )
            messages.success(request, f'Lek „{name}" dodany.')
            return redirect('medicine_list')
        messages.error(request, 'Nazwa leku jest wymagana.')
    return render(request, 'appointments/admin_panel/medicine_form.html', {
        'title': 'Dodaj lek', 'medicine': None,
    })


@staff_member_required
def medicine_update(request, pk):
    from .models import Medicine
    medicine = get_object_or_404(Medicine, pk=pk)
    if request.method == 'POST':
        medicine.name               = request.POST.get('name', '').strip()
        medicine.active_substance   = request.POST.get('active_substance', '').strip()
        medicine.form               = request.POST.get('form', '').strip()
        medicine.requires_prescription = request.POST.get('requires_prescription') == 'on'
        if medicine.name:
            medicine.save()
            messages.success(request, 'Lek zaktualizowany.')
            return redirect('medicine_list')
        messages.error(request, 'Nazwa leku jest wymagana.')
    return render(request, 'appointments/admin_panel/medicine_form.html', {
        'title': 'Edytuj lek', 'medicine': medicine,
    })


@staff_member_required
@require_POST
def medicine_delete(request, pk):
    from .models import Medicine
    medicine = get_object_or_404(Medicine, pk=pk)
    name = medicine.name
    medicine.delete()
    messages.success(request, f'Lek „{name}" usunięty.')
    return redirect('medicine_list')


@staff_member_required
def admin_payments(request):
    from .models import Payment
    payments = Payment.objects.select_related(
        'appointment__patient__user', 'appointment__doctor__user'
    ).order_by('-created_at')
    return render(request, 'appointments/admin_panel/admin_payments.html', {'payments': payments})


@require_POST
@doctor_required
def doctor_update_payment(request, appointment_pk):
    """Lekarz ustawia kwotę i metodę płatności dla swojej wizyty."""
    from .models import Payment
    from django.utils import timezone
    from django.db import connection
    from decimal import Decimal, InvalidOperation

    doctor      = request.user.doctor_profile
    appointment = get_object_or_404(Appointment, pk=appointment_pk, doctor=doctor, status='done')

    try:
        raw_amount = request.POST.get('amount', '').strip()
        method     = request.POST.get('method', 'cash')
        status     = request.POST.get('status', 'pending')

        if raw_amount == '':
            raw_amount = '0'
        try:
            amount = Decimal(raw_amount)
        except InvalidOperation:
            return JsonResponse({'error': 'Nieprawidłowa kwota.'}, status=400)
        if amount < 0:
            return JsonResponse({'error': 'Kwota nie może być ujemna.'}, status=400)

        allowed_methods  = {'cash', 'card', 'nfz', 'online'}
        allowed_statuses = {'pending', 'paid', 'refunded'}
        if method not in allowed_methods:
            return JsonResponse({'error': 'Nieprawidłowa metoda płatności.'}, status=400)
        if status not in allowed_statuses:
            return JsonResponse({'error': 'Nieprawidłowy status płatności.'}, status=400)

        now = timezone.now()
        paid_at_sql = 'NULL'

        existing = Payment.objects.filter(appointment=appointment).first()

        if existing:
            if status == 'paid':
                paid_at_sql = f"'{existing.paid_at.isoformat()}'" if existing.paid_at else f"'{now.isoformat()}'"
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE appointments_payment
                       SET amount  = %s,
                           method  = %s,
                           status  = %s,
                           paid_at = %s
                     WHERE id = %s
                    """,
                    [amount, method, status,
                     existing.paid_at if status == 'paid' and existing.paid_at
                     else (now if status == 'paid' else None),
                     existing.pk]
                )
        else:
            paid_at_value = now if status == 'paid' else None
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO appointments_payment
                        (appointment_id, amount, method, status, created_at, paid_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    [appointment.pk, amount, method, status, now, paid_at_value]
                )

        return JsonResponse({
            'ok':     True,
            'amount': str(amount),
            'status': status,
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@doctor_required
def doctor_payment_page(request, appointment_pk):
    """Strona płatności dla konkretnej wizyty (GET)."""
    from .models import Payment
    doctor      = request.user.doctor_profile
    appointment = get_object_or_404(Appointment, pk=appointment_pk, doctor=doctor, status='done')
    payment     = Payment.objects.filter(appointment=appointment).first()
    return render(request, 'appointments/doctor_payment.html', {
        'appointment': appointment,
        'payment':     payment,
    })


@staff_member_required
def admin_reviews(request):
    from .models import DoctorReview
    reviews = DoctorReview.objects.select_related(
        'appointment__doctor__user', 'appointment__patient__user'
    ).order_by('-created_at')
    return render(request, 'appointments/admin_panel/admin_reviews.html', {'reviews': reviews})


@staff_member_required
def admin_status_logs(request):
    from .models import AppointmentStatusLog
    logs = AppointmentStatusLog.objects.select_related(
        'appointment__patient__user', 'appointment__doctor__user', 'changed_by'
    ).order_by('-changed_at')[:200]
    return render(request, 'appointments/admin_panel/admin_status_logs.html', {'logs': logs})