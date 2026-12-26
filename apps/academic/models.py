from django.db import models
from django.utils.translation import gettext_lazy as _

class CollegeProfile(models.Model):
    """ملف هوية الكلية الرسمي المستخدم في كافة الشيتات والترويسات والطباعة"""
    college_name = models.CharField(_("اسم الكلية الرسمي"), max_length=255, default="كلية الكنوز الجامعة الاهلية")
    college_name_en = models.CharField(_("اسم الكلية بالإنجليزية"), max_length=255, blank=True, default="Al-Kunooz University College")
    university_name = models.CharField(_("الجامعة / الجهة التابعة"), max_length=255, default="وزارة التعليم العالي والبحث العلمي")
    study_title_format = models.CharField(_("تنسيق نوع الدراسة"), max_length=100, default="الدراسة: الصباحية")
    
    # الشعارات
    logo = models.ImageField(_("شعار الكلية"), upload_to='tenant_logos/', blank=True, null=True)
    ministry_logo = models.ImageField(_("شعار الوزارة"), upload_to='tenant_logos/', blank=True, null=True)
    
    # القيادات والتوقيعات الرسمية في الشيتات
    dean_name = models.CharField(_("اسم العميد"), max_length=150, default="العميد")
    vice_dean_name = models.CharField(_("معاون العميد للشؤون العلمية"), max_length=150, default="معاون العميد")
    deputy_exam_committee_head = models.CharField(_("معاون رئيس اللجنة المركزية"), max_length=150, default="معاون رئيس اللجنة المركزية")
    exam_committee_head = models.CharField(_("رئيس اللجنة الامتحانية المركزية"), max_length=150, default="رئيس اللجنة الامتحانية")
    exam_committee_member1 = models.CharField(_("عضو اللجنة الامتحانية 1"), max_length=150, default="عضو 1")
    exam_committee_member2 = models.CharField(_("عضو اللجنة الامتحانية 2"), max_length=150, default="عضو 2")
    exam_committee_member3 = models.CharField(_("عضو اللجنة الامتحانية 3"), max_length=150, blank=True, default="")
    exam_committee_member4 = models.CharField(_("عضو اللجنة الامتحانية 4"), max_length=150, blank=True, default="")
    exam_committee_member5 = models.CharField(_("عضو اللجنة الامتحانية 5"), max_length=150, blank=True, default="")
    exam_committee_member6 = models.CharField(_("عضو اللجنة الامتحانية 6"), max_length=150, blank=True, default="")
    exam_committee_members_extra = models.TextField(_("أعضاء اللجنة الامتحانية الإضافيون (كل اسم في سطر)"), blank=True, default="")

    def get_committee_members(self):
        """إرجاع قائمة بكافة أعضاء اللجنة الامتحانية الفعليين لعرضهم في الشيتات والتقارير"""
        members = []
        for m in [self.exam_committee_member1, self.exam_committee_member2, self.exam_committee_member3,
                  self.exam_committee_member4, self.exam_committee_member5, self.exam_committee_member6]:
            if m and m.strip():
                members.append(m.strip())
        if self.exam_committee_members_extra:
            for line in self.exam_committee_members_extra.splitlines():
                line = line.strip()
                if line and line not in members:
                    members.append(line)
        return members
    
    # الإعدادات الافتراضية
    default_decision_marks = models.PositiveIntegerField(_("رصيد درجات القرار الوزاري"), default=5)
    default_passing_grade = models.PositiveIntegerField(_("درجة النجاح الصغرى"), default=50)

    class Meta:
        verbose_name = _("هوية الكلية واللجنة الامتحانية")
        verbose_name_plural = _("هوية الكلية واللجنة الامتحانية")

    def __str__(self):
        return self.college_name

    @classmethod
    def get_profile(cls, using=None):
        from core.tenant_context import get_current_tenant_db
        db = using or get_current_tenant_db() or 'default'
        profile, _ = cls.objects.using(db).get_or_create(id=1)
        return profile


