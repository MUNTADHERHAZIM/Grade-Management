import os
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.db import transaction, models

from core.models import PlatformUser
from .models import (
    CollegeProfile, AcademicYear, StudyType, Department, Program, Stage, Semester,
    Subject, Student, StudentEnrollment, GradeRecord, DecisionLog
)
from .services.grading_engine import (
    calculate_grade_record, apply_iraqi_decision_marks, recalculate_enrollment_results,
    update_stage_rankings, compute_subject_pass_statistics
)
from .services.excel_service import (
    generate_student_template, import_students_from_excel,
    generate_submaster_template, export_master_sheet_to_excel,
    import_grades_from_excel, export_students_to_excel
)
from .utils.arabic_tools import normalize_arabic, find_student_flexible

def college_admin_required(view_func):
    """التحقق من أن المستخدم مدير كلية أو مدير نظام مركزي يقوم بالمعاينة"""
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        is_sa = request.user.role == PlatformUser.ROLE_SUPER_ADMIN or request.user.is_superuser
        is_ca = request.user.role == PlatformUser.ROLE_COLLEGE_ADMIN and request.user.college is not None
        if not (is_sa or is_ca):
            messages.error(request, "غير مصرح لك بالوصول إلى لوحة تحكم الكلية.")
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return _wrapped

@login_required
@college_admin_required
def college_dashboard(request):
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile()
    
    total_students = Student.objects.using(db).count()
    total_departments = Department.objects.using(db).count()
    academic_years = AcademicYear.objects.using(db).all()
    current_year = academic_years.filter(is_current=True).first() or academic_years.first()
    
    recent_enrollments = []
    if current_year:
        recent_enrollments = StudentEnrollment.objects.using(db).filter(
            academic_year=current_year
        ).select_related('student', 'stage', 'study_type')[:8]

    context = {
        'profile': profile,
        'total_students': total_students,
        'total_departments': total_departments,
        'current_year': current_year,
        'academic_years': academic_years,
        'recent_enrollments': recent_enrollments,
    }
    return render(request, 'academic/dashboard.html', context)

@login_required
@college_admin_required
def college_profile_settings(request):
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile(using=db)

    if request.method == 'POST':
        profile.college_name = request.POST.get('college_name', profile.college_name).strip()
        profile.college_name_en = request.POST.get('college_name_en', profile.college_name_en).strip()
        profile.university_name = request.POST.get('university_name', profile.university_name).strip()
        profile.dean_name = request.POST.get('dean_name', profile.dean_name).strip()
        profile.vice_dean_name = request.POST.get('vice_dean_name', profile.vice_dean_name).strip()
        profile.exam_committee_head = request.POST.get('exam_committee_head', profile.exam_committee_head).strip()
        profile.deputy_exam_committee_head = request.POST.get('deputy_exam_committee_head', profile.deputy_exam_committee_head).strip()
        profile.exam_committee_member1 = request.POST.get('exam_committee_member1', profile.exam_committee_member1).strip()
        profile.exam_committee_member2 = request.POST.get('exam_committee_member2', profile.exam_committee_member2).strip()
        profile.exam_committee_member3 = request.POST.get('exam_committee_member3', profile.exam_committee_member3).strip()
        profile.exam_committee_member4 = request.POST.get('exam_committee_member4', '').strip()
        profile.exam_committee_member5 = request.POST.get('exam_committee_member5', '').strip()
        profile.exam_committee_member6 = request.POST.get('exam_committee_member6', '').strip()
        profile.exam_committee_members_extra = request.POST.get('exam_committee_members_extra', '').strip()
        
        dec_marks = request.POST.get('default_decision_marks')
        if dec_marks and dec_marks.isdigit():
            profile.default_decision_marks = int(dec_marks)

        if 'logo' in request.FILES:
            profile.logo = request.FILES['logo']

        profile.save(using=db)

        # مزامنة الاسم والشعار فورياً مع نموذج College المركزي ليظهر في الشريط العلوي لكامل النظام
        if hasattr(request, 'current_college') and request.current_college:
            request.current_college.name = profile.college_name
            if 'logo' in request.FILES:
                request.current_college.logo = request.FILES['logo']
            request.current_college.save(using='default')

        if hasattr(request.user, 'college') and request.user.college:
            request.user.college.name = profile.college_name
            if 'logo' in request.FILES:
                request.user.college.logo = request.FILES['logo']
            request.user.college.save(using='default')

        messages.success(request, "تم حفظ بيانات وهوية الكلية وشعارها الرسمي ومزامنة الشريط العلوي بنجاح.")
        return redirect('college_profile_settings')

    return render(request, 'academic/profile_settings.html', {'profile': profile})

@login_required
@college_admin_required
def department_list_create(request):
    db = request.tenant_db or 'default'
    departments = Department.objects.using(db).prefetch_related('programs').all()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_department':
            name = request.POST.get('name', '').strip()
            code = request.POST.get('code', '').strip().upper()
            head = request.POST.get('head_of_department', '').strip()
            if name and code:
                Department.objects.using(db).create(
                    name=name, code=code, head_of_department=head or "رئيس القسم"
                )
                messages.success(request, f"تمت إضافة القسم '{name}' بنجاح.")
            return redirect('department_list_create')

        elif action == 'create_program':
            dept_id = request.POST.get('department_id')
            p_name = request.POST.get('program_name', '').strip()
            sys_type = request.POST.get('system_type', Program.SYSTEM_SEMESTER)
            stages_count = int(request.POST.get('stages_count', 4))
            dept = get_object_or_404(Department.objects.using(db), id=dept_id)
            
            prog = Program.objects.using(db).create(
                department=dept,
                name=p_name or f"برنامج {dept.name}",
                system_type=sys_type,
                total_stages=stages_count
            )
            # إنشاء المراحل آلياً
            for s_num in range(1, stages_count + 1):
                stage = Stage.objects.using(db).create(
                    program=prog,
                    stage_number=s_num,
                    name=Stage.STAGE_NAMES.get(s_num, f"المرحلة {s_num}")
                )
                if sys_type == Program.SYSTEM_SEMESTER:
                    Semester.objects.using(db).create(stage=stage, term_type=Semester.TERM_FIRST, name="الكورس الأول")
                    Semester.objects.using(db).create(stage=stage, term_type=Semester.TERM_SECOND, name="الكورس الثاني")
                elif sys_type == Program.SYSTEM_ANNUAL:
                    Semester.objects.using(db).create(stage=stage, term_type=Semester.TERM_ANNUAL, name="السنوي")
                else: # BOLOGNA or COURSES
                    Semester.objects.using(db).create(stage=stage, term_type=Semester.TERM_FIRST, name="الفصل الأول")
                    Semester.objects.using(db).create(stage=stage, term_type=Semester.TERM_SECOND, name="الفصل الثاني")

            messages.success(request, f"تم إنشاء البرنامج '{prog.name}' ومراحله بنجاح.")
            return redirect('department_list_create')

    return render(request, 'academic/departments.html', {'departments': departments})

@login_required
@college_admin_required
def department_edit_delete(request):
    """تعديل وحذف الأقسام العلمية بمرونة وأمان"""
    db = request.tenant_db or 'default'
    if request.method == 'POST':
        action = request.POST.get('action')
        dept_id = request.POST.get('department_id')
        dept = get_object_or_404(Department.objects.using(db), id=dept_id)

        if action == 'edit_dept':
            dept.name = request.POST.get('name', dept.name).strip()
            dept.code = request.POST.get('code', dept.code).strip()
            dept.head_of_department = request.POST.get('head_of_department', dept.head_of_department).strip()
            dept.save(using=db)
            messages.success(request, f"تم تعديل بيانات القسم '{dept.name}' بنجاح.")

        elif action == 'delete_dept':
            d_name = dept.name
            dept.delete(using=db)
            messages.success(request, f"تم حذف القسم '{d_name}' وكافة برامجه ومواده بنجاح.")

    return redirect('department_list_create')

