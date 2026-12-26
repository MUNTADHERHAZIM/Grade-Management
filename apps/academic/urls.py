from django.urls import path
from . import views

urlpatterns = [
    path('college/', views.college_dashboard, name='college_dashboard'),
    path('college/profile/', views.college_profile_settings, name='college_profile_settings'),
    path('college/departments/', views.department_list_create, name='department_list_create'),
    path('college/stages/<int:stage_id>/subjects/', views.stage_subject_manage, name='stage_subject_manage'),
    path('college/students/', views.student_list_create, name='student_list_create'),
    
    # الشيتات والدرجات الرسمية
    path('college/submaster/', views.submaster_sheet_view, name='submaster_sheet_view'),
    path('college/verify-security-password/', views.verify_security_password, name='verify_security_password'),
    path('college/master-sheet/', views.master_sheet_view, name='master_sheet_view'),
    path('college/apply-decision/', views.apply_decision_view, name='apply_decision_view'),
    path('college/students/<int:enrollment_id>/result-card/', views.student_result_card_view, name='student_result_card_view'),
    path('college/pass-rates/', views.pass_rate_stats_view, name='pass_rate_stats_view'),
    
    # نتائج الطلبة والطباعة وحجب الدرجات
    path('college/results/', views.results_hub_view, name='results_hub_view'),
    path('college/results/toggle-withhold/<int:enrollment_id>/', views.toggle_withhold_view, name='toggle_withhold'),
    path('college/results/batch-print/', views.batch_print_results_view, name='batch_print_results_view'),
    path('college/results/bulk-actions/', views.bulk_enrollment_actions, name='bulk_enrollment_actions'),
    
    # إدارة الأقسام والمراحل
    path('college/departments/manage/', views.department_edit_delete, name='department_edit_delete'),
    path('college/stages/manage/', views.stage_edit_delete, name='stage_edit_delete'),

    # Excel
    path('college/students/export/excel/', views.export_students_excel, name='export_students_excel'),
    path('college/excel/import/students/', views.excel_import_students, name='excel_import_students'),
    path('college/excel/import/grades/', views.excel_import_grades, name='excel_import_grades'),
    path('college/excel/template/<str:template_type>/', views.download_excel_template, name='download_excel_template'),
    path('college/subjects/quick-action/', views.quick_subject_action, name='quick_subject_action'),
]