class AcademicYear(models.Model):
    name = models.CharField(_("العام الدراسي"), max_length=50, unique=True) # e.g. 2021-2022
    is_current = models.BooleanField(_("العام الحالي"), default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("العام الدراسي")
        verbose_name_plural = _("السنوات الدراسية")
        ordering = ['-name']

    def __str__(self):
        return self.name


class StudyType(models.Model):
    STUDY_CHOICES = (
        ('MORNING', _('صباحية')),
        ('EVENING', _('مسائية')),
    )
    code = models.CharField(_("الرمز"), max_length=20, choices=STUDY_CHOICES, unique=True)
    name = models.CharField(_("نوع الدراسة"), max_length=50)

    class Meta:
        verbose_name = _("نوع الدراسة")
        verbose_name_plural = _("أنواع الدراسات")

    def __str__(self):
        return self.name


class Department(models.Model):
    name = models.CharField(_("اسم القسم"), max_length=200) # e.g. إدارة الاعمال
    code = models.CharField(_("رمز القسم"), max_length=20, unique=True) # e.g. BA
    head_of_department = models.CharField(_("رئيس القسم"), max_length=150, default="رئيس القسم")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("القسم العلمي")
        verbose_name_plural = _("الأقسام العلمية")
        ordering = ['name']

    def __str__(self):
        return self.name


class Program(models.Model):
    SYSTEM_ANNUAL = 'ANNUAL'
    SYSTEM_SEMESTER = 'SEMESTER'
    SYSTEM_COURSES = 'COURSES'
    SYSTEM_BOLOGNA = 'BOLOGNA'

    SYSTEM_CHOICES = (
        (SYSTEM_ANNUAL, _('النظام السنوي')),
        (SYSTEM_SEMESTER, _('النظام الفصلي / الكورسات')),
        (SYSTEM_COURSES, _('نظام المقررات')),
        (SYSTEM_BOLOGNA, _('مسار بولونيا')),
    )

    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='programs', verbose_name=_("القسم"))
    name = models.CharField(_("اسم البرنامج الأكاديمي"), max_length=200)
    system_type = models.CharField(_("النظام الدراسي المعتمد"), max_length=20, choices=SYSTEM_CHOICES, default=SYSTEM_SEMESTER)
    total_stages = models.PositiveIntegerField(_("عدد المراحل الدراسية"), default=4)
    passing_grade = models.FloatField(_("درجة النجاح"), default=50.0)
    decision_marks_limit = models.PositiveIntegerField(_("حد درجات القرار المسموح"), default=5)

    class Meta:
        verbose_name = _("البرنامج الأكاديمي")
        verbose_name_plural = _("البرامج الأكاديمية")

    def __str__(self):
        return f"{self.name} ({self.get_system_type_display()})"