@login_required
@college_admin_required
def stage_edit_delete(request):
    """تعديل وحذف المراحل الدراسية"""
    db = request.tenant_db or 'default'
    if request.method == 'POST':
        action = request.POST.get('action')
        stage_id = request.POST.get('stage_id')
        stage = get_object_or_404(Stage.objects.using(db), id=stage_id)

        if action == 'edit_stage':
            new_name = request.POST.get('name', '').strip()
            new_system = request.POST.get('grading_system', '').strip()
            if new_name:
                stage.name = new_name
            if new_system in [Program.SYSTEM_ANNUAL, Program.SYSTEM_SEMESTER, Program.SYSTEM_COURSES, Program.SYSTEM_BOLOGNA]:
                stage.grading_system = new_system
            else:
                stage.grading_system = None
            stage.save(using=db)
            messages.success(request, f"تم تحديث المرحلة '{stage.name}' ({stage.effective_system_display}) بنجاح.")

        elif action == 'delete_stage':
            s_name = stage.name
            stage.delete(using=db)
            messages.success(request, f"تم حذف المرحلة '{s_name}' بنجاح.")

    return redirect('department_list_create')

@login_required
@college_admin_required
def stage_subject_manage(request, stage_id):
    db = request.tenant_db or 'default'
    stage = get_object_or_404(Stage.objects.using(db), id=stage_id)
    semesters = stage.semesters.using(db).all()
    subjects = stage.subjects.using(db).select_related('semester').order_by('order_index', 'id')

    if request.method == 'POST':
        s_name = request.POST.get('name', '').strip()
        s_code = request.POST.get('code', '').strip()
        sem_id = request.POST.get('semester_id')
        units = int(request.POST.get('units', 2))
        has_pr = request.POST.get('has_practical') == 'on'
        cw_th = float(request.POST.get('max_coursework_theory', 40))
        cw_pr = float(request.POST.get('max_coursework_practical', 0))
        fn_th = float(request.POST.get('max_final_theory', 60))
        fn_pr = float(request.POST.get('max_final_practical', 0))
        order_idx = int(request.POST.get('order_index', subjects.count() + 1))

        sem = get_object_or_404(Semester.objects.using(db), id=sem_id)

        Subject.objects.using(db).create(
            stage=stage,
            semester=sem,
            name=s_name,
            code=s_code,
            units=units,
            has_practical=has_pr,
            max_coursework_theory=cw_th,
            max_coursework_practical=cw_pr,
            max_final_theory=fn_th,
            max_final_practical=fn_pr,
            order_index=order_idx
        )
        messages.success(request, f"تمت إضافة المادة '{s_name}' بنجاح.")
        return redirect('stage_subject_manage', stage_id=stage.id)

    return render(request, 'academic/stage_subjects.html', {
        'stage': stage,
        'semesters': semesters,
        'subjects': subjects,
    })

@login_required
@college_admin_required
def student_list_create(request):
    db = request.tenant_db or 'default'
    departments = Department.objects.using(db).all()
    study_types = StudyType.objects.using(db).all()
    stages = Stage.objects.using(db).select_related('program__department').order_by('program__department__name', 'stage_number')

    # QuerySet الأساسي
    students_qs = Student.objects.using(db).select_related('department', 'study_type', 'current_stage')
    total_count = students_qs.count()

    # استلام معايير التصفية والبحث
    search_q = request.GET.get('q', '').strip()
    selected_dept = request.GET.get('department_id', '').strip()
    selected_stage = request.GET.get('stage_id', '').strip()
    selected_gender = request.GET.get('gender', '').strip()
    selected_study = request.GET.get('study_type_id', '').strip()
    selected_status = request.GET.get('status', '').strip()

    if search_q:
        students_qs = students_qs.filter(
            models.Q(student_id__icontains=search_q) |
            models.Q(full_name__icontains=search_q)
        )
    if selected_dept and selected_dept.isdigit():
        students_qs = students_qs.filter(department_id=int(selected_dept))
    if selected_stage and selected_stage.isdigit():
        students_qs = students_qs.filter(current_stage_id=int(selected_stage))
    if selected_gender in ['M', 'F']:
        students_qs = students_qs.filter(gender=selected_gender)
    if selected_study and selected_study.isdigit():
        students_qs = students_qs.filter(study_type_id=int(selected_study))
    if selected_status:
        students_qs = students_qs.filter(status=selected_status)

    students = students_qs.order_by('full_name')
    has_active_filters = bool(search_q or selected_dept or selected_stage or selected_gender or selected_study or selected_status)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'delete_student':
            s_pk = request.POST.get('student_pk')
            st = Student.objects.using(db).filter(id=s_pk).first()
            if st:
                name = st.full_name
                st.delete(using=db)
                messages.success(request, f"تم حذف الطالب '{name}' بنجاح.")
            return redirect('student_list_create')

        elif action == 'clean_duplicates':
            from collections import defaultdict
            all_students = list(Student.objects.using(db).all())
            name_groups = defaultdict(list)
            for s in all_students:
                norm = normalize_arabic(s.full_name)
                name_groups[norm].append(s)

            deleted_count = 0
            for norm_name, s_list in name_groups.items():
                if len(s_list) > 1:
                    s_list.sort(key=lambda st: st.enrollments.using(db).count(), reverse=True)
                    for duplicate in s_list[1:]:
                        if duplicate.enrollments.using(db).count() == 0:
                            duplicate.delete(using=db)
                            deleted_count += 1

            # حذف السجلات غير الصحيحة الشاذة
            bogus = list(Student.objects.using(db).all())
            for b in bogus:
                if (b.full_name in ['الرقم الجامعي', 'اسم الطالب', 'ت', 'تسلسل'] or
                    b.student_id in ['ت', 'تسلسل', 'الرقم الجامعي'] or
                    (b.full_name.isdigit() and len(b.student_id) <= 3)):
                    if b.enrollments.using(db).count() == 0:
                        b.delete(using=db)
                        deleted_count += 1

            messages.success(request, f"تم تنظيف وإزالة {deleted_count} سجل مكرر أو غير صحيح بنجاح.")
            return redirect('student_list_create')

        elif action == 'edit_student':
            s_pk = request.POST.get('student_pk')
            st = Student.objects.using(db).filter(id=s_pk).first()
            if not st:
                messages.error(request, "لم يتم العثور على الطالب المحدد.")
                return redirect('student_list_create')

            new_st_id = request.POST.get('student_id', '').strip()
            new_name = request.POST.get('full_name', '').strip()
            gender = request.POST.get('gender', 'M')
            dept_id = request.POST.get('department_id')
            study_id = request.POST.get('study_type_id')
            stage_id = request.POST.get('stage_id')
            status = request.POST.get('status', Student.STATUS_ACTIVE)

            if not new_st_id or not new_name:
                messages.error(request, "الرقم الجامعي والاسم حقول مطلوبة.")
                return redirect('student_list_create')

            if Student.objects.using(db).filter(student_id=new_st_id).exclude(id=st.id).exists():
                messages.error(request, f"الرقم الجامعي '{new_st_id}' مستخدم بالفعل لطالب آخر.")
                return redirect('student_list_create')

            dept = Department.objects.using(db).filter(id=dept_id).first()
            study = StudyType.objects.using(db).filter(id=study_id).first()
            stage = Stage.objects.using(db).filter(id=stage_id).first() if stage_id else None

            st.student_id = new_st_id
            st.full_name = new_name
            st.gender = gender
            if dept:
                st.department = dept
            if study:
                st.study_type = study
            st.current_stage = stage
            st.status = status
            st.save(using=db)
            if stage:
                first_sem = stage.semesters.using(db).first()
                existing_enrs = list(st.enrollments.using(db).all())
                if existing_enrs:
                    for enr in existing_enrs:
                        enr.stage = stage
                        enr.study_type = st.study_type
                        if not enr.semester or enr.semester.stage_id != stage.id:
                            enr.semester = first_sem
                        enr.save(using=db)
                else:
                    cur_year = AcademicYear.objects.using(db).filter(is_current=True).first() or AcademicYear.objects.using(db).first()
                    if cur_year:
                        StudentEnrollment.objects.using(db).get_or_create(
                            student=st,
                            academic_year=cur_year,
                            stage=stage,
                            semester=first_sem,
                            defaults={'study_type': st.study_type}
                        )
            messages.success(request, f"تم تحديث بيانات الطالب '{new_name}' ومرحلته بنجاح.")
            return redirect('student_list_create')

        elif action == 'bulk_delete_students':
            selected_ids = request.POST.getlist('selected_students')
            if not selected_ids:
                messages.warning(request, "لم يتم تحديد أي طالب للحذف.")
                return redirect('student_list_create')

            deleted_count, _ = Student.objects.using(db).filter(id__in=selected_ids).delete()
            messages.success(request, f"تم حذف {deleted_count} طالب محدد بنجاح.")
            return redirect('student_list_create')

        st_id = request.POST.get('student_id', '').strip()
        f_name = request.POST.get('full_name', '').strip()
        gender = request.POST.get('gender', 'M')
        dept_id = request.POST.get('department_id')
        study_id = request.POST.get('study_type_id')
        stage_id = request.POST.get('stage_id')

        dept = get_object_or_404(Department.objects.using(db), id=dept_id)
        study = get_object_or_404(StudyType.objects.using(db), id=study_id)
        stage = Stage.objects.using(db).filter(id=stage_id).first() if stage_id else None

        if Student.objects.using(db).filter(student_id=st_id).exists():
            messages.error(request, "الرقم الجامعي مستخدم مسبقاً لطالب آخر.")
        else:
            new_st = Student.objects.using(db).create(
                student_id=st_id,
                full_name=f_name,
                gender=gender,
                department=dept,
                study_type=study,
                current_stage=stage,
                status=Student.STATUS_ACTIVE
            )
            if stage:
                cur_year = AcademicYear.objects.using(db).filter(is_current=True).first() or AcademicYear.objects.using(db).first()
                first_sem = stage.semesters.using(db).first()
                if cur_year:
                    StudentEnrollment.objects.using(db).get_or_create(
                        student=new_st,
                        academic_year=cur_year,
                        stage=stage,
                        semester=first_sem,
                        defaults={'study_type': study}
                    )
            messages.success(request, f"تمت إضافة الطالب '{f_name}' بنجاح.")
        return redirect('student_list_create')

    return render(request, 'academic/students.html', {
        'students': students,
        'departments': departments,
        'study_types': study_types,
        'stages': stages,
        'status_choices': Student.STATUS_CHOICES,
        'total_count': total_count,
        'filtered_count': students.count(),
        'has_active_filters': has_active_filters,
        'search_q': search_q,
        'selected_dept': int(selected_dept) if selected_dept.isdigit() else None,
        'selected_stage': int(selected_stage) if selected_stage.isdigit() else None,
        'selected_gender': selected_gender,
        'selected_study': int(selected_study) if selected_study.isdigit() else None,
        'selected_status': selected_status,
    })

