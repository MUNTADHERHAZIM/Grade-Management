from academic.models import GradeRecord, StudentEnrollment, DecisionLog

def get_iraqi_appreciation(grade):
    """إرجاع التقدير والرمز العراقي الرسمي بناءً على الدرجة"""
    if grade is None:
        return "", ""
    val = round(grade, 2)
    int_val = round(val)
    if int_val >= 90:
        return "امتياز", "أ"
    elif int_val >= 80:
        return "جيد جداً", "جـ جـ"
    elif int_val >= 70:
        return "جيد", "جـ"
    elif int_val >= 60:
        return "متوسط", "م"
    elif int_val >= 50:
        return "مقبول", "ل"
    else:
        return "راسب", "ر"

def calculate_grade_record(grade_record, save=True, using=None):
    """حساب المجاميع والدرجات والتقديرات لسجل مادة منفرد مع مراعاة النظام الدراسي المعتمد للمرحلة"""
    system_type = 'SEMESTER'
    try:
        if grade_record.enrollment and grade_record.enrollment.stage:
            system_type = grade_record.enrollment.stage.effective_system_type
    except Exception:
        system_type = 'SEMESTER'

    # مزامنة السعي إذا وُجد المجموع ولم يُحدد النظري
    if grade_record.coursework_total is not None and grade_record.coursework_theory is None and grade_record.coursework_practical is None and grade_record.midterm_exam is None:
        grade_record.coursework_theory = grade_record.coursework_total

    # 1. السعي
    if grade_record.coursework_theory is not None or grade_record.coursework_practical is not None or grade_record.midterm_exam is not None:
        th = grade_record.coursework_theory or 0.0
        pr = grade_record.coursework_practical or 0.0
        mid = grade_record.midterm_exam or 0.0
        grade_record.coursework_total = round(th + pr + mid, 2)

    # مزامنة امتحان الدور الأول
    if grade_record.round1_exam_total is not None and grade_record.round1_theory is None and grade_record.round1_practical is None:
        grade_record.round1_theory = grade_record.round1_exam_total

    # 2. الدور الأول
    if grade_record.coursework_total is not None and (grade_record.round1_theory is not None or grade_record.round1_practical is not None):
        r1_th = grade_record.round1_theory or 0.0
        r1_pr = grade_record.round1_practical or 0.0
        grade_record.round1_exam_total = round(r1_th + r1_pr, 2)
        grade_record.round1_final_grade = round(grade_record.coursework_total + grade_record.round1_exam_total, 2)
    elif grade_record.round1_final_grade is not None and grade_record.coursework_total is not None:
        if grade_record.round1_exam_total is None:
            grade_record.round1_exam_total = round(grade_record.round1_final_grade - grade_record.coursework_total, 2)
        if grade_record.round1_theory is None:
            grade_record.round1_theory = grade_record.round1_exam_total

    # 3. الدور الثاني (متاح في النظام السنوي والفصلي فقط، وغير موجود في بولونيا والمقررات)
    is_round1_passed = (grade_record.round1_final_grade is not None and round(grade_record.round1_final_grade) >= 50)

    if system_type in ('BOLOGNA', 'COURSES') or is_round1_passed:
        # في بولونيا/المقررات أو عند النجاح من الدور الأول: لا دور ثاني
        grade_record.round2_theory = None
        grade_record.round2_practical = None
        grade_record.round2_exam_total = None
        grade_record.round2_final_grade = None
    else:
        # الطالب مكمل أو غائب في الدور الأول، نحسب الدور الثاني فقط إذا كانت هناك درجات مدخلة فعلياً
        has_r2_theory = grade_record.round2_theory is not None
        has_r2_practical = grade_record.round2_practical is not None
        if grade_record.coursework_total is not None and (has_r2_theory or has_r2_practical):
            r2_th = grade_record.round2_theory or 0.0
            r2_pr = grade_record.round2_practical or 0.0
            grade_record.round2_exam_total = round(r2_th + r2_pr, 2)
            grade_record.round2_final_grade = round(grade_record.coursework_total + grade_record.round2_exam_total, 2)
        elif grade_record.round2_final_grade is not None and grade_record.coursework_total is not None:
            if grade_record.round2_exam_total is None:
                grade_record.round2_exam_total = round(grade_record.round2_final_grade - grade_record.coursework_total, 2)
            if grade_record.round2_theory is None:
                grade_record.round2_theory = grade_record.round2_exam_total
        else:
            grade_record.round2_exam_total = None
            grade_record.round2_final_grade = None

    # الدرجة المعتمدة قبل تطبيق القرار (درجة الاستحقاق)
    effective = None
    if is_round1_passed:
        effective = grade_record.round1_final_grade
    elif grade_record.round2_final_grade is not None:
        effective = grade_record.round2_final_grade
    elif grade_record.round1_final_grade is not None:
        effective = grade_record.round1_final_grade
    elif grade_record.coursework_total is not None:
        effective = grade_record.coursework_total

    grade_record.grade_before_decision = effective

    # إذا كانت درجات القرار مطبقة
    if grade_record.decision_applied and grade_record.decision_applied > 0:
        grade_record.is_decision_used = True
        effective = (effective or 0) + grade_record.decision_applied
    else:
        grade_record.is_decision_used = False

    grade_record.effective_final_grade = effective
    if effective is not None:
        grade_record.is_passed = (round(effective) >= 50)
        app, sym = get_iraqi_appreciation(effective)
        grade_record.appreciation = app
        grade_record.appreciation_symbol = sym

    if save:
        if using:
            grade_record.save(using=using)
        else:
            grade_record.save()
            
    return grade_record

