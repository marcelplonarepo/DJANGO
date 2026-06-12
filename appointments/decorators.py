from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages


def patient_required(view_func):
    """Tylko pacjenci mają dostęp. Lekarz i niezalogowany zostają odrzuceni."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not hasattr(request.user, 'patient_profile'):
            messages.error(request, 'Ta strona jest tylko dla pacjentów.')
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)
    return wrapper


def doctor_required(view_func):
    """Tylko lekarze mają dostęp. Pacjent i niezalogowany zostają odrzuceni."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not hasattr(request.user, 'doctor_profile'):
            messages.error(request, 'Ta strona jest tylko dla lekarzy.')
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)
    return wrapper