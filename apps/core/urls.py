from django.urls import path
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('redirect/', views.dashboard_redirect, name='dashboard_redirect'),
    
    # مسارات مدير النظام المركزي SuperAdmin
    path('superadmin/', views.superadmin_dashboard, name='superadmin_dashboard'),
    path('superadmin/colleges/create/', views.superadmin_college_create, name='superadmin_college_create'),
    path('superadmin/colleges/<int:college_id>/edit/', views.superadmin_college_edit, name='superadmin_college_edit'),
    path('superadmin/colleges/<int:college_id>/toggle/', views.superadmin_college_toggle, name='superadmin_college_toggle'),
    path('superadmin/colleges/<int:college_id>/test/', views.superadmin_college_test, name='superadmin_college_test'),
    path('superadmin/colleges/<int:college_id>/backup/', views.superadmin_college_backup, name='superadmin_college_backup'),
    path('superadmin/colleges/<int:college_id>/inspect/', views.superadmin_college_inspect, name='superadmin_college_inspect'),
    path('superadmin/leave-inspection/', views.superadmin_leave_inspection, name='superadmin_leave_inspection'),
    path('superadmin/audit-logs/', views.superadmin_audit_logs, name='superadmin_audit_logs'),
]