def apply_iraqi_decision_marks(enrollment, max_allowed_marks=5, committee_name="اللجنة الامتحانية", using=None):
    """
    تطبيق خوارزمية القرار الوزاري العراقي (5 درجات):
    - فحص المواد التي رسب فيها الطالب بالدور الأول أو الثاني وبحاجة إلى درجات بسيطة (45-49) للوصول إلى 50.
    - ترتيب المواد بحسب الأقل احتياجاً للدرجات لإنقاذ أكبر عدد ممكن من المواد أو ترحيل الطالب للنجاح.
    """
    db = using or 'default'
    grades = list(enrollment.grades.using(db).filter(subject__stage=enrollment.stage).all())
    
    # حساب أولي لجميع الدرجات
    for g in grades:
        calculate_grade_record(g, save=True, using=db)

    # فحص المواد الراسبة
    failing_grades = []
    for g in grades:
        score = g.grade_before_decision or 0
        if score < 50:
            deficit = 50 - round(score)
            if 0 < deficit <= max_allowed_marks:
                failing_grades.append((deficit, g))

    # ترتيب المواد تصاعدياً حسب الاحتياج
    failing_grades.sort(key=lambda x: x[0])

    available_marks = max_allowed_marks
    used_marks = 0

    for deficit, g in failing_grades:
        if deficit <= available_marks:
            before_score = g.grade_before_decision or 0
            g.decision_applied = float(deficit)
            g.is_decision_used = True
            g.decision_round = 2 if g.round2_final_grade is not None else 1
            g.effective_final_grade = 50.0
            g.is_passed = True
            app, sym = get_iraqi_appreciation(50.0)
            g.appreciation = app
            g.appreciation_symbol = sym
            g.notes = f"قرار ({deficit} درجات)"
            g.save(using=db)

            # توثيق في سجل القرار
            DecisionLog.objects.using(db).create(
                enrollment=enrollment,
                grade_record=g,
                marks_granted=deficit,
                grade_before=before_score,
                grade_after=50.0,
                round_number=g.decision_round or 1,
                reason="تغيير الحالة من رسوب إلى نجاح وفق الضوابط الوزارية",
                granted_by=committee_name
            )

            available_marks -= deficit
            used_marks += deficit

    enrollment.decision_marks_used = used_marks
    enrollment.remaining_decision_marks = available_marks
    enrollment.save(using=db)

    # إعادة حساب المعدل والنتيجة الكلية
    recalculate_enrollment_results(enrollment, using=db)
    return used_marks