# ==============================================================
# الشيتات الرسمية: قائمة درجات السعي Submaster Sheet
# ==============================================================

# ==============================================================
# الشيتات الرسمية: قائمة درجات السعي Submaster Sheet
# ==============================================================

@login_required
@college_admin_required
def submaster_sheet_view(request):
    """
    قائمة درجات السعي (Submaster)
    مطابقة تماماً لصورة قائمة درجات السعي:
    - المادة، المرحلة، عدد الوحدات، القسم، الدراسة (صباحية/مسائية)
    - اسم الطالب الرباعي
    - السعي: نظري، عملي، المجموع
    - الدور الأول: نظري، عملي، المجموع، الدرجة النهائية
    - الدور الثاني: نظري، عملي، المجموع، الدرجة النهائية
    - الملاحظات
    - أزرار: حساب السعي، حساب الدور الأول، حساب الدور الثاني، حفظ الدرجات
    """
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile()
    stages = Stage.objects.using(db).select_related('program__department').all()
    academic_years = AcademicYear.objects.using(db).all()
    current_year = academic_years.filter(is_current=True).first() or academic_years.first()

    selected_stage_id = request.POST.get('stage_id') or request.GET.get('stage_id')
    selected_subject_id = request.POST.get('subject_id') or request.GET.get('subject_id')
    selected_year_id = request.POST.get('academic_year_id') or request.GET.get('academic_year_id') or (current_year.id if current_year else None)

    stage = Stage.objects.using(db).filter(id=selected_stage_id).first() if selected_stage_id else stages.first()
    subjects = stage.subjects.using(db).all() if stage else []
    subject = (stage.subjects.using(db).filter(id=selected_subject_id).first() if (stage and selected_subject_id) else None) or (subjects.first() if len(subjects) else None)
    year = AcademicYear.objects.using(db).filter(id=selected_year_id).first() if selected_year_id else current_year

    is_unlocked = request.session.get('grades_unlocked', False)
    system_type = stage.effective_system_type if stage else Program.SYSTEM_SEMESTER
    system_display = stage.effective_system_display if stage else "النظام الفصلي / الكورسات"

    # معالجة حفظ الدرجات عبر POST
    if request.method == 'POST' and subject and year:
        if not is_unlocked:
            messages.error(request, "⚠️ تعديل الدرجات مقفل للأمان. يرجى إدخال رمز الحساب لتأكيد الهوية وفتح التعديل أولاً.")
            return redirect(f"{request.path}?stage_id={stage.id}&subject_id={subject.id}&academic_year_id={year.id}")

        enrollment_ids = request.POST.getlist('enrollment_ids')
        saved_count = 0
        
        for enr_id in enrollment_ids:
            enr = StudentEnrollment.objects.using(db).filter(id=enr_id).first()
            if not enr:
                continue

            record, _ = GradeRecord.objects.using(db).get_or_create(
                enrollment=enr, subject=subject
            )

            if system_type == Program.SYSTEM_BOLOGNA:
                # مسار بولونيا: التقييم التكويني (40) + منتصف الفصل (10) + النهائي (50) + المعالجة
                cw_th = request.POST.get(f'cw_theory_{enr_id}')
                midterm = request.POST.get(f'midterm_exam_{enr_id}')

                record.coursework_theory = max(0.0, min(40.0, float(cw_th))) if cw_th not in [None, ''] else None
                record.coursework_practical = 0.0
                record.midterm_exam = max(0.0, min(10.0, float(midterm))) if midterm not in [None, ''] else None

                r1_th = request.POST.get(f'r1_theory_{enr_id}')
                r1_pr = request.POST.get(f'r1_practical_{enr_id}')
                record.round1_theory = max(0.0, min(50.0, float(r1_th))) if r1_th not in [None, ''] else None
                record.round1_practical = max(0.0, min(50.0, float(r1_pr))) if (r1_pr not in [None, ''] and subject.has_practical) else (0.0 if subject.has_practical and r1_th not in [None, ''] else None)

                dec_val = request.POST.get(f'decision_applied_{enr_id}')
                record.decision_applied = max(0.0, float(dec_val)) if dec_val not in [None, ''] else 0.0
            else:
                # النظام السنوي / الفصلي / المقررات
                cw_th = request.POST.get(f'cw_theory_{enr_id}')
                cw_pr = request.POST.get(f'cw_practical_{enr_id}')
                record.coursework_theory = max(0.0, min(100.0, float(cw_th))) if cw_th not in [None, ''] else None
                record.coursework_practical = max(0.0, min(100.0, float(cw_pr))) if (cw_pr not in [None, ''] and subject.has_practical) else 0.0

                r1_th = request.POST.get(f'r1_theory_{enr_id}')
                r1_pr = request.POST.get(f'r1_practical_{enr_id}')
                record.round1_theory = max(0.0, min(100.0, float(r1_th))) if r1_th not in [None, ''] else None
                record.round1_practical = max(0.0, min(100.0, float(r1_pr))) if (r1_pr not in [None, ''] and subject.has_practical) else 0.0

                if system_type in (Program.SYSTEM_ANNUAL, Program.SYSTEM_SEMESTER):
                    r2_th = request.POST.get(f'r2_theory_{enr_id}')
                    r2_pr = request.POST.get(f'r2_practical_{enr_id}')
                    has_r2_th = r2_th is not None and str(r2_th).strip() != ''
                    has_r2_pr = r2_pr is not None and str(r2_pr).strip() != ''
                    if has_r2_th or has_r2_pr:
                        record.round2_theory = max(0.0, min(100.0, float(r2_th))) if has_r2_th else 0.0
                        record.round2_practical = max(0.0, min(100.0, float(r2_pr))) if (has_r2_pr and subject.has_practical) else 0.0
                    else:
                        record.round2_theory = None
                        record.round2_practical = None
                        record.round2_exam_total = None
                        record.round2_final_grade = None

                notes = request.POST.get(f'notes_{enr_id}')
                if notes is not None:
                    record.notes = notes.strip()

            # حالة الحضور (مشتركة لجميع الأنظمة، للملاحظة فقط)
            att_val = request.POST.get(f'attendance_status_{enr_id}', GradeRecord.ATTENDANCE_PRESENT)
            record.attendance_status = att_val if att_val in [GradeRecord.ATTENDANCE_PRESENT, GradeRecord.ATTENDANCE_ABSENT] else GradeRecord.ATTENDANCE_PRESENT

            calculate_grade_record(record, save=True, using=db)
            recalculate_enrollment_results(enr, using=db)
            saved_count += 1

        # تحديث الترتيب العام للمرحلة
        update_stage_rankings(stage, year, semester=subject.semester, using=db)
        messages.success(request, f"تم حفظ واحتساب درجات مادة '{subject.name}' بنجاح لـ {saved_count} طالب ومزامنة الماستر شيت.")
        return redirect(f"{request.path}?stage_id={stage.id}&subject_id={subject.id}&academic_year_id={year.id}")

    # تجهيز سجلات الطلاب
    rows = []
    if stage and subject and year:
        # مزامنة تلقائية للطلاب المسجلين في هذه المرحلة بدون قيد سنوي (لضمان ظهور الطلاب المضافين حديثاً)
        stage_students = Student.objects.using(db).filter(current_stage=stage)
        for st in stage_students:
            if not StudentEnrollment.objects.using(db).filter(student=st, stage=stage, academic_year=year).exists():
                StudentEnrollment.objects.using(db).get_or_create(
                    student=st,
                    academic_year=year,
                    stage=stage,
                    semester=subject.semester or stage.semesters.using(db).first(),
                    defaults={'study_type': st.study_type}
                )

        enrollments = StudentEnrollment.objects.using(db).filter(
            stage=stage, academic_year=year
        ).select_related('student', 'study_type').order_by('student__full_name')

        for idx, enr in enumerate(enrollments, 1):
            record, _ = GradeRecord.objects.using(db).get_or_create(
                enrollment=enr, subject=subject
            )
            # مزامنة الحقول لتظهر فورياً في خانات الإدخال ولا تبقى فارغة
            if record.coursework_total is not None and record.coursework_theory is None:
                record.coursework_theory = record.coursework_total
                record.save(using=db)
            if record.round1_exam_total is not None and record.round1_theory is None:
                record.round1_theory = record.round1_exam_total
                record.save(using=db)
            if record.round2_exam_total is not None and record.round2_theory is None:
                record.round2_theory = record.round2_exam_total
                record.save(using=db)

            cw_th = record.coursework_theory if record.coursework_theory is not None else record.coursework_total
            r1_th = record.round1_theory if record.round1_theory is not None else record.round1_exam_total
            r2_th = record.round2_theory if record.round2_theory is not None else record.round2_exam_total

            rows.append({
                'index': idx,
                'enrollment': enr,
                'student': enr.student,
                'record': record,
                'cw_theory_val': f"{cw_th:g}" if cw_th is not None else "",
                'cw_practical_val': f"{record.coursework_practical:g}" if record.coursework_practical is not None else "",
                'midterm_val': f"{record.midterm_exam:g}" if record.midterm_exam is not None else "",
                'r1_theory_val': f"{r1_th:g}" if r1_th is not None else "",
                'r1_practical_val': f"{record.round1_practical:g}" if record.round1_practical is not None else "",
                'r2_theory_val': f"{r2_th:g}" if r2_th is not None else "",
                'r2_practical_val': f"{record.round2_practical:g}" if record.round2_practical is not None else "",
                'decision_val': f"{record.decision_applied:g}" if record.decision_applied is not None else "0",
                'attendance_status': record.attendance_status or GradeRecord.ATTENDANCE_PRESENT,
            })

    is_print = request.GET.get('print') == '1'
    template_name = 'academic/submaster_print.html' if is_print else 'academic/submaster_sheet.html'

    context = {
        'profile': profile,
        'stages': stages,
        'stage': stage,
        'system_type': system_type,
        'system_display': system_display,
        'subjects': subjects,
        'subject': subject,
        'academic_years': academic_years,
        'year': year,
        'rows': rows,
        'is_print': is_print,
        'is_unlocked': is_unlocked,
    }
    return render(request, template_name, context)

