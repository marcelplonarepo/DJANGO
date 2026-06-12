from datetime import datetime, timedelta, date
from .models import WorkingHours, Appointment

def get_available_slots(doctor, target_date, clinic=None):
    day_of_week = target_date.weekday()

    blocks = WorkingHours.objects.filter(doctor=doctor, day_of_week=day_of_week)
    if clinic:
        blocks = blocks.filter(clinic=clinic)

    if not blocks.exists():
        return []

    booked = set(
        Appointment.objects.filter(
            doctor=doctor,
            date_time__date=target_date,
            status__in=['pending', 'confirmed'],
        ).values_list('date_time', flat=True)
    )
    booked_times = {dt.strftime('%H:%M') for dt in booked}

    from datetime import timedelta, datetime
    duration = timedelta(minutes=doctor.appointment_duration)
    slots    = []

    for block in blocks:
        current = datetime.combine(target_date, block.start_time)
        end     = datetime.combine(target_date, block.end_time)
        while current + duration <= end:
            slot_str = current.strftime('%H:%M')
            if slot_str not in booked_times:
                slots.append(slot_str)
            current += duration

    return slots