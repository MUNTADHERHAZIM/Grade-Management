import io
import openpyxl
from django.db import models
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, Protection
from openpyxl.utils import get_column_letter
from academic.models import (
    Student, StudentEnrollment, Subject, GradeRecord, Department, Stage, StudyType, AcademicYear, Semester, CollegeProfile
)
from academic.utils.arabic_tools import normalize_arabic, find_student_flexible, convert_arabic_digits
from .grading_engine import calculate_grade_record, recalculate_enrollment_results, update_stage_rankings

def generate_student_template():
    """توليد قالب Excel فارغ لاستيراد بيانات الطلاب مع التسامح التام"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "قالب استيراد الطلاب"
    ws.views.sheetView[0].rightToLeft = True

    headers = [
        "الرقم الجامعي",
        "اسم الطالب الرباعي واللقب",
        "الجنس",
        "نوع الدراسة",
        "القسم",
        "المرحلة"
    ]

    header_font = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    align_center = Alignment(horizontal="center", vertical="center")

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = align_center

    # صف أمثلة توضيحية
    sample_row = ["2021001", "محمد باقر هاني طه جايد", "ذكر", "صباحية", "إدارة الاعمال", "المرحلة الثانية"]
    for col_num, val in enumerate(sample_row, 1):
        cell = ws.cell(row=2, column=col_num, value=val)
        cell.alignment = align_center

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 15)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer

def export_students_to_excel(using=None, filters=None):
    """تصدير جميع الطلاب المسجلين بالكلية إلى ملف Excel احترافي ومنسق بعمود موحد للمرحلة والقسم مع دعم الفلاتر"""
    db = using or 'default'
    students = Student.objects.using(db).select_related('department', 'study_type', 'current_stage')

    if filters:
        q = filters.get('q')
        dept_id = filters.get('department_id')
        stage_id = filters.get('stage_id')
        gender = filters.get('gender')
        study_id = filters.get('study_type_id')
        status = filters.get('status')

        if q:
            students = students.filter(
                models.Q(student_id__icontains=q) | models.Q(full_name__icontains=q)
            )
        if dept_id and str(dept_id).isdigit():
            students = students.filter(department_id=int(dept_id))
        if stage_id and str(stage_id).isdigit():
            students = students.filter(current_stage_id=int(stage_id))
        if gender in ['M', 'F']:
            students = students.filter(gender=gender)
        if study_id and str(study_id).isdigit():
            students = students.filter(study_type_id=int(study_id))
        if status:
            students = students.filter(status=status)

    students = students.order_by('full_name')

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "سجل بيانات الطلبة"
    ws.views.sheetView[0].rightToLeft = True

    headers = [
        "الرقم الجامعي",
        "اسم الطالب الرباعي واللقب",
        "الجنس",
        "نوع الدراسة",
        "القسم",
        "المرحلة",
        "حالة القيد"
    ]

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    align_center = Alignment(horizontal="center", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")
    thin_border = Border(
        left=Side(style='thin', color='D1D5DB'),
        right=Side(style='thin', color='D1D5DB'),
        top=Side(style='thin', color='D1D5DB'),
        bottom=Side(style='thin', color='D1D5DB')
    )

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = align_center
        cell.border = thin_border

    ws.row_dimensions[1].height = 28
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    for idx, st in enumerate(students, 1):
        row_num = idx + 1
        gender_text = "ذكر" if st.gender == 'M' else "أنثى"
        study_type_text = st.study_type.name if st.study_type else "الصباحية"
        dept_name = st.department.name if st.department else ""
        stage_name = st.current_stage.name.replace(':', '').strip() if st.current_stage else ""
        status_text = st.get_status_display()

        row_data = [
            st.student_id,
            st.full_name,
            gender_text,
            study_type_text,
            dept_name,
            stage_name,
            status_text
        ]

        for col_num, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_num, column=col_num, value=val)
            cell.font = Font(name="Calibri", size=11)
            cell.border = thin_border
            if col_num in (1, 3, 4, 6, 7):
                cell.alignment = align_center
            else:
                cell.alignment = align_right
            if idx % 2 == 0:
                cell.fill = zebra_fill

        ws.row_dimensions[row_num].height = 22

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 15)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer

def import_students_from_excel(file_obj, using=None):
    """استيراد الطلاب من ملف Excel مع التسامح العالي ومنع التكرار ومعالجة إزاحة الأعمدة بدقة"""
    db = using or 'default'
    wb = openpyxl.load_workbook(file_obj, data_only=True)
    ws = wb.active

    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return 0, ["الملف فارغ أو لا يحتوي على صفوف بيانات."]

    success_count = 0
    errors = []

    # البحث الذكي عن صف العناوين في أول 5 أسطر
    header_row_idx = -1
    col_map = {}
    for r_idx in range(min(5, len(rows))):
        candidate_row = [str(c or '').strip() for c in rows[r_idx]]
        temp_map = {}
        for idx, h in enumerate(candidate_row):
            h_norm = normalize_arabic(h)
            if 'رقم' in h_norm and ('جامع' in h_norm or 'طالب' in h_norm or 'قيد' in h_norm or 'كود' in h_norm):
                temp_map['student_id'] = idx
            elif 'اسم' in h_norm and ('طالب' in h_norm or 'رباع' in h_norm or 'كامل' in h_norm or 'ثلاث' in h_norm or h_norm == 'اسم'):
                temp_map['full_name'] = idx
            elif 'جنس' in h_norm:
                temp_map['gender'] = idx
            elif 'دراس' in h_norm:
                temp_map['study_type'] = idx
            elif 'رمز' in h_norm and 'قسم' in h_norm:
                temp_map['dept_code'] = idx
            elif 'قسم' in h_norm and 'dept_code' not in temp_map:
                temp_map['dept_name'] = idx
            elif 'رقم' in h_norm and 'مرحل' in h_norm:
                temp_map['stage_num'] = idx
            elif 'مرحل' in h_norm and 'stage_num' not in temp_map:
                temp_map['stage_name'] = idx
            elif 'حال' in h_norm or 'قيد' in h_norm:
                temp_map['status'] = idx
        if 'student_id' in temp_map or 'full_name' in temp_map:
            header_row_idx = r_idx
            col_map = temp_map
            break

    start_data_idx = header_row_idx + 1 if header_row_idx >= 0 else 0
    use_named_cols = bool(col_map)

    for row_idx, row in enumerate(rows[start_data_idx:], start=start_data_idx + 1):
        if not row or not any(row):
            continue

        if use_named_cols:
            s_idx = col_map.get('student_id', 0)
            f_idx = col_map.get('full_name', 1)
            g_idx = col_map.get('gender')
            t_idx = col_map.get('study_type')
            dc_idx = col_map.get('dept_code', col_map.get('dept_name'))
            sn_idx = col_map.get('stage_num', col_map.get('stage_name'))
            st_idx = col_map.get('status')

            student_id = str(row[s_idx]).strip() if s_idx is not None and len(row) > s_idx and row[s_idx] is not None else None
            full_name = str(row[f_idx]).strip() if f_idx is not None and len(row) > f_idx and row[f_idx] is not None else None
            gender_text = str(row[g_idx]).strip() if g_idx is not None and len(row) > g_idx and row[g_idx] is not None else "ذكر"
            study_type_text = str(row[t_idx]).strip() if t_idx is not None and len(row) > t_idx and row[t_idx] is not None else "صباحية"
            dept_code = str(row[dc_idx]).strip() if dc_idx is not None and len(row) > dc_idx and row[dc_idx] is not None else None
            stage_val = row[sn_idx] if sn_idx is not None and len(row) > sn_idx and row[sn_idx] is not None else 1
            status_text = str(row[st_idx]).strip() if st_idx is not None and len(row) > st_idx and row[st_idx] is not None else "مستمر"
        else:
            student_id = str(row[0]).strip() if row[0] is not None else None
            full_name = str(row[1]).strip() if len(row) > 1 and row[1] is not None else None
            gender_text = str(row[2]).strip() if len(row) > 2 and row[2] is not None else "ذكر"
            study_type_text = str(row[3]).strip() if len(row) > 3 and row[3] is not None else "صباحية"
            dept_code = str(row[4]).strip() if len(row) > 4 and row[4] is not None else None
            stage_val = row[5] if len(row) > 5 and row[5] is not None else 1
            status_text = str(row[6]).strip() if len(row) > 6 and row[6] is not None else "مستمر"

        if not student_id or not full_name:
            continue

        # تجاهل صفوف الترويسة المكررة أو غير الصالحة
        h_check_id = normalize_arabic(student_id)
        h_check_name = normalize_arabic(full_name)
        if h_check_id in ['ت', 'تسلسل', 'الرقم', 'الرقم الجامعي'] or h_check_name in ['اسم الطالب', 'الاسم', 'اسم الطالب الرباعي واللقب', 'الرقم الجامعي']:
            continue

        # معالجة إزاحة الأعمدة: إذا كان full_name أرقاماً بحتة (مثل 2021031) و student_id تسلسل قصير (1..9)
        if full_name.isdigit() and len(student_id) <= 3 and len(row) > 2 and row[2] and not str(row[2]).strip().isdigit():
            student_id = full_name
            full_name = str(row[2]).strip()
            if len(row) > 3 and row[3]:
                gender_text = str(row[3]).strip()
            if len(row) > 4 and row[4]:
                study_type_text = str(row[4]).strip()

        # تسامح مع كتابة الجنس (انثى، أنثى، F، أنثي)
        norm_gender = normalize_arabic(gender_text)
        gender = 'F' if ('انث' in norm_gender or norm_gender == 'f') else 'M'

        # تحديد القسم مع مطابقة مرنة
        dept = None
        if dept_code:
            dept = Department.objects.using(db).filter(code__iexact=dept_code).first()
            if not dept:
                for d in Department.objects.using(db).all():
                    if normalize_arabic(d.name) == normalize_arabic(dept_code):
                        dept = d
                        break
        if not dept:
            dept = Department.objects.using(db).first()
        if not dept:
            new_code = (dept_code[:20].upper() if dept_code and dept_code.isascii() else "GEN")
            new_name = dept_code if dept_code else "القسم العام"
            dept, _ = Department.objects.using(db).get_or_create(
                code=new_code,
                defaults={'name': new_name}
            )

        # تسامح مع نوع الدراسة (صباحي، صباحية، مسائي، مسائية)
        norm_study = normalize_arabic(study_type_text)
        study_code = 'EVENING' if ('مسائ' in norm_study) else 'MORNING'
        study_type, _ = StudyType.objects.using(db).get_or_create(
            code=study_code,
            defaults={'name': 'الصباحية' if study_code == 'MORNING' else 'المسائية'}
        )

        # تسامح مع حالة القيد
        norm_status = normalize_arabic(status_text)
        if 'مؤجل' in norm_status:
            student_status = Student.STATUS_DEFERRED
        elif 'مرقن' in norm_status or 'فصل' in norm_status:
            student_status = Student.STATUS_SUSPENDED
        elif 'تخرج' in norm_status or 'متخرج' in norm_status:
            student_status = Student.STATUS_GRADUATED
        else:
            student_status = Student.STATUS_ACTIVE

        # قراءة واستنتاج رقم المرحلة بمرونة تامة مع دعم الأرقام الصريحة والنصوص
        stage_num = 1
        s_val_str = convert_arabic_digits(str(stage_val or '')).strip()
        try:
            stage_num = int(float(s_val_str))
        except (ValueError, TypeError):
            norm_s = normalize_arabic(s_val_str)
            if '6' in norm_s or 'سادس' in norm_s:
                stage_num = 6
            elif '5' in norm_s or 'خامس' in norm_s:
                stage_num = 5
            elif '4' in norm_s or 'رابع' in norm_s:
                stage_num = 4
            elif '3' in norm_s or 'ثالث' in norm_s:
                stage_num = 3
            elif '2' in norm_s or 'ثان' in norm_s:
                stage_num = 2
            elif '1' in norm_s or 'اول' in norm_s:
                stage_num = 1
            else:
                stage_num = 1

        stage = Stage.objects.using(db).filter(program__department=dept, stage_number=stage_num).first()
        if not stage:
            stage = Stage.objects.using(db).filter(stage_number=stage_num).first()
        if not stage and dept:
            # إنشاء المرحلة والكورسات آلياً إن لم تكن موجودة لتجنب تجاهل بيانات ملف Excel
            from academic.models import Program
            prog = Program.objects.using(db).filter(department=dept).first()
            if not prog:
                prog = Program.objects.using(db).create(
                    department=dept,
                    name=f"برنامج {dept.name}",
                    total_stages=max(4, stage_num)
                )
            stage, _ = Stage.objects.using(db).get_or_create(
                program=prog,
                stage_number=stage_num,
                defaults={'name': Stage.STAGE_NAMES.get(stage_num, f"المرحلة {stage_num}")}
            )
            Semester.objects.using(db).get_or_create(stage=stage, term_type=Semester.TERM_FIRST, defaults={'name': 'الكورس الأول'})
            Semester.objects.using(db).get_or_create(stage=stage, term_type=Semester.TERM_SECOND, defaults={'name': 'الكورس الثاني'})

        # منع التكرار بدون الكتابة فوق طالب آخر يشترك بنفس الرقم الجامعي في مرحلة مختلفة
        norm_full_name = normalize_arabic(full_name)
        existing_by_id = Student.objects.using(db).filter(student_id=student_id).first()
        existing_student = None

        if existing_by_id:
            if normalize_arabic(existing_by_id.full_name) == norm_full_name:
                existing_student = existing_by_id
            else:
                # رقم الطالب مستخدم لطالب آخر مختلف الاسم/المرحلة: لا نحذف أو نستبدل الطالب السابق
                base_id = f"{student_id}-S{stage_num}"
                candidate_id = base_id
                suffix = 1
                while Student.objects.using(db).filter(student_id=candidate_id).exists():
                    suffix += 1
                    candidate_id = f"{base_id}-{suffix}"
                errors.append(
                    f"الصف {row_idx}: الرقم الجامعي ({student_id}) مكرر لطالب آخر؛ تم استيراد '{full_name}' برقم مميز ({candidate_id}) لتجنب استبدال البيانات."
                )
                student_id = candidate_id

        if not existing_student:
            for s in Student.objects.using(db).filter(department=dept):
                if normalize_arabic(s.full_name) == norm_full_name and (not stage or s.current_stage_id == stage.id):
                    existing_student = s
                    break

        if existing_student:
            existing_student.student_id = student_id
            existing_student.full_name = full_name
            existing_student.gender = gender
            existing_student.department = dept
            existing_student.study_type = study_type
            existing_student.status = student_status
            if stage:
                existing_student.current_stage = stage
                # تحديث مرحلة قيد الطالب الأكاديمي إن وجد
                for enr in existing_student.enrollments.using(db).all():
                    enr.stage = stage
                    enr.save(using=db)
            existing_student.save(using=db)
        else:
            new_st = Student.objects.using(db).create(
                student_id=student_id,
                full_name=full_name,
                gender=gender,
                department=dept,
                study_type=study_type,
                current_stage=stage,
                status=student_status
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
                        defaults={'study_type': study_type}
                    )

        success_count += 1

    return success_count, errors

def generate_submaster_template(stage, subject=None, using=None):
    """
    توليد قالب Excel رسمي واحترافي لدرجات السعي والامتحانات:
    1. ترويسة أكاديمية واضحة تبيّن اسم الكلية، القسم، المرحلة، والمادة الدراسية ووحداتها وتوزيع درجاتها.
    2. قفل وحماية بيانات الطلبة (الرقم الجامعي والاسم) ضد التعديل أو الحذف العرضي.
    3. جعل حقول الدرجات والملاحظات فقط قابلة للتعديل والكتابة (Protection unlocked).
    4. تمييز خلايا إدخال الدرجات بلون خلفية ناعم ومريح مع حدود منسقة.
    """
    db = using or 'default'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "درجات السعي والامتحانات"
    ws.views.sheetView[0].rightToLeft = True

    # جلب هوية الكلية
    profile = CollegeProfile.get_profile(using=db)
    college_title = profile.college_name if profile and profile.college_name else "كلية الكنوز الجامعة الأهلية"
    univ_title = profile.university_name if profile and profile.university_name else "وزارة التعليم العالي والبحث العلمي"

    dept_name = "-"
    if stage:
        if hasattr(stage, 'department') and stage.department:
            dept_name = stage.department.name
        elif hasattr(stage, 'program') and stage.program and stage.program.department:
            dept_name = stage.program.department.name
    stage_name = stage.name if stage else "-"
    subj_name = subject.name if subject else "المادة الدراسية"
    subj_code = subject.code if subject and subject.code else "-"
    subj_units = subject.units if subject else "-"
    subj_type = "نظري + عملي" if (subject and subject.has_practical) else "نظري فقط"
    cw_max = int(subject.max_coursework_total) if subject and hasattr(subject, 'max_coursework_total') else int(getattr(subject, 'coursework_max', 40))
    fn_max = int(subject.max_final_total) if subject and hasattr(subject, 'max_final_total') else int(getattr(subject, 'final_max', 60))
    sem_name = subject.semester.name if (subject and subject.semester) else "الكورس المعتمد"

    # تنسيقات وأنماط متقدمة
    font_top = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    font_sub = Font(name="Calibri", size=10, bold=True, color="E2E8F0")
    font_subject_banner = Font(name="Calibri", size=11, bold=True, color="064E3B")
    font_instructions = Font(name="Calibri", size=9, bold=True, color="1E3A8A")
    font_table_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_data = Font(name="Calibri", size=10, bold=False, color="0F172A")
    font_bold_data = Font(name="Calibri", size=10, bold=True, color="0F172A")

    fill_top = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    fill_sub = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    fill_subj = PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid")
    fill_inst = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
    fill_header = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    fill_editable = PatternFill(start_color="F0FDF4", end_color="F0FDF4", fill_type="solid")
    fill_locked = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_right = Alignment(horizontal="right", vertical="center")

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )
    header_border = Border(
        left=Side(style='thin', color='047857'),
        right=Side(style='thin', color='047857'),
        top=Side(style='thin', color='047857'),
        bottom=Side(style='thin', color='047857')
    )

    unlocked_protection = Protection(locked=False)
    locked_protection = Protection(locked=True)

    system_type = stage.effective_system_type if stage else 'SEMESTER'
    system_display = stage.effective_system_display if stage else 'النظام الفصلي'
    last_col_letter = 'N' if system_type == 'BOLOGNA' else ('I' if system_type == 'COURSES' else 'K')

    # 1. الصف الأول: الترويسة العليا للمؤسسة
    ws.merge_cells(f'A1:{last_col_letter}1')
    c1 = ws['A1']
    c1.value = f"جمهورية العراق - {univ_title}  |  {college_title}"
    c1.font = font_top
    c1.fill = fill_top
    c1.alignment = align_center
    ws.row_dimensions[1].height = 28

    # 2. الصف الثاني: سياق القسم والمرحلة
    ws.merge_cells(f'A2:{last_col_letter}2')
    c2 = ws['A2']
    c2.value = f"قسم: {dept_name}  |  المرحلة: {stage_name}  |  {sem_name}  |  النظام: {system_display}"
    c2.font = font_sub
    c2.fill = fill_sub
    c2.alignment = align_center
    ws.row_dimensions[2].height = 22

    # 3. الصف الثالث: بيانات المادة الدراسية البارزة
    ws.merge_cells(f'A3:{last_col_letter}3')
    c3 = ws['A3']
    c3.value = f"📘 المادة الدراسية: {subj_name}  (رمز المادة: {subj_code}  |  عدد الوحدات: {subj_units}  |  نوع المادة: {subj_type})"
    c3.font = font_subject_banner
    c3.fill = fill_subj
    c3.alignment = align_center
    c3.border = header_border
    ws.row_dimensions[3].height = 25

    # 4. الصف الرابع: توزيع الأوزان وإرشاد التأمين
    ws.merge_cells(f'A4:{last_col_letter}4')
    c4 = ws['A4']
    if system_type == 'BOLOGNA':
        c4.value = "⚖️ توزيع الدرجات (مسار بولونيا): التقييم التكويني (40) + منتصف الفصل (10) + الاختبار النهائي (50) = 100 | درجة النجاح الصغرى: 50 | ✏️ أدخل الدرجات ثم ارفع الملف عبر [استيراد الدرجات Excel]."
    elif system_type == 'COURSES':
        c4.value = f"⚖️ توزيع الدرجات (نظام المقررات): السعي ({cw_max}) + النهائي ({fn_max}) = 100 | درجة النجاح الصغرى: 50 | ✏️ أدخل الدرجات ثم ارفع الملف عبر [استيراد الدرجات Excel]."
    else:
        c4.value = f"⚖️ توزيع الدرجات ({system_display}): السعي ({cw_max}) + النهائي ({fn_max}) | درجة النجاح الصغرى: 50 | ✏️ أدخل درجات الطلبة ثم ارفع الملف عبر [استيراد الدرجات Excel]."
    c4.font = font_instructions
    c4.fill = fill_inst
    c4.alignment = align_center
    ws.row_dimensions[4].height = 22

    # 5. الصف الخامس: فارغ
    ws.row_dimensions[5].height = 8

    # 6. الصف السادس: عناوين أعمدة الجدول حسب النظام
    if system_type == 'BOLOGNA':
        headers = [
            ("ت", 6),
            ("الرقم الجامعي", 16),
            ("اسم الطالب", 32),
            ("حالة الطالب", 14),
            ("التقييم التكويني (40)", 18),
            ("اختبار منتصف الفصل (10)", 20),
            ("الاختبار العملي النهائي", 18),
            ("الاختبار النظري النهائي", 18),
            ("نتيجة الاختبار النهائي (50)", 20),
            ("النتيجة النهائية (100)", 18),
            ("درجات المعالجة", 16),
            ("النتيجة النهائية بعد المعالجة", 22),
            ("حالة الحضور", 14),
            ("حالة الدرجة", 14),
        ]
    elif system_type == 'COURSES':
        headers = [
            ("ت", 6),
            ("الرقم الجامعي", 16),
            ("اسم الطالب", 32),
            (f"سعي نظري\n(من {cw_max})", 14),
            ("سعي عملي", 14),
            ("الاختبار النظري النهائي", 18),
            ("الاختبار العملي النهائي", 18),
            ("حالة الحضور", 14),
            ("ملاحظات", 24),
        ]
    else:
        headers = [
            ("ت", 6),
            ("الرقم الجامعي", 16),
            ("اسم الطالب الرباعي واللقب", 32),
            (f"سعي نظري\n(من {cw_max if not (subject and subject.has_practical) else cw_max // 2 + 10})", 14),
            (f"سعي عملي\n(من {cw_max // 2 - 10 if (subject and subject.has_practical) else 0})", 14),
            ("امتحان دور اول نظري", 16),
            ("امتحان دور اول عملي", 16),
            ("امتحان دور ثاني نظري", 16),
            ("امتحان دور ثاني عملي", 16),
            ("حالة الحضور", 14),
            ("ملاحظات", 24),
        ]

    ws.row_dimensions[6].height = 32
    for col_idx, (h_title, col_width) in enumerate(headers, start=1):
        cell = ws.cell(row=6, column=col_idx, value=h_title)
        cell.font = font_table_header
        cell.fill = fill_header
        cell.alignment = align_center
        cell.border = header_border
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = col_width

    # 7. صفوف بيانات الطلبة (ابتداءً من الصف 7)
    enrollments = StudentEnrollment.objects.using(db).filter(stage=stage).select_related('student').order_by('student__full_name')
    start_data_row = 7

    for row_num, enr in enumerate(enrollments, start=start_data_row):
        ws.row_dimensions[row_num].height = 22

        # ت (Locked)
        c_seq = ws.cell(row=row_num, column=1, value=row_num - start_data_row + 1)
        c_seq.alignment = align_center
        c_seq.font = font_sub
        c_seq.fill = fill_locked
        c_seq.border = thin_border
        c_seq.protection = locked_protection

        # الرقم الجامعي (Locked)
        c_id = ws.cell(row=row_num, column=2, value=str(enr.student.student_id))
        c_id.alignment = align_center
        c_id.font = font_bold_data
        c_id.fill = fill_locked
        c_id.border = thin_border
        c_id.protection = locked_protection

        # اسم الطالب (Locked)
        c_name = ws.cell(row=row_num, column=3, value=enr.student.full_name)
        c_name.alignment = align_right
        c_name.font = font_bold_data
        c_name.fill = fill_locked
        c_name.border = thin_border
        c_name.protection = locked_protection

        # جلب الدرجة الحالية إن وجدت
        g = None
        if subject:
            g = enr.grades.using(db).filter(subject=subject).first()

        att_val = g.get_attendance_status_display() if g else "حاضر"

        if system_type == 'BOLOGNA':
            # حالة الطالب (Locked)
            c_status = ws.cell(row=row_num, column=4, value=enr.student.get_status_display())
            c_status.alignment = align_center
            c_status.font = font_data
            c_status.fill = fill_locked
            c_status.border = thin_border
            c_status.protection = locked_protection

            cw_th_val = g.coursework_theory if g and g.coursework_theory is not None else ""
            midterm_val = g.midterm_exam if g and g.midterm_exam is not None else ""
            r1_pr_val = g.round1_practical if g and g.round1_practical is not None else ("-" if not (subject and subject.has_practical) else "")
            r1_th_val = g.round1_theory if g and g.round1_theory is not None else ""
            r1_tot_val = g.round1_exam_total if g and g.round1_exam_total is not None else ""
            before_dec_val = g.grade_before_decision if g and g.grade_before_decision is not None else ""
            dec_val = g.decision_applied if g and g.decision_applied is not None else 0
            after_dec_val = g.effective_final_grade if g and g.effective_final_grade is not None else ""
            grade_status_val = ("ناجح" if g.is_passed else "راسب") if (g and g.effective_final_grade is not None) else "-"

            grade_cols = [
                (5, cw_th_val, align_center, True),
                (6, midterm_val, align_center, True),
                (7, r1_pr_val, align_center, bool(subject and subject.has_practical)),
                (8, r1_th_val, align_center, True),
                (9, r1_tot_val, align_center, False),
                (10, before_dec_val, align_center, False),
                (11, dec_val, align_center, True),
                (12, after_dec_val, align_center, False),
                (13, att_val, align_center, True),
                (14, grade_status_val, align_center, False),
            ]
        elif system_type == 'COURSES':
            cw_th_val = g.coursework_theory if g and g.coursework_theory is not None else ""
            cw_pr_val = g.coursework_practical if g and g.coursework_practical is not None else ""
            r1_th_val = g.round1_theory if g and g.round1_theory is not None else ""
            r1_pr_val = g.round1_practical if g and g.round1_practical is not None else ""
            notes_val = g.notes if g and g.notes else ""
            grade_cols = [
                (4, cw_th_val, align_center, True),
                (5, cw_pr_val, align_center, bool(subject and subject.has_practical)),
                (6, r1_th_val, align_center, True),
                (7, r1_pr_val, align_center, bool(subject and subject.has_practical)),
                (8, att_val, align_center, True),
                (9, notes_val, align_right, True),
            ]
        else:
            cw_th_val = g.coursework_theory if g and g.coursework_theory is not None else ""
            cw_pr_val = g.coursework_practical if g and g.coursework_practical is not None else ""
            r1_th_val = g.round1_theory if g and g.round1_theory is not None else ""
            r1_pr_val = g.round1_practical if g and g.round1_practical is not None else ""
            r2_th_val = g.round2_theory if g and g.round2_theory is not None else ""
            r2_pr_val = g.round2_practical if g and g.round2_practical is not None else ""
            notes_val = g.notes if g and g.notes else ""
            grade_cols = [
                (4, cw_th_val, align_center, True),
                (5, cw_pr_val, align_center, bool(subject and subject.has_practical)),
                (6, r1_th_val, align_center, True),
                (7, r1_pr_val, align_center, bool(subject and subject.has_practical)),
                (8, r2_th_val, align_center, True),
                (9, r2_pr_val, align_center, bool(subject and subject.has_practical)),
                (10, att_val, align_center, True),
                (11, notes_val, align_right, True),
            ]

        for col_idx, val, align, is_editable in grade_cols:
            c_grade = ws.cell(row=row_num, column=col_idx, value=val)
            c_grade.alignment = align
            c_grade.font = font_data
            c_grade.fill = fill_editable if is_editable else fill_locked
            c_grade.border = thin_border
            c_grade.protection = unlocked_protection if is_editable else locked_protection

    # إبقاء ورقة العمل مفتوحة بالكامل بدون قفل لتسهيل إدخال الدرجات والنسخ واللصق في Excel
    ws.protection.sheet = False

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer

def import_grades_from_excel(file_obj, stage, subject, academic_year, using=None):
    """
    استيراد الدرجات من Excel بمرونة وتسامح تام مع الحروف العربية والترويسات المختلفة:
    1. يكتشف صف ترويسة الجدول تلقائياً سواء كان في الصف 1 (القوالب القديمة) أو الصف 6 وما بعده (القوالب الرسمية الحديثة).
    2. يطابق الطالب بالرقم الجامعي أو بالاسم العربي المطبّع (أ/ا/إ، ة/ه، ي/ى).
    3. يحول الأرقام الهندية/العربية (٠-٩) والفواصل العشرية تلقائياً.
    4. يتحقق من حدود الدرجات (0-100) لمنع الأخطاء غير المقصودة.
    5. يحفظ السجلات ويعيد احتساب السعي والدور الأول والثاني والمعدلات فورياً.
    """
    db = using or 'default'
    wb = openpyxl.load_workbook(file_obj, data_only=True)
    ws = wb.active

    # 1. البحث الديناميكي عن صف ترويسة الأعمدة (Row 1 to 15)
    header_row_idx = None
    header_row = []
    for r_idx in range(1, min(16, ws.max_row + 1)):
        row_vals = [str(cell.value or '').strip() for cell in ws[r_idx]]
        norm_row_text = " ".join([normalize_arabic(v) for v in row_vals])
        if ('رقم' in norm_row_text or 'كود' in norm_row_text or 'جامعي' in norm_row_text or 'id' in norm_row_text.lower()) and \
           ('اسم' in norm_row_text or 'طالب' in norm_row_text or 'سعي' in norm_row_text):
            header_row_idx = r_idx
            header_row = row_vals
            break

    if not header_row_idx:
        # كخيار احتياطي، استخدام الصف الأول
        header_row_idx = 1
        header_row = [str(c or '').strip() for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]

    col_map = {}
    for idx, h in enumerate(header_row):
        norm_h = normalize_arabic(h)
        if 'رقم' in norm_h or 'كود' in norm_h or 'جامعي' in norm_h or 'id' in norm_h.lower():
            if 'id' not in col_map:
                col_map['id'] = idx
        elif 'اسم' in norm_h or ('طالب' in norm_h and 'حاله' not in norm_h):
            if 'name' not in col_map:
                col_map['name'] = idx
        elif 'التقييم التكويني' in norm_h or 'تكويني' in norm_h or 'سعي نظري' in norm_h or ('سعي' in norm_h and 'نظري' in norm_h) or ('سعي' in norm_h and 'عملي' not in norm_h):
            if 'cw_th' not in col_map:
                col_map['cw_th'] = idx
        elif 'منتصف' in norm_h:
            if 'midterm' not in col_map:
                col_map['midterm'] = idx
        elif 'سعي عملي' in norm_h or ('سعي' in norm_h and 'عملي' in norm_h):
            if 'cw_pr' not in col_map:
                col_map['cw_pr'] = idx
        elif 'الاختبار العملي' in norm_h or ('عملي' in norm_h and 'نهائي' in norm_h) or ('دور اول' in norm_h and 'عملي' in norm_h) or ('اول' in norm_h and 'عملي' in norm_h):
            if 'r1_pr' not in col_map:
                col_map['r1_pr'] = idx
        elif 'الاختبار النظري' in norm_h or ('نظري' in norm_h and 'نهائي' in norm_h) or ('دور اول' in norm_h and 'نظري' in norm_h) or ('اول' in norm_h and 'نظري' in norm_h) or ('دور اول' in norm_h and 'عملي' not in norm_h) or ('اول' in norm_h and 'عملي' not in norm_h and 'سعي' not in norm_h):
            if 'r1_th' not in col_map:
                col_map['r1_th'] = idx
        elif 'درجات المعالجه' in norm_h or 'معالجه' in norm_h or 'قرار' in norm_h:
            if 'decision' not in col_map:
                col_map['decision'] = idx
        elif 'حاله الحضور' in norm_h or 'حضور' in norm_h:
            if 'attendance' not in col_map:
                col_map['attendance'] = idx
        elif ('دور ثاني' in norm_h and 'نظري' in norm_h) or ('ثاني' in norm_h and 'نظري' in norm_h) or ('دور ثاني' in norm_h and 'عملي' not in norm_h) or ('ثاني' in norm_h and 'عملي' not in norm_h):
            if 'r2_th' not in col_map:
                col_map['r2_th'] = idx
        elif ('دور ثاني' in norm_h and 'عملي' in norm_h) or ('ثاني' in norm_h and 'عملي' in norm_h):
            if 'r2_pr' not in col_map:
                col_map['r2_pr'] = idx
        elif 'ملاحظ' in norm_h:
            if 'notes' not in col_map:
                col_map['notes'] = idx

    enrollments = StudentEnrollment.objects.using(db).filter(
        stage=stage, academic_year=academic_year
    ).select_related('student')

    # خرائط مطابقة الطلاب
    id_map = {str(enr.student.student_id).strip(): enr for enr in enrollments}
    name_map = {normalize_arabic(enr.student.full_name): enr for enr in enrollments}

    success_count = 0
    errors = []

    def parse_grade(val, field_name="الدرجة", row_num=0):
        if val is None:
            return None
        s = str(val).strip()
        if s in ['', '-', 'None', 'غائب', 'مؤجل', 'null']:
            return None
        # تحويل الأرقام الهندية وتبديل الفاصلة بالنقطة
        s = convert_arabic_digits(s).replace(',', '.')
        try:
            num = float(s)
            if num < 0 or num > 100:
                errors.append(f"الصف {row_num}: قيمة {field_name} ({num}) خارج النطاق المقبول (0 - 100).")
                return None
            return round(num, 2)
        except (ValueError, TypeError):
            return None

    system_type = stage.effective_system_type if stage else 'SEMESTER'
    for row_idx, row in enumerate(ws.iter_rows(min_row=header_row_idx + 1, values_only=True), start=header_row_idx + 1):
        if not row or not any(row):
            continue

        raw_id = convert_arabic_digits(str(row[col_map['id']] if 'id' in col_map and col_map['id'] < len(row) and row[col_map['id']] is not None else '').strip())
        raw_name = str(row[col_map['name']] if 'name' in col_map and col_map['name'] < len(row) and row[col_map['name']] is not None else '').strip()

        if not raw_id and not raw_name:
            continue

        enr = id_map.get(raw_id)
        if not enr and raw_name:
            norm_name = normalize_arabic(raw_name)
            enr = name_map.get(norm_name)
            if not enr:
                target_words = norm_name.split()
                if len(target_words) >= 3:
                    for norm_db_name, db_enr in name_map.items():
                        if norm_db_name.split()[:3] == target_words[:3]:
                            enr = db_enr
                            break

        if not enr:
            errors.append(f"الصف {row_idx}: تعذر العثور على الطالب '{raw_name}' ({raw_id}).")
            continue

        record, _ = GradeRecord.objects.using(db).get_or_create(enrollment=enr, subject=subject)

        if 'cw_th' in col_map and col_map['cw_th'] < len(row):
            val = parse_grade(row[col_map['cw_th']], "التقييم التكويني / السعي النظري", row_idx)
            if val is not None:
                if system_type == 'BOLOGNA' and val > 40:
                    errors.append(f"الصف {row_idx}: التقييم التكويني ({val}) لا يقبل الزيادة عن 40؛ تم ضبطه إلى 40.")
                    val = 40.0
                record.coursework_theory = val

        if 'midterm' in col_map and col_map['midterm'] < len(row):
            val = parse_grade(row[col_map['midterm']], "اختبار منتصف الفصل (10)", row_idx)
            if val is not None:
                if system_type == 'BOLOGNA' and val > 10:
                    errors.append(f"الصف {row_idx}: اختبار منتصف الفصل ({val}) لا يقبل الزيادة عن 10؛ تم ضبطه إلى 10.")
                    val = 10.0
                record.midterm_exam = val

        if 'cw_pr' in col_map and col_map['cw_pr'] < len(row):
            val = parse_grade(row[col_map['cw_pr']], "سعي عملي", row_idx)
            if val is not None:
                record.coursework_practical = val

        if 'r1_th' in col_map and col_map['r1_th'] < len(row):
            val = parse_grade(row[col_map['r1_th']], "الاختبار النظري النهائي", row_idx)
            if val is not None:
                if system_type == 'BOLOGNA' and val > 50:
                    errors.append(f"الصف {row_idx}: الاختبار النظري النهائي ({val}) تجاوز 50؛ تم ضبطه إلى 50.")
                    val = 50.0
                record.round1_theory = val

        if 'r1_pr' in col_map and col_map['r1_pr'] < len(row):
            val = parse_grade(row[col_map['r1_pr']], "الاختبار العملي النهائي", row_idx)
            if val is not None:
                if system_type == 'BOLOGNA' and val > 50:
                    val = 50.0
                record.round1_practical = val

        if 'decision' in col_map and col_map['decision'] < len(row):
            val = parse_grade(row[col_map['decision']], "درجات المعالجة", row_idx)
            if val is not None:
                record.decision_applied = val

        if 'attendance' in col_map and col_map['attendance'] < len(row):
            raw_att = normalize_arabic(str(row[col_map['attendance']] or '').strip())
            if 'غايب' in raw_att or 'غائب' in raw_att or 'absent' in raw_att.lower():
                record.attendance_status = GradeRecord.ATTENDANCE_ABSENT
            else:
                record.attendance_status = GradeRecord.ATTENDANCE_PRESENT

        if 'r2_th' in col_map and col_map['r2_th'] < len(row):
            val = parse_grade(row[col_map['r2_th']], "دور ثاني نظري", row_idx)
            if val is not None:
                record.round2_theory = val

        if 'r2_pr' in col_map and col_map['r2_pr'] < len(row):
            val = parse_grade(row[col_map['r2_pr']], "دور ثاني عملي", row_idx)
            if val is not None:
                record.round2_practical = val

        if 'notes' in col_map and col_map['notes'] < len(row):
            note_val = str(row[col_map['notes']] or '').strip()
            if note_val:
                record.notes = note_val

        calculate_grade_record(record, save=True, using=db)
        recalculate_enrollment_results(enr, using=db)
        success_count += 1

    update_stage_rankings(stage, academic_year, semester=subject.semester, using=db)
    return success_count, errors

def export_master_sheet_to_excel(stage, academic_year, semester, using=None):
    """
    تصدير سجل الدرجات النهائية العام (Master Sheet) إلى Excel
    مطابق تماماً للأعمدة الثلاثية تحت كل مادة كما في الصورة رقم 2!
    """
    db = using or 'default'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "سجل الدرجات العام"
    ws.views.sheetView[0].rightToLeft = True

    if semester:
        subjects = list(stage.subjects.using(db).filter(semester=semester).order_by('order_index', 'id'))
        sem_title = semester.name
    else:
        subjects = list(stage.subjects.using(db).all().order_by('semester__term_type', 'order_index', 'id'))
        sem_title = "جميع الفصول"
    system_type = stage.effective_system_type if stage else 'SEMESTER'
    system_display = stage.effective_system_display if stage else 'النظام الفصلي'

    # الترويسة الرئيسية
    total_cols = 3 + (len(subjects) * 3) + 9
    end_col_letter = get_column_letter(total_cols)

    ws.merge_cells(f"A1:{end_col_letter}1")
    ws["A1"] = "جمهورية العراق · وزارة التعليم العالي والبحث العلمي · اللجنة الامتحانية المركزية"
    ws["A1"].font = Font(name="Calibri", size=13, bold=True)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")

    ws.merge_cells(f"A2:{end_col_letter}2")
    ws["A2"] = f"سجل الدرجات العام (Master Sheet) - {sem_title} | {system_display} | للعام الدراسي {academic_year.name}"
    ws["A2"].font = Font(name="Calibri", size=12, bold=True, color="0F766E")
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")

    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    unit_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    subj_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    sub_col_fill = PatternFill(start_color="334155", end_color="334155", fill_type="solid")
    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)

    thin_border = Border(
        left=Side(style='thin', color='94A3B8'),
        right=Side(style='thin', color='94A3B8'),
        top=Side(style='thin', color='94A3B8'),
        bottom=Side(style='thin', color='94A3B8')
    )

    # الصف 4: صف الوحدات
    ws.cell(row=4, column=1, value="الوحدات").alignment = align_center
    ws.merge_cells("A4:C4")
    ws["A4"].fill = unit_fill
    ws["A4"].font = header_font

    col_cur = 4
    for s in subjects:
        start_letter = get_column_letter(col_cur)
        end_letter = get_column_letter(col_cur + 2)
        ws.merge_cells(f"{start_letter}4:{end_letter}4")
        cell = ws.cell(row=4, column=col_cur, value=s.units)
        cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell.fill = unit_fill
        cell.alignment = align_center
        col_cur += 3

    # نتائج عامة فوق أعمدة الخلاصة
    start_letter = get_column_letter(col_cur)
    end_letter = get_column_letter(total_cols)
    ws.merge_cells(f"{start_letter}4:{end_letter}4")
    cell = ws.cell(row=4, column=col_cur, value="النتائج والخلاصة")
    cell.font = header_font
    cell.fill = unit_fill
    cell.alignment = align_center

    # الصف 5: صف أسماء المواد والأعمدة الرئيسية
    ws.merge_cells("A5:A6")
    ws["A5"] = "التسلسل"
    ws["A5"].fill = subj_fill
    ws["A5"].font = header_font
    ws["A5"].alignment = align_center

    ws.merge_cells("B5:B6")
    ws["B5"] = "اسم الطالب"
    ws["B5"].fill = subj_fill
    ws["B5"].font = header_font
    ws["B5"].alignment = align_center

    ws.merge_cells("C5:C6")
    ws["C5"] = "الجنس"
    ws["C5"].fill = subj_fill
    ws["C5"].font = header_font
    ws["C5"].alignment = align_center

    col_cur = 4
    for s in subjects:
        start_letter = get_column_letter(col_cur)
        end_letter = get_column_letter(col_cur + 2)
        ws.merge_cells(f"{start_letter}5:{end_letter}5")
        cell = ws.cell(row=5, column=col_cur, value=s.name)
        cell.font = header_font
        cell.fill = subj_fill
        cell.alignment = align_center

        # الصف 6: الأعمدة الثلاثية تحت كل مادة حسب النظام الدراسي
        col1_title = "السعي" if system_type in ('BOLOGNA', 'COURSES') else "الدور الأول"
        col2_title = "النهائي" if system_type in ('BOLOGNA', 'COURSES') else "الدور الثاني"
        col3_title = "الدرجة النهائية" if system_type == 'COURSES' else "الاستحقاق"

        ws.cell(row=6, column=col_cur, value=col1_title).fill = sub_col_fill
        ws.cell(row=6, column=col_cur).font = Font(name="Calibri", size=9, bold=True, color="FFFFFF")
        ws.cell(row=6, column=col_cur).alignment = align_center

        ws.cell(row=6, column=col_cur + 1, value=col2_title).fill = sub_col_fill
        ws.cell(row=6, column=col_cur + 1).font = Font(name="Calibri", size=9, bold=True, color="FFFFFF")
        ws.cell(row=6, column=col_cur + 1).alignment = align_center

        ws.cell(row=6, column=col_cur + 2, value=col3_title).fill = sub_col_fill
        ws.cell(row=6, column=col_cur + 2).font = Font(name="Calibri", size=9, bold=True, color="FFFFFF")
        ws.cell(row=6, column=col_cur + 2).alignment = align_center
        col_cur += 3

    # أعمدة الخلاصة في الصف 5-6
    summary_headers = [
        "النتيجة", "المجموع", "المعدل", "التقدير", "الترتيب",
        "معدل التخرج", "ترتيب التخرج", "تقدير التخرج", "الملاحظات"
    ]
    for idx_s, sh in enumerate(summary_headers):
        c_idx = col_cur + idx_s
        c_letter = get_column_letter(c_idx)
        ws.merge_cells(f"{c_letter}5:{c_letter}6")
        cell = ws.cell(row=5, column=c_idx, value=sh)
        cell.font = header_font
        cell.fill = subj_fill
        cell.alignment = align_center

    # تعبئة بيانات الطلاب
    enrollments = StudentEnrollment.objects.using(db).filter(
        stage=stage, academic_year=academic_year
    ).select_related('student', 'study_type').order_by('student__full_name')

    seen_students = set()
    idx = 0
    for enr in enrollments:
        if enr.student_id in seen_students:
            continue
        seen_students.add(enr.student_id)
        idx += 1
        r_num = 6 + idx
        ws.cell(row=r_num, column=1, value=idx).alignment = align_center
        ws.cell(row=r_num, column=2, value=enr.student.full_name).alignment = Alignment(horizontal="right", vertical="center")
        ws.cell(row=r_num, column=3, value="ذ" if enr.student.gender == 'M' else "أ").alignment = align_center

        grades_map = {g.subject_id: g for g in GradeRecord.objects.using(db).filter(enrollment__student_id=enr.student_id, enrollment__stage=stage, enrollment__academic_year=academic_year)}
        col_offset = 4
        for s in subjects:
            g = grades_map.get(s.id)
            r1 = g.round1_final_grade if g else None
            r2 = g.round2_final_grade if g else None
            cw = g.coursework_total if g else None
            fn_exam = g.round1_exam_total if g else None
            merit = g.effective_final_grade if g else None
            sym = g.appreciation_symbol if g else ""

            if system_type in ('BOLOGNA', 'COURSES'):
                ws.cell(row=r_num, column=col_offset, value=cw if cw is not None else "-").alignment = align_center
                ws.cell(row=r_num, column=col_offset + 1, value=fn_exam if fn_exam is not None else "-").alignment = align_center
            else:
                ws.cell(row=r_num, column=col_offset, value=r1 if r1 is not None else "-").alignment = align_center
                ws.cell(row=r_num, column=col_offset + 1, value=f"{r2}#" if r2 is not None else "-").alignment = align_center
            # الاستحقاق والقرار
            merit_str = "-"
            if merit is not None:
                if g and g.is_decision_used:
                    merit_str = f"{sym} {round(merit)}*"
                elif r2 is not None:
                    merit_str = f"{sym} {round(merit)}#"
                else:
                    merit_str = f"{sym} {round(merit)}"
            ws.cell(row=r_num, column=col_offset + 2, value=merit_str).alignment = align_center
            col_offset += 3

        # الخلاصة
        res_text = "منجز" if (system_type == 'COURSES' and 'منجز' in enr.remarks) else ("ناجح" if ('ناجح' in enr.remarks or enr.final_result in ['PASSED_R1', 'PASSED_R2', 'PASSED_R1_DECISION', 'PASSED_R2_DECISION']) else "راسب")
        ws.cell(row=r_num, column=col_offset, value=res_text).alignment = align_center
        ws.cell(row=r_num, column=col_offset + 1, value=enr.total_raw_score or enr.calculated_average).alignment = align_center
        ws.cell(row=r_num, column=col_offset + 2, value=round(enr.calculated_average, 3)).alignment = align_center
        ws.cell(row=r_num, column=col_offset + 3, value=enr.appreciation).alignment = align_center
        ws.cell(row=r_num, column=col_offset + 4, value=enr.stage_rank or "-").alignment = align_center
        ws.cell(row=r_num, column=col_offset + 5, value=enr.graduation_average or "-").alignment = align_center
        ws.cell(row=r_num, column=col_offset + 6, value=enr.graduation_rank or "-").alignment = align_center
        ws.cell(row=r_num, column=col_offset + 7, value=enr.graduation_appreciation or "-").alignment = align_center
        ws.cell(row=r_num, column=col_offset + 8, value=enr.remarks).alignment = Alignment(horizontal="right", vertical="center")

        for col_k in range(1, total_cols + 1):
            ws.cell(row=r_num, column=col_k).border = thin_border

    # أبعاد الأعمدة
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = 12
    ws.column_dimensions['B'].width = 28 # اسم الطالب

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