# ==============================================================
# تأكيد أمان تعديل الدرجات (إدخال رمز الحساب)
# ==============================================================

@login_required
@college_admin_required
def verify_security_password(request):
    """التحقق من رمز/كلمة مرور الحساب لفتح أو قفل تعديل الدرجات لضمان الأمان الأكاديمي"""
    if request.method == 'POST':
        import json
        data = {}
        if request.content_type == 'application/json':
            try:
                data = json.loads(request.body.decode('utf-8'))
            except Exception:
                pass
        else:
            data = request.POST

        action = data.get('action', 'unlock')

        if action == 'lock':
            request.session['grades_unlocked'] = False
            return JsonResponse({'success': True, 'locked': True, 'message': 'تم قفل تعديل الدرجات بنجاح.'})

        password = data.get('password', '').strip()
        if not password:
            return JsonResponse({'success': False, 'error': 'يرجى إدخال رمز الحساب (كلمة المرور).'}, status=400)

        if request.user.check_password(password):
            request.session['grades_unlocked'] = True
            return JsonResponse({'success': True, 'locked': False, 'message': 'تم التحقق من الهوية بنجاح! تم فتح قفل تعديل الدرجات.'})
        else:
            return JsonResponse({'success': False, 'error': 'رمز الحساب (كلمة المرور) غير صحيح. يرجى التأكد والمحاولة مجدداً.'}, status=400)

    return JsonResponse({'error': 'طريقة الطلب غير مقبولة'}, status=405)

# ==============================================================
# إدارة المواد السريعة والمرنة (إضافة / تعديل / حذف)
# ==============================================================

@login_required
@college_admin_required
def quick_subject_action(request):
    """إدارة سريعة ومرنة للمواد الدراسية: إضافة، تعديل، حذف مباشرة من الشيتات"""
    db = request.tenant_db or 'default'
    if request.method == 'POST':
        action = request.POST.get('action')
        redirect_url = request.POST.get('redirect_url') or request.META.get('HTTP_REFERER') or 'submaster_sheet_view'
        
        if action == 'add_subject':
            stage_id = request.POST.get('stage_id')
            semester_id = request.POST.get('semester_id')
            name = request.POST.get('name', '').strip()
            units = int(request.POST.get('units', 2))
            has_practical = request.POST.get('has_practical') == 'on'
            
            stage = get_object_or_404(Stage.objects.using(db), id=stage_id)
            sem = stage.semesters.using(db).filter(id=semester_id).first() or stage.semesters.using(db).first()
            if not sem:
                sem = Semester.objects.using(db).create(stage=stage, term_type=Semester.TERM_FIRST, name="الكورس الأول")

            order_idx = stage.subjects.using(db).count() + 1
            subj = Subject.objects.using(db).create(
                stage=stage,
                semester=sem,
                name=name,
                units=units,
                has_practical=has_practical,
                order_index=order_idx
            )
            messages.success(request, f"تمت إضافة المادة الجديدة '{name}' بنجاح وتحديث كافة الشيتات تلقائياً.")
            return redirect(redirect_url)

        elif action == 'edit_subject':
            subject_id = request.POST.get('subject_id')
            subj = get_object_or_404(Subject.objects.using(db), id=subject_id)
            new_name = request.POST.get('name', '').strip()
            new_units = int(request.POST.get('units', subj.units))
            if new_name:
                subj.name = new_name
            subj.units = new_units
            subj.has_practical = (request.POST.get('has_practical') == 'on')
            subj.save(using=db)
            
            # إعادة احتساب معدلات الطلاب في هذا الكورس لتحديث الوحدات الجديدة فوراً
            for enr in StudentEnrollment.objects.using(db).filter(stage=subj.stage):
                recalculate_enrollment_results(enr, using=db)

            messages.success(request, f"تم تعديل المادة '{subj.name}' (الوحدات: {new_units}) وإعادة احتساب المعدلات فورياً.")
            return redirect(redirect_url)

        elif action == 'delete_subject':
            subject_id = request.POST.get('subject_id')
            subj = get_object_or_404(Subject.objects.using(db), id=subject_id)
            s_name = subj.name
            stage = subj.stage
            subj.delete(using=db)
            
            # إعادة احتساب المعدلات بعد حذف المادة
            for enr in StudentEnrollment.objects.using(db).filter(stage=stage):
                recalculate_enrollment_results(enr, using=db)

            messages.success(request, f"تم حذف المادة '{s_name}' وإعادة ضبط الشيتات والمعدلات بنجاح.")
            return redirect(redirect_url)

    return redirect('submaster_sheet_view')

