from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import Doctor, Patient, Appointment
from .models import WorkingHours
from .models import Clinic, Hospital

class DoctorClinicsForm(forms.ModelForm):
    clinics = forms.ModelMultipleChoiceField(
        queryset=Clinic.objects.select_related('hospital').order_by('hospital__city', 'hospital__name', 'name'),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label='Moje przychodnie',
    )

    class Meta:
        model  = Doctor
        fields = ['clinics']

class WorkingHoursForm(forms.ModelForm):
    class Meta:
        model  = WorkingHours
        fields = ['day_of_week', 'start_time', 'end_time'] 
        widgets = {
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time':   forms.TimeInput(attrs={'type': 'time'}),
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_time')
        end   = cleaned.get('end_time')
        if start and end and start >= end:
            raise forms.ValidationError('Godzina końca musi być późniejsza niż początku.')
        return cleaned


class DoctorSettingsForm(forms.ModelForm):
    class Meta:
        model  = Doctor
        fields = ['specialization', 'phone', 'appointment_duration']


class RegisterForm(UserCreationForm):
    ROLE_CHOICES = [
        ('patient', 'Pacjent'),
        ('doctor',  'Lekarz'),
    ]

    first_name     = forms.CharField(max_length=50,  label='Imię')
    last_name      = forms.CharField(max_length=50,  label='Nazwisko')
    email          = forms.EmailField(label='Email')
    role           = forms.ChoiceField(choices=ROLE_CHOICES, label='Rejestruję się jako',
                                       widget=forms.RadioSelect)
    specialization = forms.CharField(max_length=100, required=False, label='Specjalizacja')
    phone          = forms.CharField(max_length=20,  required=False, label='Telefon')

    class Meta:
        model  = User
        fields = ['username', 'first_name', 'last_name', 'email', 'password1', 'password2']

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('role') == 'doctor' and not cleaned.get('specialization'):
            self.add_error('specialization', 'Lekarz musi podać specjalizację.')
        return cleaned


class BookAppointmentForm(forms.ModelForm):
    doctor    = forms.ModelChoiceField(
        queryset=Doctor.objects.select_related('user').all(),
        label='Lekarz'
    )
    date_time = forms.DateTimeField(
        label='Data i godzina',
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        input_formats=['%Y-%m-%dT%H:%M'],
    )
    notes = forms.CharField(
        required=False,
        label='Notatki (opcjonalne)',
        widget=forms.Textarea(attrs={'rows': 3})
    )

    class Meta:
        model  = Appointment
        fields = ['doctor', 'date_time', 'notes']

    def clean_date_time(self):
        from django.utils import timezone
        dt = self.cleaned_data['date_time']
        if dt < timezone.now():
            raise forms.ValidationError('Nie możesz umówić wizyty w przeszłości.')
        return dt

    def clean(self):
        cleaned = super().clean()
        doctor    = cleaned.get('doctor')
        date_time = cleaned.get('date_time')

        if doctor and date_time:
            conflict = Appointment.objects.filter(
                doctor=doctor,
                date_time=date_time,
            ).exclude(status='cancelled').exists()

            if conflict:
                raise forms.ValidationError(
                    'Ten lekarz ma już wizytę o tej porze. Wybierz inny termin.'
                )
        return cleaned

class HospitalForm(forms.ModelForm):
    class Meta:
        model = Hospital
        fields = ['name', 'city', 'address']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'city': forms.TextInput(attrs={'class': 'form-control'}),
            'address': forms.TextInput(attrs={'class': 'form-control'}),
        }


class ClinicForm(forms.ModelForm):
    class Meta:
        model = Clinic
        fields = ['hospital', 'name', 'specialization']
        widgets = {
            'hospital': forms.Select(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'specialization': forms.TextInput(attrs={'class': 'form-control'}),
        }