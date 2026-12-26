from django.contrib import admin
from .models import (
    CollegeProfile, AcademicYear, StudyType, Department, Program, Stage,
    Semester, Subject, Student, StudentEnrollment, GradeRecord
)

@admin.register(CollegeProfile)
class CollegeProfileAdmin(admin.ModelAdmin):
    list_display = ('college_name', 'university_name', 'dean_name', 'exam_committee_head', 'default_decision_marks')
    search_fields = ('college_name', 'university_name', 'dean_name')

@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_current', 'created_at')
    list_filter = ('is_current',)
    search_fields = ('name',)

@admin.register(StudyType)
class StudyTypeAdmin(admin.ModelAdmin):
    list_display = ('name', 'code')
    search_fields = ('name', 'code')

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'head_of_department', 'created_at')
    search_fields = ('name', 'code', 'head_of_department')

@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ('name', 'department', 'system_type', 'total_stages')
    list_filter = ('system_type', 'department')
    search_fields = ('name', 'department__name')

@admin.register(Stage)
class StageAdmin(admin.ModelAdmin):
    list_display = ('name', 'stage_number', 'program')
    list_filter = ('stage_number', 'program')
    search_fields = ('name', 'program__name')

@admin.register(Semester)
class SemesterAdmin(admin.ModelAdmin):
    list_display = ('name', 'stage', 'term_type')
    list_filter = ('term_type', 'stage')
    search_fields = ('name', 'stage__name')

@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'stage', 'semester', 'units', 'has_practical', 'order_index')
    list_filter = ('has_practical', 'stage', 'semester')
    search_fields = ('name', 'code', 'stage__name')

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('student_id', 'full_name', 'gender', 'study_type', 'department', 'current_stage', 'status')
    list_filter = ('status', 'gender', 'study_type', 'department', 'current_stage')
    search_fields = ('student_id', 'full_name', 'national_id')

@admin.register(StudentEnrollment)
class StudentEnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'stage', 'academic_year', 'semester', 'calculated_average', 'appreciation', 'stage_rank', 'final_result', 'is_withheld')
    list_filter = ('final_result', 'academic_year', 'stage', 'is_withheld')
    search_fields = ('student__full_name', 'student__student_id')

@admin.register(GradeRecord)
class GradeRecordAdmin(admin.ModelAdmin):
    list_display = ('enrollment', 'subject', 'coursework_total', 'round1_final_grade', 'round2_final_grade', 'effective_final_grade', 'is_decision_used')
    list_filter = ('is_decision_used', 'subject__stage')
    search_fields = ('enrollment__student__full_name', 'subject__name')
