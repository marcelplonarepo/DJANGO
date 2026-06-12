from django.urls import path
from . import views

urlpatterns = [
    path('',          views.index_view,    name='index'),
    path('register/', views.register_view,  name='register'),
    path('login/',    views.login_view,     name='login'),
    path('logout/',   views.logout_view,    name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),

    # Pacjent
    path('patient/',              views.patient_dashboard,
         name='patient_dashboard'),
    path('patient/book/',         views.book_appointment,
         name='book_appointment'),
    path('patient/cancel/<int:pk>/',
         views.cancel_appointment, name='cancel_appointment'),

    path('doctor/',
         views.doctor_dashboard,          name='doctor_dashboard'),
    path('doctor/appointment/<int:pk>/notes/',
         views.save_doctor_notes, name='save_doctor_notes'),
    path('patient/appointment/<int:pk>/notes/',
         views.save_patient_notes, name='save_patient_notes'),
    path('doctor/appointment/<int:pk>/<str:status>/',
         views.change_appointment_status, name='change_appointment_status'),

    path('doctor/schedule/',
         views.doctor_schedule,       name='doctor_schedule'),
    path('doctor/schedule/delete/<int:pk>/',
         views.delete_working_hours,  name='delete_working_hours'),

    # API dla kalendarza 
    path('api/doctor/events/',
         views.api_doctor_events,     name='api_doctor_events'),
    path('api/slots/',                          views.api_available_slots,
         name='api_available_slots'),
    path('api/appointment/<int:pk>/detail/', views.api_appointment_detail, name='api_appointment_detail'),

    path('api/cities/',    views.api_cities,    name='api_cities'),
    path('api/hospitals/', views.api_hospitals, name='api_hospitals'),
    path('api/clinics/',   views.api_clinics,   name='api_clinics'),
    path('api/doctors/',   views.api_doctors,   name='api_doctors'),

    # Panel admina
    # Panel admina (custom)
    path('admin-panel/', views.admin_panel_home, name='admin_panel_home'),

    path('admin-panel/hospitals/', views.hospital_list, name='hospital_list'),
    path('admin-panel/hospitals/add/',
         views.hospital_create, name='hospital_create'),
    path('admin-panel/hospitals/<int:pk>/',
         views.hospital_detail, name='hospital_detail'),
    path('admin-panel/hospitals/<int:pk>/edit/',
         views.hospital_update, name='hospital_update'),
    path('admin-panel/hospitals/<int:pk>/delete/',
         views.hospital_delete, name='hospital_delete'),

    path('admin-panel/clinics/', views.clinic_list, name='clinic_list'),
    path('admin-panel/clinics/add/', views.clinic_create, name='clinic_create'),
    path('admin-panel/clinics/<int:pk>/edit/',
         views.clinic_update, name='clinic_update'),
    path('admin-panel/clinics/<int:pk>/delete/',
         views.clinic_delete, name='clinic_delete'),

    # Nowe — admin
    path('admin-panel/payments/',    views.admin_payments,    name='admin_payments'),
    path('admin-panel/reviews/',     views.admin_reviews,     name='admin_reviews'),
    path('admin-panel/status-logs/', views.admin_status_logs, name='admin_status_logs'),

    path('admin-panel/medicines/',                views.medicine_list,   name='medicine_list'),
    path('admin-panel/medicines/add/',            views.medicine_create, name='medicine_create'),
    path('admin-panel/medicines/<int:pk>/edit/',  views.medicine_update, name='medicine_update'),
    path('admin-panel/medicines/<int:pk>/delete/', views.medicine_delete, name='medicine_delete'),

    # Nowe — pacjent
    path('notifications/',               views.notifications_view,     name='notifications'),
    path('patient/prescriptions/',       views.patient_prescriptions,  name='patient_prescriptions'),
    path('patient/lab-results/',         views.patient_lab_results,    name='patient_lab_results'),
    path('patient/payments/',            views.patient_payments,       name='patient_payments'),
    path('patient/pay/<int:payment_pk>/', views.patient_pay_appointment, name='patient_pay_appointment'),
    path('patient/review/<int:appointment_pk>/', views.add_review,     name='add_review'),

    # Nowe — lekarz
    path('doctor/prescription/<int:appointment_pk>/', views.doctor_add_prescription, name='doctor_add_prescription'),
    path('doctor/lab-result/<int:appointment_pk>/',   views.doctor_add_lab_result,   name='doctor_add_lab_result'),
    path('doctor/payment/<int:appointment_pk>/',      views.doctor_payment_page,     name='doctor_payment_page'),
    path('doctor/payment/<int:appointment_pk>/save/', views.doctor_update_payment,   name='doctor_update_payment'),
]