# ==============================================================
# الشيتات الرسمية: سجل الدرجات النهائية العام (Master Sheet)
# ==============================================================

@login_required
@college_admin_required
def master_sheet_view(request):
    """
    سجل الدرجات النهائية العام للكنترول (Master Sheet)
    مطابق تماماً لصورة سجل الدرجات النهائية المرفقة في النموذج 2:
    - ترويسة الوزارة والكلية والقسم والمرحلة والدراسة والعام الدراسي والكورس
    - كل مادة مقسمة إلى 3 أعمدة صريحة: [الدور الاول | الدور الثاني | الاستحقاق]
    - أسماء الطلاب، درجات الأدوار، تمييز درجات القرار باللون المميز
    - الأعمدة الإحصائية: [النتيجة | المجموع | المعدل | التقدير | الترتيب | معدل التخرج | ترتيب التخرج | تقدير التخرج | الملاحظات]
    - توقيعات أعضاء اللجنة الامتحانية ورئيس القسم ومعاون العميد والعميد
    """
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile()
    stages = Stage.objects.using(db).select_related('program__department').all()
    academic_years = AcademicYear.objects.using(db).all()
    current_year = academic_years.filter(is_current=True).first() or academic_years.first()

    selected_stage_id = request.GET.get('stage_id')
    selected_year_id = request.GET.get('academic_year_id') or (current_year.id if current_year else None)
    selected_semester_id = request.GET.get('semester_id')

    stage = Stage.objects.using(db).filter(id=selected_stage_id).first() if selected_stage_id else stages.first()
    year = AcademicYear.objects.using(db).filter(id=selected_year_id).first() if selected_year_id else current_year
    semesters = list(stage.semesters.using(db).all()) if stage else []
    show_all_semesters = (selected_semester_id == 'all')
    semester = None
    if stage and not show_all_semesters:
        if selected_semester_id and selected_semester_id.isdigit():
            semester = stage.semesters.using(db).filter(id=int(selected_semester_id)).first()
        if not semester and semesters:
            # اختيار أول فصل يحتوي على مواد، وإلا أول فصل
            for sem in semesters:
                if stage.subjects.using(db).filter(semester=sem).exists():
                    semester = sem
                    break
            if not semester:
                semester = semesters[0]

    # تحديث الترتيب أولاً
    if stage and year:
        update_stage_rankings(stage, year, semester=semester, using=db)

    subjects = []
    student_rows = []
    system_type = stage.effective_system_type if stage else Program.SYSTEM_SEMESTER
    system_display = stage.effective_system_display if stage else "النظام الفصلي / الكورسات"

    if stage and year and (semester or show_all_semesters):
        # مزامنة تلقائية للطلاب المسجلين في هذه المرحلة بدون قيد سنوي
        stage_students = Student.objects.using(db).filter(current_stage=stage)
        for st in stage_students:
            if not StudentEnrollment.objects.using(db).filter(student=st, stage=stage, academic_year=year).exists():
                StudentEnrollment.objects.using(db).get_or_create(
                    student=st,
                    academic_year=year,
                    stage=stage,
                    semester=semester or (semesters[0] if semesters else None),
                    defaults={'study_type': st.study_type}
                )

        if show_all_semesters:
            subjects = list(stage.subjects.using(db).all().order_by('semester__term_type', 'order_index', 'id'))
        else:
            subjects = list(stage.subjects.using(db).filter(semester=semester).order_by('order_index', 'id'))
        enrollments = StudentEnrollment.objects.using(db).filter(
            stage=stage, academic_year=year
        ).select_related('student', 'study_type').order_by('student__full_name')

        seen_students = set()
        for enr in enrollments:
            if enr.student_id in seen_students:
                continue
            seen_students.add(enr.student_id)
            idx = len(student_rows) + 1
            grades_dict = {g.subject_id: g for g in GradeRecord.objects.using(db).filter(enrollment__student_id=enr.student_id, enrollment__stage=stage, enrollment__academic_year=year)}
            subject_grades = []
            for s in subjects:
                g = grades_dict.get(s.id)
                r1_val = g.round1_final_grade if g else None
                r2_val = g.round2_final_grade if g else None
                cw_val = g.coursework_total if g else None
                final_exam_val = g.round1_exam_total if g else None
                merit_val = g.effective_final_grade if g else None
                is_decision = g.is_decision_used if g else False
                sym = g.appreciation_symbol if g else ""
                
                subject_grades.append({
                    'subject': s,
                    'grade': g,
                    'coursework': cw_val,
                    'final_exam': final_exam_val,
                    'round1': r1_val,
                    'round2': r2_val,
                    'merit': merit_val,
                    'is_decision': is_decision,
                    'symbol': sym,
                    'r1_failed': r1_val is not None and r1_val < 50,
                    'r2_failed': r2_val is not None and r2_val < 50,
                })
            student_rows.append({
                'index': idx,
                'enrollment': enr,
                'student': enr.student,
                'subject_grades': subject_grades,
            })

    # فحص التصدير إلى Excel
    if request.GET.get('export') == 'excel' and stage and year and (semester or show_all_semesters):
        excel_buffer = export_master_sheet_to_excel(stage, year, None if show_all_semesters else semester, using=db)
        resp = HttpResponse(
            excel_buffer.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        filename = f"MasterSheet_{stage.name}_{year.name}.xlsx"
        resp['Content-Disposition'] = f'attachment; filename="{filename}"'
        return resp

    is_print = request.GET.get('print') == '1'
    template_name = 'academic/master_sheet_print.html' if is_print else 'academic/master_sheet.html'

    context = {
        'profile': profile,
        'stages': stages,
        'stage': stage,
        'system_type': system_type,
        'system_display': system_display,
        'academic_years': academic_years,
        'year': year,
        'semesters': semesters,
        'semester': semester,
        'show_all_semesters': show_all_semesters,
        'subjects': subjects,
        'student_rows': student_rows,
        'is_print': is_print,
    }
    return render(request, template_name, context)

# ==============================================================
# تطبيق درجات القرار العراقي (Iraqi Decision Marks)
# ==============================================================

@login_required
@college_admin_required
def apply_decision_view(request):
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile(using=db)
    stages = Stage.objects.using(db).all()
    academic_years = AcademicYear.objects.using(db).all()
    
    stage_id = request.GET.get('stage_id') or request.POST.get('stage_id')
    year_id = request.GET.get('academic_year_id') or request.POST.get('academic_year_id')
    
    # درجة القرار بمرونة تامة (5 درجات، 10 درجات، أو مخصص)
    raw_decision_limit = request.GET.get('decision_limit') or request.POST.get('decision_limit')
    try:
        decision_limit = int(raw_decision_limit) if raw_decision_limit else (profile.default_decision_marks or 5)
    except (ValueError, TypeError):
        decision_limit = 5

    stage = Stage.objects.using(db).filter(id=stage_id).first() if stage_id else stages.first()
    year = AcademicYear.objects.using(db).filter(id=year_id).first() if year_id else academic_years.first()
    system_type = stage.effective_system_type if stage else Program.SYSTEM_SEMESTER
    system_display = stage.effective_system_display if stage else "النظام الفصلي / الكورسات"

    candidates = []
    if stage and year:
        enrollments = StudentEnrollment.objects.using(db).filter(
            stage=stage, academic_year=year
        ).select_related('student')

        min_critical_score = max(0, 50 - decision_limit)

        for enr in enrollments:
            # فحص المواد التي تقع درجاتها ضمن نطاق الاستفادة من القرار (لمواد هذه المرحلة فقط)
            failing = enr.grades.using(db).filter(
                subject__stage=stage,
                is_passed=False,
                effective_final_grade__gte=min_critical_score,
                effective_final_grade__lt=50
            ).select_related('subject')

            if failing.exists():
                # إجمالي درجات العجز المطلوبة للنجاح في كافة المواد الحرجة
                needed_total = sum(50 - round(g.effective_final_grade or 0) for g in failing)
                candidates.append({
                    'enrollment': enr,
                    'failing_grades': failing,
                    'needed_total': needed_total,
                    'can_be_fully_rescued': needed_total <= decision_limit,
                    'decision_limit': decision_limit,
                    'remaining_decision': decision_limit
                })

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'apply_all_smart':
            count = 0
            for item in candidates:
                enr = item['enrollment']
                used = apply_iraqi_decision_marks(enr, max_allowed_marks=decision_limit, using=db)
                if used > 0:
                    count += 1
            update_stage_rankings(stage, year, using=db)
            messages.success(request, f"تم تطبيق القرار الوزاري ({decision_limit} درجات) بنجاح على {count} من الطلبة المستحقين.")
            return redirect(f"{request.path}?stage_id={stage.id}&academic_year_id={year.id}&decision_limit={decision_limit}")

        elif action == 'apply_single':
            enr_id = request.POST.get('enrollment_id')
            enr = get_object_or_404(StudentEnrollment.objects.using(db), id=enr_id)
            used = apply_iraqi_decision_marks(enr, max_allowed_marks=decision_limit, using=db)
            update_stage_rankings(enr.stage, enr.academic_year, using=db)
            messages.success(request, f"تم تطبيق درجات القرار ({used} من أصل {decision_limit} درجات) للطالب '{enr.student.full_name}'.")
            return redirect(f"{request.path}?stage_id={stage.id}&academic_year_id={year.id}&decision_limit={decision_limit}")

    context = {
        'profile': profile,
        'stages': stages,
        'stage': stage,
        'system_type': system_type,
        'system_display': system_display,
        'academic_years': academic_years,
        'year': year,
        'candidates': candidates,
        'decision_limit': decision_limit,
    }
    return render(request, 'academic/apply_decision.html', context)

# ==============================================================
# بطاقة نتيجة الطالب الفردية (Student Result Card)
# ==============================================================

@login_required
@college_admin_required
def student_result_card_view(request, enrollment_id):
    """
    بطاقة نتيجة الطالب الفردية
    تدعم نمطين للطباعة:
    1. نسختين متجاورتين A4 (Twin Cards - الأصل ونسخة الحفظ) مطابق للصورة رقم 3
    2. نسخة واحدة مفردة A4 (Single Card)
    كما تدعم كشف حالة الحجب الإداري/المالي
    """
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile(using=db)
    enrollment = get_object_or_404(
        StudentEnrollment.objects.using(db).select_related('student', 'stage', 'study_type', 'academic_year'),
        id=enrollment_id
    )
    grades = enrollment.grades.using(db).filter(subject__stage=enrollment.stage).select_related('subject').order_by('subject__order_index')

    layout = request.GET.get('layout', 'twin_vertical') # 'twin_vertical', 'twin_horizontal', 'single'
    is_print = request.GET.get('print') == '1'
    round_label = request.GET.get('round_label', '').strip()
    show_rank = request.GET.get('show_rank', '1') != '0'
    show_avg = request.GET.get('show_avg', '1') != '0'

    return render(request, 'academic/student_result_card.html', {
        'profile': profile,
        'enrollment': enrollment,
        'student': enrollment.student,
        'grades': grades,
        'layout': layout,
        'is_print': is_print,
        'round_label': round_label,
        'show_rank': show_rank,
        'show_avg': show_avg,
    })

# ==============================================================
# مركز إعلان النتائج والطباعة الاحترافية (Results Hub)
# ==============================================================

@login_required
@college_admin_required
def results_hub_view(request):
    """
    مركز إدارة وإعلان نتائج الطلبة والوثائق:
    - البحث الفوري بالاسم أو الرقم الجامعي
    - تبديل وتعديل حجب الدرجات (مالي / إداري / وثائق)
    - طباعة بطاقة الطالب (نسخة واحدة أو نسختين A4)
    - طباعة شاملة لكافة نتائج المرحلة دفعة واحدة
    """
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile()
    departments = Department.objects.using(db).all()
    study_types = StudyType.objects.using(db).all()
    stages = Stage.objects.using(db).select_related('program__department').order_by('program__department__name', 'stage_number')
    academic_years = AcademicYear.objects.using(db).all()
    current_year = academic_years.filter(is_current=True).first() or academic_years.first()

    selected_dept_id = request.GET.get('department_id', '').strip()
    selected_stage_id = request.GET.get('stage_id', '').strip()
    selected_year_id = request.GET.get('academic_year_id') or (current_year.id if current_year else None)
    selected_semester_id = request.GET.get('semester_id')
    selected_gender = request.GET.get('gender', '').strip()
    selected_study = request.GET.get('study_type_id', '').strip()
    selected_result = request.GET.get('result_status', '').strip()
    search_q = request.GET.get('q', '').strip()

    if selected_dept_id and selected_dept_id.isdigit():
        stages = stages.filter(program__department_id=int(selected_dept_id))

    stage = Stage.objects.using(db).filter(id=selected_stage_id).first() if (selected_stage_id and selected_stage_id.isdigit()) else stages.first()
    year = AcademicYear.objects.using(db).filter(id=selected_year_id).first() if selected_year_id else current_year
    semesters = stage.semesters.using(db).all() if stage else []
    semester = stage.semesters.using(db).filter(id=selected_semester_id).first() if selected_semester_id else (semesters.first() if len(semesters) else None)

    enrollments_qs = StudentEnrollment.objects.using(db).none()
    if stage and year:
        enrollments_qs = StudentEnrollment.objects.using(db).filter(
            stage=stage, academic_year=year
        ).select_related('student', 'study_type')
        if semester:
            enrollments_qs = enrollments_qs.filter(semester=semester)
        if selected_gender in ['M', 'F']:
            enrollments_qs = enrollments_qs.filter(student__gender=selected_gender)
        if selected_study and selected_study.isdigit():
            enrollments_qs = enrollments_qs.filter(study_type_id=int(selected_study))
        if selected_result == 'PASSED':
            enrollments_qs = enrollments_qs.filter(
                models.Q(final_result__in=['PASSED_R1', 'PASSED_R2']) | models.Q(remarks__icontains='ناجح')
            )
        elif selected_result == 'FAILED':
            enrollments_qs = enrollments_qs.filter(final_result='FAILED')
        elif selected_result == 'WITHHELD':
            enrollments_qs = enrollments_qs.filter(is_withheld=True)

        if search_q:
            # بحث مرن بالاسم أو الرقم الجامعي
            norm_q = normalize_arabic(search_q)
            enr_list = list(enrollments_qs)
            matched_ids = [
                e.id for e in enr_list
                if search_q in e.student.student_id or norm_q in normalize_arabic(e.student.full_name)
            ]
            enrollments_qs = enrollments_qs.filter(id__in=matched_ids)

        enrollments_qs = enrollments_qs.order_by('stage_rank', 'student__full_name')

    enrollments = list(enrollments_qs)

    # إحصائيات سريعة للنتائج
    total_count = len(enrollments)
    passed_count = sum(1 for e in enrollments if 'ناجح' in e.remarks or e.final_result in ['PASSED_R1', 'PASSED_R2'])
    failed_count = sum(1 for e in enrollments if e.final_result == 'FAILED')
    withheld_count = sum(1 for e in enrollments if e.is_withheld)
    has_active_filters = bool(selected_dept_id or selected_gender or selected_study or selected_result or search_q)

    return render(request, 'academic/results_hub.html', {
        'profile': profile,
        'departments': departments,
        'study_types': study_types,
        'stages': stages,
        'stage': stage,
        'academic_years': academic_years,
        'year': year,
        'semesters': semesters,
        'semester': semester,
        'enrollments': enrollments,
        'search_q': search_q,
        'selected_dept': int(selected_dept_id) if selected_dept_id.isdigit() else None,
        'selected_gender': selected_gender,
        'selected_study': int(selected_study) if selected_study.isdigit() else None,
        'selected_result': selected_result,
        'has_active_filters': has_active_filters,
        'total_count': total_count,
        'passed_count': passed_count,
        'failed_count': failed_count,
        'withheld_count': withheld_count,
    })

@login_required
@college_admin_required
def toggle_withhold_view(request, enrollment_id):
    """تبديل حالة حجب الدرجات لطالب محدد مع تدوين السبب"""
    db = request.tenant_db or 'default'
    enr = get_object_or_404(StudentEnrollment.objects.using(db), id=enrollment_id)
    if request.method == 'POST':
        enr.is_withheld = not enr.is_withheld
        if enr.is_withheld:
            reason = request.POST.get('withheld_reason', '').strip()
            enr.withheld_reason = reason or "حجب إداري / أجور دراسية"
            messages.warning(request, f"تم حجب درجات ونتيجة الطالب '{enr.student.full_name}' بنجاح. لن تظهر الدرجات في وثيقة النتيجة.")
        else:
            enr.withheld_reason = ""
            messages.success(request, f"تم إلغاء حجب نتيجة الطالب '{enr.student.full_name}' وأصبحت متاحة للطباعة.")
        enr.save(using=db)

    redirect_url = request.POST.get('redirect_url') or request.META.get('HTTP_REFERER') or 'results_hub_view'
    return redirect(redirect_url)

@login_required
@college_admin_required
def batch_print_results_view(request):
    """طباعة نتائج كافة طلبة المرحلة دفعة واحدة A4 أو الطلبة المحددين مع دعم أنماط متعددة: أفقي، عمودي، نسختين، أو مفرد"""
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile(using=db)
    
    # استخراج المعاملات سواء عبر GET أو POST
    req_data = request.POST if request.method == 'POST' else request.GET
    stage_id = req_data.get('stage_id')
    year_id = req_data.get('academic_year_id')
    sem_id = req_data.get('semester_id')
    layout = req_data.get('layout', 'twin_horizontal') # 'twin_horizontal', 'twin_vertical', 'single', 'landscape'

    # استخراج قائمة المعرفات المحددة إن وجدت
    raw_ids = req_data.get('enrollment_ids', '')
    selected_ids = []
    if raw_ids:
        selected_ids = [int(x) for x in raw_ids.split(',') if x.strip().isdigit()]
    elif 'selected_enrollments' in req_data:
        selected_ids = [int(x) for x in req_data.getlist('selected_enrollments') if str(x).isdigit()]

    stage = None
    year = None
    semester = None

    if selected_ids:
        first_enr = StudentEnrollment.objects.using(db).filter(id__in=selected_ids).select_related('stage', 'academic_year').first()
        if first_enr:
            stage = first_enr.stage
            year = first_enr.academic_year
            semester = stage.semesters.using(db).first()

    if not stage:
        if stage_id and str(stage_id).isdigit():
            stage = Stage.objects.using(db).filter(id=int(stage_id)).first()
        if not stage:
            stage = Stage.objects.using(db).first()

    if not year:
        if year_id and str(year_id).isdigit():
            year = AcademicYear.objects.using(db).filter(id=int(year_id)).first()
        if not year:
            year = AcademicYear.objects.using(db).filter(is_current=True).first() or AcademicYear.objects.using(db).first()

    if not stage:
        messages.error(request, "لم يتم العثور على أي مرحلة دراسية في الكلية.")
        return redirect('results_hub_view')

    if not semester:
        if sem_id and str(sem_id).isdigit():
            semester = Semester.objects.using(db).filter(id=int(sem_id)).first()
        if not semester:
            semester = stage.semesters.using(db).first()

    enrollments = StudentEnrollment.objects.using(db).filter(
        stage=stage, academic_year=year
    ).select_related('student', 'study_type').order_by('stage_rank', 'student__full_name')

    if selected_ids:
        enrollments = enrollments.filter(id__in=selected_ids)
    else:
        gender = request.GET.get('gender')
        study_type_id = request.GET.get('study_type_id')
        result_status = request.GET.get('result_status')
        if gender in ['M', 'F']:
            enrollments = enrollments.filter(student__gender=gender)
        if study_type_id and str(study_type_id).isdigit():
            enrollments = enrollments.filter(study_type_id=int(study_type_id))
        if result_status == 'PASSED':
            enrollments = enrollments.filter(
                models.Q(final_result__in=['PASSED_R1', 'PASSED_R2']) | models.Q(remarks__icontains='ناجح')
            )
        elif result_status == 'FAILED':
            enrollments = enrollments.filter(final_result='FAILED')
        elif result_status == 'WITHHELD':
            enrollments = enrollments.filter(is_withheld=True)

    round_label = req_data.get('round_label', '').strip()
    show_rank = req_data.get('show_rank', '1') != '0'
    show_avg = req_data.get('show_avg', '1') != '0'

    items = []
    for enr in enrollments:
        grades = enr.grades.using(db).filter(subject__stage=enr.stage).select_related('subject').order_by('subject__order_index')
        items.append({
            'enrollment': enr,
            'student': enr.student,
            'grades': grades,
        })

    return render(request, 'academic/batch_result_cards.html', {
        'profile': profile,
        'stage': stage,
        'year': year,
        'semester': semester,
        'items': items,
        'layout': layout,
        'round_label': round_label,
        'show_rank': show_rank,
        'show_avg': show_avg,
    })

@login_required
@college_admin_required
def bulk_enrollment_actions(request):
    """إجراءات جماعية على الطلبة المحددين: حجب، إلغاء حجب، حذف، مع إعادة احتساب الترتيب تلقائياً"""
    db = request.tenant_db or 'default'
    if request.method == 'POST':
        action = request.POST.get('action')
        redirect_url = request.POST.get('redirect_url') or 'results_hub_view'
        raw_ids = request.POST.get('enrollment_ids', '')
        ids = [int(x) for x in raw_ids.split(',') if x.strip().isdigit()]
        if not ids:
            ids = [int(x) for x in request.POST.getlist('selected_enrollments') if str(x).isdigit()]

        if not ids:
            messages.warning(request, "لم يتم تحديد أي طالب لتنفيذ الإجراء.")
            return redirect(redirect_url)

        enrollments = StudentEnrollment.objects.using(db).filter(id__in=ids)
        count = enrollments.count()

        if action == 'bulk_withhold':
            reason = request.POST.get('withheld_reason', '').strip()
            if reason == 'custom':
                reason = request.POST.get('custom_reason', '').strip()
            if not reason:
                reason = "براءة ذمة ومستحقات إدارية/مالية"
            
            enrollments.update(is_withheld=True, withheld_reason=reason)
            messages.success(request, f"تم حجب نتائج {count} طالب محدد بنجاح (السبب: {reason}).")

        elif action == 'bulk_unwithhold':
            enrollments.update(is_withheld=False, withheld_reason='')
            messages.success(request, f"تم إلغاء حجب نتائج {count} طالب محدد بنجاح وإتاحة نتائجهم للطباعة والتسليم.")

        elif action == 'bulk_delete':
            # حفظ المراحل والسنوات الأكاديمية لإعادة احتساب الترتيب العام
            stages_ids = list(set(enrollments.values_list('stage_id', flat=True)))
            years_ids = list(set(enrollments.values_list('academic_year_id', flat=True)))
            enrollments.delete()
            
            # إعادة احتساب الترتيب العام للمراحل المتأثرة
            for s_id in stages_ids:
                for y_id in years_ids:
                    stg = Stage.objects.using(db).filter(id=s_id).first()
                    ay = AcademicYear.objects.using(db).filter(id=y_id).first()
                    if stg and ay:
                        update_stage_rankings(stg, ay, using=db)

            messages.success(request, f"تم حذف قيود {count} طالب محدد بنجاح وإعادة احتساب تسلسلات المرحلة تلقائياً.")

        return redirect(redirect_url)

    return redirect('results_hub_view')


@login_required
@college_admin_required
def excel_import_grades(request):
    """استيراد درجات مادة محددة أو السعي من ملف Excel بمرونة وتسامح تام"""
    db = request.tenant_db or 'default'
    if request.method == 'POST' and 'excel_file' in request.FILES:
        stage_id = request.POST.get('stage_id')
        subject_id = request.POST.get('subject_id')
        year_id = request.POST.get('academic_year_id')

        stage = get_object_or_404(Stage.objects.using(db), id=stage_id)
        subject = get_object_or_404(Subject.objects.using(db), id=subject_id)
        year = get_object_or_404(AcademicYear.objects.using(db), id=year_id)
        f = request.FILES['excel_file']

        try:
            success_count, errors = import_grades_from_excel(f, stage, subject, year, using=db)
            if success_count > 0:
                messages.success(request, f"تم استيراد واحتساب درجات {success_count} طالب بنجاح لمادة '{subject.name}'.")
            if errors:
                for err in errors[:5]:
                    messages.warning(request, err)
                if len(errors) > 5:
                    messages.warning(request, f"وهناك {len(errors) - 5} ملاحظات إضافية.")
        except Exception as e:
            messages.error(request, f"حدث خطأ أثناء معالجة ملف Excel: {str(e)}")

        redirect_url = request.POST.get('redirect_url') or f"/college/submaster/?stage_id={stage.id}&subject_id={subject.id}&academic_year_id={year.id}"
        return redirect(redirect_url)

    return redirect('submaster_sheet_view')

# ==============================================================
# تقرير نسب النجاح في المواد قبل وبعد القرار
# ==============================================================

@login_required
@college_admin_required
def pass_rate_stats_view(request):
    """
    تقرير نسب النجاح في المواد قبل القرار وبعد القرار
    مطابق تماماً للصورة الرابعة:
    - جدول نسب النجاح في المواد قبل القرار (الممتحنون ذ/أ/مج، الناجحون، الراسبون، نسبة النجاح)
    - جدول نسب النجاح في المواد بعد القرار (الممتحنون ذ/أ/مج، الناجحون، الراسبون، نسبة النجاح)
    """
    db = request.tenant_db or 'default'
    profile = CollegeProfile.get_profile()
    stages = Stage.objects.using(db).all()
    academic_years = AcademicYear.objects.using(db).all()
    current_year = academic_years.filter(is_current=True).first() or academic_years.first()

    stage_id = request.GET.get('stage_id')
    year_id = request.GET.get('academic_year_id') or (current_year.id if current_year else None)
    sem_id = request.GET.get('semester_id')

    stage = Stage.objects.using(db).filter(id=stage_id).first() if stage_id else stages.first()
    year = AcademicYear.objects.using(db).filter(id=year_id).first() if year_id else current_year
    semesters = stage.semesters.using(db).all() if stage else []
    semester = stage.semesters.using(db).filter(id=sem_id).first() if sem_id else (semesters.first() if len(semesters) else None)

    stats = None
    system_type = stage.effective_system_type if stage else Program.SYSTEM_SEMESTER
    system_display = stage.effective_system_display if stage else "النظام الفصلي / الكورسات"
    if stage and year:
        stats = compute_subject_pass_statistics(stage, year, semester=semester, using=db)

    is_print = request.GET.get('print') == '1'
    template_name = 'academic/pass_rates_print.html' if is_print else 'academic/pass_rates.html'

    context = {
        'profile': profile,
        'stages': stages,
        'stage': stage,
        'system_type': system_type,
        'system_display': system_display,
        'academic_years': academic_years,
        'year': year,
        'semesters': semesters,
        'semester': semester,
        'stats': stats,
        'is_print': is_print,
    }
    return render(request, template_name, context)

# ==============================================================
# الاستيراد والتصدير من وإلى Excel
# ==============================================================

@login_required
@college_admin_required
def excel_import_students(request):
    db = request.tenant_db or 'default'
    if request.method == 'POST' and 'excel_file' in request.FILES:
        f = request.FILES['excel_file']
        try:
            success_count, errors = import_students_from_excel(f, using=db)
            if success_count > 0:
                messages.success(request, f"تم استيراد {success_count} طالب بنجاح.")
            if errors:
                for err in errors[:5]:
                    messages.warning(request, err)
                if len(errors) > 5:
                    messages.warning(request, f"وهناك {len(errors) - 5} ملاحظات إضافية.")
        except Exception as e:
            messages.error(request, f"فشل فتح ملف Excel: {str(e)}")
        return redirect('student_list_create')

    return redirect('student_list_create')

@login_required
@college_admin_required
def export_students_excel(request):
    """تصدير قائمة الطلاب المسجلين بالكامل إلى ملف Excel احترافي مع دعم الفلاتر"""
    db = request.tenant_db or 'default'
    filters = {
        'q': request.GET.get('q', '').strip(),
        'department_id': request.GET.get('department_id', '').strip(),
        'stage_id': request.GET.get('stage_id', '').strip(),
        'gender': request.GET.get('gender', '').strip(),
        'study_type_id': request.GET.get('study_type_id', '').strip(),
        'status': request.GET.get('status', '').strip(),
    }
    buffer = export_students_to_excel(using=db, filters=filters)
    
    import urllib.parse
    ascii_fallback = "Registered_Students.xlsx"
    utf8_filename = "سجل_بيانات_الطلاب.xlsx"
    encoded_utf8 = urllib.parse.quote(utf8_filename)
    
    resp = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    resp['Content-Disposition'] = f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded_utf8}'
    return resp