def recalculate_enrollment_results(enrollment, using=None):
    """
    حساب المعدل الموزون والتقدير والنتيجة النهائية للطالب:
    المعدل = مجموع (الدرجة × الوحدات) / مجموع الوحدات
    """
    db = using or 'default'
    grades = enrollment.grades.using(db).filter(subject__stage=enrollment.stage).select_related('subject').all()
    
    total_units = 0
    total_raw = 0.0
    total_points = 0.0
    failed_count = 0
    has_round2 = False
    has_decision = False

    for g in grades:
        units = g.subject.units or 1
        score = g.effective_final_grade or 0.0
        
        total_units += units
        total_raw += score
        total_points += (score * units)

        if not g.is_passed:
            failed_count += 1

        if g.round2_final_grade is not None:
            has_round2 = True

        if g.is_decision_used:
            has_decision = True

    enrollment.total_units = total_units
    enrollment.total_raw_score = round(total_raw, 2)
    enrollment.total_weighted_points = round(total_points, 3)
    
    if total_units > 0:
        enrollment.calculated_average = round(total_points / total_units, 3)
    else:
        enrollment.calculated_average = 0.0

    # التقدير العام للطالب
    app, _ = get_iraqi_appreciation(enrollment.calculated_average)
    enrollment.appreciation = app

    # تحديد النتيجة النهائية الرسمية حسب النظام الدراسي للمرحلة
    system_type = 'SEMESTER'
    try:
        if enrollment.stage:
            system_type = enrollment.stage.effective_system_type
    except Exception:
        system_type = 'SEMESTER'

    if system_type == 'BOLOGNA':
        if failed_count == 0:
            if has_decision:
                enrollment.final_result = StudentEnrollment.RESULT_PASSED_R1_DECISION
                enrollment.remarks = "ناجح بالمعالجة (مسار بولونيا)"
            else:
                enrollment.final_result = StudentEnrollment.RESULT_PASSED_R1
                enrollment.remarks = "ناجح (مسار بولونيا)"
        elif failed_count <= 2:
            enrollment.final_result = StudentEnrollment.RESULT_CARRYING
            enrollment.remarks = f"عبور / تحميل ({failed_count} مواد)"
        else:
            enrollment.final_result = StudentEnrollment.RESULT_FAILED
            enrollment.remarks = f"راسب في ({failed_count} مواد)"
    elif system_type == 'COURSES':
        if failed_count == 0:
            if has_decision:
                enrollment.final_result = StudentEnrollment.RESULT_PASSED_R1_DECISION
                enrollment.remarks = "منجز بقرار (نظام المقررات)"
            else:
                enrollment.final_result = StudentEnrollment.RESULT_PASSED_R1
                enrollment.remarks = "منجز لجميع المقررات"
        else:
            enrollment.final_result = StudentEnrollment.RESULT_CARRYING
            enrollment.remarks = f"إعادة مقرر ({failed_count} مقررات)"
    else:
        # النظام السنوي والنظام الفصلي
        if failed_count == 0:
            if has_round2:
                if has_decision:
                    enrollment.final_result = StudentEnrollment.RESULT_PASSED_R2_DECISION
                    enrollment.remarks = "ناجح دور ثاني بقرار"
                else:
                    enrollment.final_result = StudentEnrollment.RESULT_PASSED_R2
                    enrollment.remarks = "ناجح دور ثاني"
            else:
                if has_decision:
                    enrollment.final_result = StudentEnrollment.RESULT_PASSED_R1_DECISION
                    enrollment.remarks = "ناجح دور اول بقرار"
                else:
                    enrollment.final_result = StudentEnrollment.RESULT_PASSED_R1
                    enrollment.remarks = "ناجح دور اول"
        elif failed_count <= 2:
            enrollment.final_result = StudentEnrollment.RESULT_CARRYING
            enrollment.remarks = f"ناجح بالعبور / تحميل ({failed_count} مواد)"
        else:
            enrollment.final_result = StudentEnrollment.RESULT_FAILED
            enrollment.remarks = f"راسب في ({failed_count} مواد)"

    enrollment.save(using=db)
    return enrollment

