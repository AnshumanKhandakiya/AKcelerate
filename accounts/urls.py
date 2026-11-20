from django.urls import path
from django.contrib.auth import views as auth_views

from . import views


urlpatterns = [
    path('', views.home, name='home'),
    path('portal/<str:portal>/login/', views.portal_login, name='portal_login'),
    path('portal/<str:portal>/register/', views.portal_register, name='portal_register'),
    path('student/verify-email/<uidb64>/<token>/', views.verify_email, name='verify_email'),
    path('student/verify-email/resend/', views.resend_email_verification, name='resend_email_verification'),
    path(
        'password-reset/',
        auth_views.PasswordResetView.as_view(template_name='accounts/password_reset_form.html'),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(template_name='accounts/password_reset_done.html'),
        name='password_reset_done',
    ),
    path(
        'reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(template_name='accounts/password_reset_confirm.html'),
        name='password_reset_confirm',
    ),
    path(
        'reset/done/',
        auth_views.PasswordResetCompleteView.as_view(template_name='accounts/password_reset_complete.html'),
        name='password_reset_complete',
    ),
    path('student/profile/', views.student_profile, name='student_profile'),
    path('student/opportunities/', views.opportunity_list, name='opportunity_list'),
    path('student/opportunities/<int:opportunity_id>/apply/', views.apply_opportunity, name='apply_opportunity'),
    path('company/opportunities/create/', views.company_opportunity_create, name='company_opportunity_create'),
    path('company/profile/', views.company_profile, name='company_profile'),
    path('company/opportunities/<int:opportunity_id>/edit/', views.company_opportunity_edit, name='company_opportunity_edit'),
    path('company/students/', views.company_students, name='company_students'),
    path('company/applications/', views.company_applications, name='company_applications'),
    path('company/applications/<int:application_id>/status/', views.update_application, name='update_application'),
    path('portal/college/students/<int:student_id>/verify/', views.verify_student, name='verify_student'),
    path('portal/college/colleges/<int:college_id>/review/', views.review_college, name='review_college'),
    path('portal/<str:portal>/dashboard/', views.portal_dashboard, name='portal_dashboard'),
    path('portal/<str:portal>/', views.portal_entry, name='portal_entry'),
    path('logout/', views.portal_logout, name='portal_logout'),
]