@login_required
@college_admin_required
def download_excel_template(request, template_type):
    db = request.tenant_db or 'default'
    if template_type == 'students':
        buffer = generate_student_template()
        resp = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        resp['Content-Disposition'] = 'attachment; filename="Students_Import_Template.xlsx"'
        return resp
    elif template_type == 'submaster':
        stage_id = request.GET.get('stage_id')
        subject_id = request.GET.get('subject_id')
        sem_id = request.GET.get('semester_id')

        stage = None
        if stage_id and str(stage_id).isdigit():
            stage = Stage.objects.using(db).filter(id=int(stage_id)).first()
        if not stage:
            stage = Stage.objects.using(db).first()
        if not stage:
            messages.error(request, "يرجى إنشاء مرحلة دراسية أولاً.")
            return redirect('department_list_create')
        
        subject = None
        if subject_id:
            subject = Subject.objects.using(db).filter(id=subject_id).first()
        if not subject and sem_id:
            subject = stage.subjects.using(db).filter(semester_id=sem_id).first()
        if not subject:
            subject = stage.subjects.using(db).first()

        buffer = generate_submaster_template(stage, subject=subject, using=db)
        resp = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        import urllib.parse
        ascii_fallback = f"Submaster_Template_Stage_{stage.id}" + (f"_Subj_{subject.id}" if subject else "") + ".xlsx"
        utf8_filename = f"قالب_درجات_{stage.name}_{subject.name if subject else 'شيت'}.xlsx"
        encoded_utf8 = urllib.parse.quote(utf8_filename)
        resp['Content-Disposition'] = f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded_utf8}'
        return resp
    return HttpResponse("Unknown template type", status=400)