class Stage(models.Model):
    STAGE_NAMES = {
        1: _("المرحلة الأولى"),
        2: _("المرحلة الثانية"),
        3: _("المرحلة الثالثة"),
        4: _("المرحلة الرابعة"),
        5: _("المرحلة الخامسة"),
        6: _("المرحلة السادسة"),
    }

    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='stages', verbose_name=_("البرنامج"))
    stage_number = models.PositiveIntegerField(_("رقم المرحلة"), default=1)
    name = models.CharField(_("اسم المرحلة"), max_length=100)
    grading_system = models.CharField(
        _("النظام الدراسي للمرحلة (تجاوز اختياري)"),
        max_length=20,
        choices=Program.SYSTEM_CHOICES,
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _("المرحلة الدراسية")
        verbose_name_plural = _("المراحل الدراسية")
        unique_together = ('program', 'stage_number')
        ordering = ['stage_number']

    def __str__(self):
        return f"{self.program.department.name} - {self.name} ({self.program.name} · {self.effective_system_display})"

    @property
    def effective_system_type(self):
        if self.grading_system:
            return self.grading_system
        if hasattr(self, 'program') and self.program and self.program.system_type:
            return self.program.system_type
        return Program.SYSTEM_SEMESTER

    @property
    def effective_system_display(self):
        return dict(Program.SYSTEM_CHOICES).get(self.effective_system_type, self.effective_system_type)

    @property
    def department(self):
        if hasattr(self, 'program') and self.program:
            return self.program.department
        return None

    def save(self, *args, **kwargs):
        if not self.name:
            self.name = self.STAGE_NAMES.get(self.stage_number, f"المرحلة {self.stage_number}")
        super().save(*args, **kwargs)


class Semester(models.Model):
    TERM_FIRST = 'FIRST'
    TERM_SECOND = 'SECOND'
    TERM_ANNUAL = 'ANNUAL'

    TERM_CHOICES = (
        (TERM_FIRST, _('الكورس الأول')),
        (TERM_SECOND, _('الكورس الثاني')),
        (TERM_ANNUAL, _('سنوي')),
    )

    stage = models.ForeignKey(Stage, on_delete=models.CASCADE, related_name='semesters', verbose_name=_("المرحلة"))
    term_type = models.CharField(_("نوع الفصل/الكورس"), max_length=20, choices=TERM_CHOICES, default=TERM_FIRST)
    name = models.CharField(_("مسمى الفصل / الكورس"), max_length=100)

    class Meta:
        verbose_name = _("الفصل الدراسي / الكورس")
        verbose_name_plural = _("الفصول والكورسات")
        ordering = ['stage', 'term_type']

    def __str__(self):
        return f"{self.stage.name} - {self.name}"


class Subject(models.Model):
    stage = models.ForeignKey(Stage, on_delete=models.CASCADE, related_name='subjects', verbose_name=_("المرحلة"))
    semester = models.ForeignKey(Semester, on_delete=models.CASCADE, related_name='subjects', verbose_name=_("الكورس / الفصل"))
    name = models.CharField(_("اسم المادة الدراسية"), max_length=200)
    code = models.CharField(_("رمز المادة"), max_length=30, blank=True)
    units = models.PositiveIntegerField(_("عدد الوحدات"), default=2)
    has_practical = models.BooleanField(_("تتضمن جزء عملي"), default=False)
    
    # الدرجات العظمى
    max_coursework_theory = models.FloatField(_("عظمى السعي النظري"), default=40.0)
    max_coursework_practical = models.FloatField(_("عظمى السعي العملي"), default=0.0)
    max_final_theory = models.FloatField(_("عظمى النهائي النظري"), default=60.0)
    max_final_practical = models.FloatField(_("عظمى النهائي العملي"), default=0.0)
    
    order_index = models.PositiveIntegerField(_("ترتيب المادة في الشيت"), default=1)

    class Meta:
        verbose_name = _("المادة الدراسية")
        verbose_name_plural = _("المواد الدراسية")
        ordering = ['order_index', 'id']

    def __str__(self):
        return f"{self.name} ({self.units} وحدات)"

    @property
    def max_coursework_total(self):
        return self.max_coursework_theory + self.max_coursework_practical

    @property
    def max_final_total(self):
        return self.max_final_theory + self.max_final_practical


class Student(models.Model):
    GENDER_MALE = 'M'
    GENDER_FEMALE = 'F'
    GENDER_CHOICES = (
        (GENDER_MALE, _('ذكر')),
        (GENDER_FEMALE, _('أنثى')),
    )

    STATUS_ACTIVE = 'ACTIVE'
    STATUS_DEFERRED = 'DEFERRED'
    STATUS_SUSPENDED = 'SUSPENDED'
    STATUS_GRADUATED = 'GRADUATED'

    STATUS_CHOICES = (
        (STATUS_ACTIVE, _('مستمر')),
        (STATUS_DEFERRED, _('مؤجل')),
        (STATUS_SUSPENDED, _('مرقن قيده')),
        (STATUS_GRADUATED, _('متخرج')),
    )

    student_id = models.CharField(_("الرقم الجامعي / كود الطالب"), max_length=50, unique=True)
    full_name = models.CharField(_("اسم الطالب الرباعي واللقب"), max_length=255)
    gender = models.CharField(_("الجنس"), max_length=1, choices=GENDER_CHOICES, default=GENDER_MALE)
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='students', verbose_name=_("القسم"))
    study_type = models.ForeignKey(StudyType, on_delete=models.PROTECT, related_name='students', verbose_name=_("الدراسة"))
    current_stage = models.ForeignKey(Stage, on_delete=models.SET_NULL, null=True, related_name='current_students', verbose_name=_("المرحلة الحالية"))
    status = models.CharField(_("حالة القيد"), max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    notes = models.TextField(_("ملاحظات"), blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("طالب")
        verbose_name_plural = _("سجل الطلاب")
        ordering = ['full_name']

    def __str__(self):
        return f"{self.full_name} ({self.student_id})"


class StudentEnrollment(models.Model):
    """تسجيل الطالب في مرحلة دراسية وعام دراسي محدد وحساب النتيجة والمعدل والترتيب"""
    ATTEMPT_CHOICES = (
        ('NEW', _('مستجد')),
        ('REPEATER', _('معيد')),
    )

    RESULT_PASSED_R1 = 'PASSED_R1'
    RESULT_PASSED_R2 = 'PASSED_R2'
    RESULT_PASSED_R1_DECISION = 'PASSED_R1_DECISION'
    RESULT_PASSED_R2_DECISION = 'PASSED_R2_DECISION'
    RESULT_CARRYING = 'CARRYING'
    RESULT_FAILED = 'FAILED'
    RESULT_DEFERRED = 'DEFERRED'

    RESULT_CHOICES = (
        (RESULT_PASSED_R1, _('ناجح دور اول')),
        (RESULT_PASSED_R2, _('ناجح دور ثاني')),
        (RESULT_PASSED_R1_DECISION, _('ناجح دور اول بقرار')),
        (RESULT_PASSED_R2_DECISION, _('ناجح دور ثاني بقرار')),
        (RESULT_CARRYING, _('ناجح بالعبور / تحميل')),
        (RESULT_FAILED, _('راسب')),
        (RESULT_DEFERRED, _('مؤجل')),
    )

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='enrollments', verbose_name=_("الطالب"))
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name='enrollments', verbose_name=_("العام الدراسي"))
    stage = models.ForeignKey(Stage, on_delete=models.CASCADE, related_name='enrollments', verbose_name=_("المرحلة"))
    study_type = models.ForeignKey(StudyType, on_delete=models.CASCADE, verbose_name=_("الدراسة"))
    semester = models.ForeignKey(Semester, on_delete=models.SET_NULL, null=True, blank=True, verbose_name=_("الكورس / الفصل"))
    attempt = models.CharField(_("المحاولة"), max_length=20, choices=ATTEMPT_CHOICES, default='NEW')
    
    # النتائج والمعدلات المحسوبة
    total_units = models.FloatField(_("مجموع الوحدات"), default=0.0)
    total_raw_score = models.FloatField(_("مجموع الدرجات"), default=0.0)
    total_weighted_points = models.FloatField(_("مجموع النقاط الموزونة"), default=0.0)
    calculated_average = models.FloatField(_("المعدل"), default=0.0)
    appreciation = models.CharField(_("التقدير"), max_length=50, blank=True) # ممتاز، جيد جداً، جيد، متوسط، مقبول، راسب
    stage_rank = models.PositiveIntegerField(_("الترتيب على المرحلة"), null=True, blank=True)
    graduation_average = models.FloatField(_("معدل التخرج"), null=True, blank=True)
    graduation_appreciation = models.CharField(_("تقدير التخرج"), max_length=50, blank=True)
    graduation_rank = models.PositiveIntegerField(_("ترتيب التخرج"), null=True, blank=True)
    
    final_result = models.CharField(_("النتيجة النهائية"), max_length=30, choices=RESULT_CHOICES, default=RESULT_FAILED)
    remarks = models.CharField(_("الملاحظات الظاهرة بالشيت"), max_length=255, blank=True)
    
    # رصيد درجات القرار
    decision_marks_used = models.PositiveIntegerField(_("درجات القرار المستخدمة"), default=0)
    remaining_decision_marks = models.PositiveIntegerField(_("درجات القرار المتبقية"), default=5)

    # حجب الدرجات والنتائج (مالي، إداري، كتب، إلخ)
    is_withheld = models.BooleanField(_("حجب النتيجة والدرجات"), default=False)
    withheld_reason = models.CharField(_("سبب حجب النتيجة"), max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("قيد وتسجيل الطالب السنوي")
        verbose_name_plural = _("سجلات القيد والنتائج")
        unique_together = ('student', 'academic_year', 'stage', 'semester')
        ordering = ['student__full_name']

    def __str__(self):
        return f"{self.student.full_name} - {self.academic_year.name} - {self.stage.name}"


class GradeRecord(models.Model):
    """سجل الدرجات للمادة: السعي Submaster، الدور الأول، الدور الثاني، القرار، الدرجة النهائية"""
    enrollment = models.ForeignKey(StudentEnrollment, on_delete=models.CASCADE, related_name='grades', verbose_name=_("القيد"))
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='grades', verbose_name=_("المادة"))
    
    # 1. قائمة درجات السعي (Submaster)
    ATTENDANCE_PRESENT = 'PRESENT'
    ATTENDANCE_ABSENT = 'ABSENT'
    ATTENDANCE_CHOICES = (
        (ATTENDANCE_PRESENT, _('حاضر')),
        (ATTENDANCE_ABSENT, _('غائب')),
    )

    coursework_theory = models.FloatField(_("التقييم التكويني (40)"), null=True, blank=True)
    midterm_exam = models.FloatField(_("اختبار منتصف الفصل (10)"), null=True, blank=True)
    coursework_practical = models.FloatField(_("سعي عملي"), null=True, blank=True)
    coursework_total = models.FloatField(_("مجموع السعي"), null=True, blank=True)
    attendance_status = models.CharField(_("حالة الحضور"), max_length=15, choices=ATTENDANCE_CHOICES, default=ATTENDANCE_PRESENT)
    
    # 2. الدور الأول (Round 1)
    round1_theory = models.FloatField(_("امتحان دور أول نظري"), null=True, blank=True)
    round1_practical = models.FloatField(_("امتحان دور أول عملي"), null=True, blank=True)
    round1_exam_total = models.FloatField(_("مجموع امتحان الدور الأول"), null=True, blank=True)
    round1_final_grade = models.FloatField(_("الدرجة النهائية - الدور الأول"), null=True, blank=True) # السعي + الامتحان
    
    # 3. الدور الثاني (Round 2)
    round2_theory = models.FloatField(_("امتحان دور ثاني نظري"), null=True, blank=True)
    round2_practical = models.FloatField(_("امتحان دور ثاني عملي"), null=True, blank=True)
    round2_exam_total = models.FloatField(_("مجموع امتحان الدور الثاني"), null=True, blank=True)
    round2_final_grade = models.FloatField(_("الدرجة النهائية - الدور الثاني"), null=True, blank=True) # السعي + امتحان الدور الثاني
    
    # 4. درجات القرار (Decision Marks)
    # كما في الشيت المرفق: يوضع الحقل الأول للدرجة قبل القرار، والحقل الثاني درجة القرار، والثالث درجة الاستحقاق
    grade_before_decision = models.FloatField(_("الدرجة قبل القرار"), null=True, blank=True)
    decision_applied = models.FloatField(_("مقدار درجات القرار المضافة"), default=0.0)
    decision_round = models.PositiveSmallIntegerField(_("دور القرار (1 أو 2)"), null=True, blank=True)
    is_decision_used = models.BooleanField(_("تم استخدام درجات القرار في هذه المادة"), default=False)
    
    # 5. الدرجة النهائية المقررة والتقدير
    effective_final_grade = models.FloatField(_("الدرجة النهائية المقرة"), null=True, blank=True)
    appreciation = models.CharField(_("التقدير"), max_length=50, blank=True) # امتياز، جيد جداً، جيد، متوسط، مقبول، راسب
    appreciation_symbol = models.CharField(_("رمز التقدير"), max_length=10, blank=True) # أ، جـ جـ، جـ، م، ل، ر
    is_passed = models.BooleanField(_("حالة النجاح"), default=False)
    is_carried = models.BooleanField(_("مادة تحميل من سنة سابقة"), default=False)
    
    # ملاحظات
    notes = models.CharField(_("الملاحظات"), max_length=200, blank=True)

    class Meta:
        verbose_name = _("سجل درجات المادة")
        verbose_name_plural = _("سجلات درجات المواد")
        unique_together = ('enrollment', 'subject')
        ordering = ['subject__order_index']

    def __str__(self):
        return f"{self.enrollment.student.full_name} - {self.subject.name}: {self.effective_final_grade}"

    def compute_fields(self):
        """حساب الإجماليات والدرجات النهائية تلقائياً ومزامنة الحقول"""
        # مزامنة السعي إذا وُجد المجموع ولم يُحدد النظري
        if self.coursework_total is not None and self.coursework_theory is None and self.coursework_practical is None and self.midterm_exam is None:
            self.coursework_theory = self.coursework_total

        # حساب مجموع السعي
        if self.coursework_theory is not None or self.coursework_practical is not None or self.midterm_exam is not None:
            c_th = self.coursework_theory or 0.0
            c_pr = self.coursework_practical or 0.0
            c_mid = self.midterm_exam or 0.0
            self.coursework_total = round(c_th + c_pr + c_mid, 2)
        
        # مزامنة امتحان الدور الأول إذا وُجد المجموع ولم يُحدد النظري
        if self.round1_exam_total is not None and self.round1_theory is None and self.round1_practical is None:
            self.round1_theory = self.round1_exam_total

        # حساب نهائي الدور الأول
        if self.coursework_total is not None and (self.round1_theory is not None or self.round1_practical is not None):
            r1_th = self.round1_theory or 0.0
            r1_pr = self.round1_practical or 0.0
            self.round1_exam_total = round(r1_th + r1_pr, 2)
            self.round1_final_grade = round(self.coursework_total + self.round1_exam_total, 2)
        elif self.round1_final_grade is not None and self.coursework_total is not None:
            if self.round1_exam_total is None:
                self.round1_exam_total = round(self.round1_final_grade - self.coursework_total, 2)
            if self.round1_theory is None:
                self.round1_theory = self.round1_exam_total
        
        # مزامنة امتحان الدور الثاني إذا وُجد المجموع ولم يُحدد النظري
        if self.round2_exam_total is not None and self.round2_theory is None and self.round2_practical is None:
            self.round2_theory = self.round2_exam_total

        # حساب نهائي الدور الثاني
        if self.coursework_total is not None and (self.round2_theory is not None or self.round2_practical is not None):
            r2_th = self.round2_theory or 0.0
            r2_pr = self.round2_practical or 0.0
            self.round2_exam_total = round(r2_th + r2_pr, 2)
            self.round2_final_grade = round(self.coursework_total + self.round2_exam_total, 2)
        elif self.round2_final_grade is not None and self.coursework_total is not None:
            if self.round2_exam_total is None:
                self.round2_exam_total = round(self.round2_final_grade - self.coursework_total, 2)
            if self.round2_theory is None:
                self.round2_theory = self.round2_exam_total

        # تحديد الدرجة الفعالة
        grade = None
        if self.round2_final_grade is not None:
            grade = self.round2_final_grade
        elif self.round1_final_grade is not None:
            grade = self.round1_final_grade
        elif self.coursework_total is not None:
            grade = self.coursework_total

        self.grade_before_decision = grade

        if self.decision_applied and self.decision_applied > 0:
            self.is_decision_used = True
            grade = (grade or 0) + self.decision_applied
        else:
            self.is_decision_used = False

        self.effective_final_grade = grade

        # تحديد التقدير والرمز العراقي الرسمي
        if self.effective_final_grade is not None:
            val = round(self.effective_final_grade)
            self.is_passed = (val >= 50)
            if val >= 90:
                self.appreciation = "امتياز"
                self.appreciation_symbol = "أ"
            elif val >= 80:
                self.appreciation = "جيد جداً"
                self.appreciation_symbol = "جـ جـ"
            elif val >= 70:
                self.appreciation = "جيد"
                self.appreciation_symbol = "جـ"
            elif val >= 60:
                self.appreciation = "متوسط"
                self.appreciation_symbol = "م"
            elif val >= 50:
                self.appreciation = "مقبول"
                self.appreciation_symbol = "ل" # أو ق
            else:
                self.appreciation = "راسب"
                self.appreciation_symbol = "ر"

    @property
    def deficit_to_50(self):
        """عدد الدرجات المطلوبة للوصول إلى درجة النجاح (50)"""
        val = self.effective_final_grade if self.effective_final_grade is not None else (self.grade_before_decision or 0)
        return max(0, 50 - round(val))


class DecisionLog(models.Model):
    """سجل تدقيق وتوثيق تطبيق درجات القرار لمنع أي تلاعب"""
    enrollment = models.ForeignKey(StudentEnrollment, on_delete=models.CASCADE, related_name='decision_logs')
    grade_record = models.ForeignKey(GradeRecord, on_delete=models.CASCADE, related_name='decision_logs')
    marks_granted = models.PositiveIntegerField(_("عدد درجات القرار الممنوحة"))
    grade_before = models.FloatField(_("الدرجة قبل القرار"))
    grade_after = models.FloatField(_("الدرجة بعد القرار"))
    round_number = models.PositiveSmallIntegerField(_("الدور"))
    reason = models.CharField(_("سبب القرار"), max_length=255, default="تغيير الحالة من رسوب إلى نجاح وفق الضوابط الوزارية")
    granted_by = models.CharField(_("المسؤول / اللجنة"), max_length=150, default="اللجنة الامتحانية")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("سجل درجات القرار")
        verbose_name_plural = _("سجلات درجات القرار")

    def __str__(self):
        return f"قرار {self.marks_granted} درجات - {self.grade_record.subject.name} - {self.enrollment.student.full_name}"