def update_stage_rankings(stage, academic_year, semester=None, using=None):
    """
    تحديث الترتيب الأكاديمي لجميع طلاب المرحلة:
    ترتيب تنازلي بحسب المعدل التراكمي
    """
    db = using or 'default'
    qs = StudentEnrollment.objects.using(db).filter(
        stage=stage,
        academic_year=academic_year
    )
    if semester:
        qs = qs.filter(semester=semester)

    # ترتيب الطلاب الناجحين أولاً ثم البقية
    enrollments = list(qs.order_by('-calculated_average'))
    
    rank = 1
    for enr in enrollments:
        if enr.final_result in [
            StudentEnrollment.RESULT_PASSED_R1,
            StudentEnrollment.RESULT_PASSED_R2,
            StudentEnrollment.RESULT_PASSED_R1_DECISION,
            StudentEnrollment.RESULT_PASSED_R2_DECISION
        ]:
            enr.stage_rank = rank
            rank += 1
        else:
            enr.stage_rank = None
        enr.save(using=db)

def compute_subject_pass_statistics(stage, academic_year, semester=None, using=None):
    """
    حساب إحصائيات نسب النجاح في المواد (قبل القرار وبعد القرار):
    - الممتحنون: ذكور، إناث، مجموع
    - الناجحون: ذكور، إناث، مجموع
    - الراسبون: ذكور، إناث، مجموع
    - نسبة النجاح %
    مطابقة تماماً للتقرير الرابع المرفق!
    """
    db = using or 'default'
    subjects = stage.subjects.using(db).all()
    if semester:
        subjects = subjects.filter(semester=semester)

    # 1. إحصائيات الدفعة والمرحلة الشاملة (Cohort Overview)
    enrollments_qs = StudentEnrollment.objects.using(db).filter(
        stage=stage,
        academic_year=academic_year
    ).select_related('student')
    
    if semester:
        enrollments_qs = enrollments_qs.filter(semester=semester)

    total_students = enrollments_qs.count()
    male_count = enrollments_qs.filter(student__gender='M').count()
    female_count = enrollments_qs.filter(student__gender='F').count()
    male_pct = round((male_count / total_students * 100), 1) if total_students > 0 else 0.0
    female_pct = round((female_count / total_students * 100), 1) if total_students > 0 else 0.0

    # فحص نتائج الطلبة بالدور الأول والدور الثاني
    r1_pass_count = 0
    r2_pass_count = 0
    decision_beneficiaries = 0
    carrying_count = 0
    failed_count = 0

    for enr in enrollments_qs:
        res = enr.final_result
        if res in ['PASSED_R1', 'PASSED_R1_DECISION']:
            r1_pass_count += 1
        elif res in ['PASSED_R2', 'PASSED_R2_DECISION']:
            r2_pass_count += 1
        elif res == 'CARRYING':
            carrying_count += 1
        else:
            failed_count += 1

        if enr.decision_marks_used > 0:
            decision_beneficiaries += 1

    r1_pass_rate = round((r1_pass_count / total_students * 100), 2) if total_students > 0 else 0.0
    
    # الطلبة الذين دخلوا الدور الثاني (الذين لم ينجحوا في الدور الأول)
    r2_eligible_count = total_students - r1_pass_count
    r2_pass_rate = round((r2_pass_count / r2_eligible_count * 100), 2) if r2_eligible_count > 0 else 0.0

    total_passed = r1_pass_count + r2_pass_count + carrying_count
    cumulative_pass_rate = round((total_passed / total_students * 100), 2) if total_students > 0 else 0.0

    cohort_summary = {
        'total_students': total_students,
        'male_count': male_count,
        'female_count': female_count,
        'male_percentage': male_pct,
        'female_percentage': female_pct,
        'r1_pass_count': r1_pass_count,
        'r1_pass_rate': r1_pass_rate,
        'r2_eligible_count': r2_eligible_count,
        'r2_pass_count': r2_pass_count,
        'r2_pass_rate': r2_pass_rate,
        'carrying_count': carrying_count,
        'failed_count': failed_count,
        'total_passed': total_passed,
        'cumulative_pass_rate': cumulative_pass_rate,
        'decision_beneficiaries': decision_beneficiaries,
    }

    # 2. إحصائيات تفصيلية لكل مادة دراسية
    stats_before = []
    stats_after = []

    for subj in subjects:
        records = GradeRecord.objects.using(db).filter(
            subject=subj,
            enrollment__academic_year=academic_year,
            enrollment__stage=stage
        ).select_related('enrollment__student')

        if semester:
            records = records.filter(enrollment__semester=semester)

        total_m_exam = 0
        total_f_exam = 0
        pass_m_before = 0
        pass_f_before = 0
        pass_m_after = 0
        pass_f_after = 0
        r1_pass_m = 0
        r1_pass_f = 0
        r2_pass_m = 0
        r2_pass_f = 0
        decision_applied_count = 0

        for r in records:
            student = r.enrollment.student
            is_male = (student.gender == 'M')
            
            # فحص خوض الامتحان
            score_before = r.grade_before_decision
            if score_before is not None:
                if is_male:
                    total_m_exam += 1
                else:
                    total_f_exam += 1

                # نجاح قبل القرار
                if round(score_before) >= 50:
                    if is_male:
                        pass_m_before += 1
                    else:
                        pass_f_before += 1

            # دور أول
            if r.round1_final_grade is not None and round(r.round1_final_grade) >= 50:
                if is_male: r1_pass_m += 1
                else: r1_pass_f += 1

            # دور ثاني
            if r.round2_final_grade is not None and round(r.round2_final_grade) >= 50:
                if is_male: r2_pass_m += 1
                else: r2_pass_f += 1

            # قرار
            if r.is_decision_used and r.decision_applied:
                decision_applied_count += 1

            # نجاح بعد القرار
            score_after = r.effective_final_grade
            if score_after is not None and round(score_after) >= 50:
                if is_male:
                    pass_m_after += 1
                else:
                    pass_f_after += 1

        total_exam = total_m_exam + total_f_exam
        
        # قبل القرار
        pass_total_before = pass_m_before + pass_f_before
        fail_total_before = total_exam - pass_total_before
        fail_m_before = total_m_exam - pass_m_before
        fail_f_before = total_f_exam - pass_f_before
        rate_before = round((pass_total_before / total_exam * 100), 2) if total_exam > 0 else 0.0

        stats_before.append({
            'subject_name': subj.name,
            'units': subj.units,
            'exam_m': total_m_exam,
            'exam_f': total_f_exam,
            'exam_total': total_exam,
            'pass_m': pass_m_before,
            'pass_f': pass_f_before,
            'pass_total': pass_total_before,
            'fail_m': fail_m_before,
            'fail_f': fail_f_before,
            'fail_total': fail_total_before,
            'pass_rate': rate_before,
        })

        # بعد القرار
        pass_total_after = pass_m_after + pass_f_after
        fail_total_after = total_exam - pass_total_after
        fail_m_after = total_m_exam - pass_m_after
        fail_f_after = total_f_exam - pass_f_after
        rate_after = round((pass_total_after / total_exam * 100), 2) if total_exam > 0 else 0.0

        r1_pass_total = r1_pass_m + r1_pass_f
        r2_pass_total = r2_pass_m + r2_pass_f
        r1_rate = round((r1_pass_total / total_exam * 100), 1) if total_exam > 0 else 0.0
        r2_rate = round((r2_pass_total / total_exam * 100), 1) if total_exam > 0 else 0.0

        stats_after.append({
            'subject_name': subj.name,
            'units': subj.units,
            'exam_m': total_m_exam,
            'exam_f': total_f_exam,
            'exam_total': total_exam,
            'r1_pass_total': r1_pass_total,
            'r1_rate': r1_rate,
            'r2_pass_total': r2_pass_total,
            'r2_rate': r2_rate,
            'decision_count': decision_applied_count,
            'pass_m': pass_m_after,
            'pass_f': pass_f_after,
            'pass_total': pass_total_after,
            'fail_m': fail_m_after,
            'fail_f': fail_f_after,
            'fail_total': fail_total_after,
            'pass_rate': rate_after,
        })

    return {
        'cohort_summary': cohort_summary,
        'before_decision': stats_before,
        'after_decision': stats_after,
    }
