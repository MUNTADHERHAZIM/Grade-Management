from django.core.management.base import BaseCommand
from core.models import College, PlatformUser, SystemSetting
from core.tenant_manager import provision_college_database, register_college_connection
from core.tenant_context import set_current_tenant_db, clear_current_tenant_db
from academic.models import (
    CollegeProfile, AcademicYear, StudyType, Department, Program, Stage, Semester,
    Subject, Student, StudentEnrollment, GradeRecord
)
from academic.services.grading_engine import (
    calculate_grade_record, recalculate_enrollment_results,
    update_stage_rankings, apply_iraqi_decision_marks
)

class Command(BaseCommand):
    help = "بذر البيانات الأولية للمنصة المركزية وكلية الكنوز الجامعة الأهلية"

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("بدء بذر البيانات للمنصة المركزية..."))

        # 1. إعدادات المنصة
        setting = SystemSetting.get_settings()
        setting.platform_name = "المنصة الأكاديمية المركزية لإدارة درجات الكليات"
        setting.ministry_name = "جمهورية العراق · وزارة التعليم العالي والبحث العلمي"
        setting.save()

        # 2. إنشاء حساب مدير النظام المركزي (Super Admin)
        admin_user, created = PlatformUser.objects.get_or_create(username="admin")
        if created:
            admin_user.set_password("admin123")
            admin_user.role = PlatformUser.ROLE_SUPER_ADMIN
            admin_user.is_staff = True
            admin_user.is_superuser = True
            admin_user.full_name = "مدير النظام المركزي"
            admin_user.save()
            self.stdout.write(self.style.SUCCESS("تم إنشاء حساب مدير النظام المركزي: admin / admin123"))

        # 3. إنشاء وتجهيز كلية الكنوز الجامعة الأهلية
        college, c_created = College.objects.get_or_create(
            code="kunooz",
            defaults={
                'name': "كلية الكنوز الجامعة الاهلية",
                'db_name': "college_kunooz_db",
                'db_engine': "postgresql",
                'db_user': "postgres",
                'db_password': "",
                'db_host': "localhost",
                'db_port': "5432",
                'university_name': "وزارة التعليم العالي والبحث العلمي",
                'is_active': True,
            }
        )

        college.db_engine = "postgresql"
        college.db_name = "college_kunooz_db"
        college.save()

        success, msg = provision_college_database(college)
        self.stdout.write(self.style.SUCCESS(f"حالة تجهيز قاعدة بيانات الكلية PostgreSQL: {msg}"))

        # 4. إنشاء حساب مدير كلية الكنوز
        college_admin, ca_created = PlatformUser.objects.get_or_create(username="kunooz_admin")
        if ca_created:
            college_admin.set_password("kunooz123")
            college_admin.role = PlatformUser.ROLE_COLLEGE_ADMIN
            college_admin.college = college
            college_admin.full_name = "مدير كلية الكنوز"
            college_admin.save()
            self.stdout.write(self.style.SUCCESS("تم إنشاء حساب مدير كلية الكنوز: kunooz_admin / kunooz123"))

        # 5. ملء البيانات الأكاديمية داخل قاعدة بيانات كلية الكنوز المعزولة
        alias = register_college_connection(college)
        set_current_tenant_db(alias)

        try:
            # ملف الكلية والهوية الرسمية
            profile = CollegeProfile.get_profile(using=alias)
            profile.college_name = "كلية الكنوز الجامعة الاهلية"
            profile.university_name = "وزارة التعليم العالي والبحث العلمي"
            profile.dean_name = "العميد"
            profile.vice_dean_name = "معاون العميد"
            profile.deputy_exam_committee_head = "معاون رئيس اللجنة المركزية"
            profile.exam_committee_head = "رئيس اللجنة الامتحانية"
            profile.exam_committee_member1 = "عضو 1"
            profile.exam_committee_member2 = "عضو 2"
            profile.save(using=alias)

            # نوع الدراسة
            morning_study, _ = StudyType.objects.using(alias).get_or_create(code="MORNING", defaults={'name': "الصباحية"})
            evening_study, _ = StudyType.objects.using(alias).get_or_create(code="EVENING", defaults={'name': "المسائية"})

            # العام الدراسي 2021-2022
            year, _ = AcademicYear.objects.using(alias).get_or_create(name="2021-2022", defaults={'is_current': True})

            # قسم إدارة الأعمال
            dept, _ = Department.objects.using(alias).get_or_create(
                code="BA",
                defaults={'name': "إدارة الاعمال", 'head_of_department': "رئيس القسم"}
            )

            # البرنامج: بكالوريوس إدارة الأعمال (فصلي / كورسات)
            program, _ = Program.objects.using(alias).get_or_create(
                department=dept,
                name="بكالوريوس إدارة الاعمال",
                defaults={'system_type': Program.SYSTEM_SEMESTER, 'total_stages': 4}
            )

            # المرحلة الثانية
            stage, _ = Stage.objects.using(alias).get_or_create(
                program=program,
                stage_number=2,
                defaults={'name': "المرحلة : الثانية"}
            )

            # الكورس الثاني
            sem2, _ = Semester.objects.using(alias).get_or_create(
                stage=stage,
                term_type=Semester.TERM_SECOND,
                defaults={'name': "الكورس الثاني"}
            )

            # المواد الدراسية والوحدات (المطابقة لنموذج الماستر شيت في الصورة 2)
            subjects_data = [
                ("السلوك التنظيمي", "BA201", 3, 1),
                ("بحوث تسويق", "BA202", 2, 2),
                ("إدارة رأس المال الفكري", "BA203", 2, 3),
                ("المحاسبة المتوسطة (2)", "BA204", 2, 4),
                ("التجارة الإلكترونية", "BA205", 2, 5),
                ("إدارة الإمدادات", "BA206", 2, 6),
                ("اللغة الإنكليزية", "BA207", 2, 7),
                ("تطبيقات الحاسوب", "BA208", 2, 8),
            ]

            subjects_map = {}
            for s_name, s_code, s_units, s_order in subjects_data:
                subj, _ = Subject.objects.using(alias).get_or_create(
                    stage=stage,
                    semester=sem2,
                    name=s_name,
                    defaults={'code': s_code, 'units': s_units, 'order_index': s_order}
                )
                subjects_map[s_name] = subj

            # الطلاب والدرجات (البيانات الفعلية من صورة الماستر شيت المرفقة!)
            students_samples = [
                {
                    'id': "2021031", 'name': "محمد باقر هاني طه جايد", 'gender': 'M',
                    'grades': {
                        "السلوك التنظيمي": (53, None),
                        "بحوث تسويق": (72, None),
                        "إدارة رأس المال الفكري": (70, None),
                        "المحاسبة المتوسطة (2)": (52, None),
                        "التجارة الإلكترونية": (65, None),
                        "إدارة الإمدادات": (73, None),
                        "اللغة الإنكليزية": (66, None),
                        "تطبيقات الحاسوب": (90, None),
                    }
                },
                {
                    'id': "2021032", 'name': "محمد عبد الاله يوسف عبود", 'gender': 'M',
                    'grades': {
                        "السلوك التنظيمي": (54, None),
                        "بحوث تسويق": (71, None),
                        "إدارة رأس المال الفكري": (70, None),
                        "المحاسبة المتوسطة (2)": (56, None),
                        "التجارة الإلكترونية": (65, None),
                        "إدارة الإمدادات": (81, None),
                        "اللغة الإنكليزية": (61, None),
                        "تطبيقات الحاسوب": (88, None),
                    }
                },
                {
                    'id': "2021033", 'name': "محمد عبد الرحمن حسن زمام", 'gender': 'M',
                    'grades': {
                        "السلوك التنظيمي": (50, None),
                        "بحوث تسويق": (71, None),
                        "إدارة رأس المال الفكري": (62, None),
                        "المحاسبة المتوسطة (2)": (55, None),
                        "التجارة الإلكترونية": (52, None),
                        "إدارة الإمدادات": (72, None),
                        "اللغة الإنكليزية": (61, None),
                        "تطبيقات الحاسوب": (76, None),
                    }
                },
                {
                    'id': "2021034", 'name': "مرتضى مصطفى محمد باقر حسين", 'gender': 'M',
                    # حالة القرار الموثقة في الشيت: 44 ثم 49 ثم قرار 50!
                    'grades': {
                        "السلوك التنظيمي": (50, None),
                        "بحوث تسويق": (78, None),
                        "إدارة رأس المال الفكري": (84, None),
                        "المحاسبة المتوسطة (2)": (44, 49), # دور ثاني 49 ويحتاج 1 درجة قرار ليصبح 50!
                        "التجارة الإلكترونية": (66, None),
                        "إدارة الإمدادات": (79, None),
                        "اللغة الإنكليزية": (67, None),
                        "تطبيقات الحاسوب": (78, None),
                    }
                },
                {
                    'id': "2021035", 'name': "ملاك رياح سلمان نعمه", 'gender': 'F',
                    'grades': {
                        "السلوك التنظيمي": (64, None),
                        "بحوث تسويق": (73, None),
                        "إدارة رأس المال الفكري": (70, None),
                        "المحاسبة المتوسطة (2)": (56, None),
                        "التجارة الإلكترونية": (59, None),
                        "إدارة الإمدادات": (62, None),
                        "اللغة الإنكليزية": (67, None),
                        "تطبيقات الحاسوب": (72, None),
                    }
                },
                {
                    'id': "2021036", 'name': "منار ماهر محمود صالح", 'gender': 'F',
                    'grades': {
                        "السلوك التنظيمي": (73, None),
                        "بحوث تسويق": (88, None),
                        "إدارة رأس المال الفكري": (76, None),
                        "المحاسبة المتوسطة (2)": (68, None),
                        "التجارة الإلكترونية": (72, None),
                        "إدارة الإمدادات": (73, None),
                        "اللغة الإنكليزية": (69, None),
                        "تطبيقات الحاسوب": (82, None),
                    }
                },
                {
                    'id': "2021037", 'name': "مناف طالب زامل عطوان", 'gender': 'M',
                    'grades': {
                        "السلوك التنظيمي": (70, None),
                        "بحوث تسويق": (88, None),
                        "إدارة رأس المال الفكري": (77, None),
                        "المحاسبة المتوسطة (2)": (67, None),
                        "التجارة الإلكترونية": (70, None),
                        "إدارة الإمدادات": (74, None),
                        "اللغة الإنكليزية": (82, None),
                        "تطبيقات الحاسوب": (80, None),
                    }
                },
                {
                    'id': "2021038", 'name': "ميس محمد زيون دهش", 'gender': 'F',
                    'grades': {
                        "السلوك التنظيمي": (75, None),
                        "بحوث تسويق": (89, None),
                        "إدارة رأس المال الفكري": (90, None),
                        "المحاسبة المتوسطة (2)": (67, None),
                        "التجارة الإلكترونية": (72, None),
                        "إدارة الإمدادات": (72, None),
                        "اللغة الإنكليزية": (75, None),
                        "تطبيقات الحاسوب": (84, None),
                    }
                },
                {
                    'id': "2021039", 'name': "نور رياض جاسم حميد", 'gender': 'F',
                    'grades': {
                        "السلوك التنظيمي": (59, None),
                        "بحوث تسويق": (91, None),
                        "إدارة رأس المال الفكري": (84, None),
                        "المحاسبة المتوسطة (2)": (56, None),
                        "التجارة الإلكترونية": (70, None),
                        "إدارة الإمدادات": (72, None),
                        "اللغة الإنكليزية": (76, None),
                        "تطبيقات الحاسوب": (78, None),
                    }
                },
            ]

            for s_data in students_samples:
                student, _ = Student.objects.using(alias).get_or_create(
                    student_id=s_data['id'],
                    defaults={
                        'full_name': s_data['name'],
                        'gender': s_data['gender'],
                        'department': dept,
                        'study_type': morning_study,
                        'current_stage': stage,
                        'status': Student.STATUS_ACTIVE
                    }
                )

                enrollment, _ = StudentEnrollment.objects.using(alias).get_or_create(
                    student=student,
                    academic_year=year,
                    stage=stage,
                    semester=sem2,
                    defaults={'study_type': morning_study}
                )

                for subj_name, (r1_val, r2_val) in s_data['grades'].items():
                    subj_obj = subjects_map[subj_name]
                    cw = round(r1_val * 0.4, 1) # سعي تقديري 40%
                    r1_exam = round(r1_val - cw, 1)
                    
                    g_rec, _ = GradeRecord.objects.using(alias).get_or_create(
                        enrollment=enrollment,
                        subject=subj_obj,
                        defaults={
                            'coursework_theory': cw,
                            'round1_theory': r1_exam,
                            'round2_theory': (r2_val - cw) if r2_val else None,
                        }
                    )
                    calculate_grade_record(g_rec, save=True, using=alias)

                # تطبيق القرار للطالب مرتضى
                if "مرتضى" in student.full_name:
                    apply_iraqi_decision_marks(enrollment, max_allowed_marks=5, using=alias)
                else:
                    recalculate_enrollment_results(enrollment, using=alias)

            # تحديث ترتيب الطلاب في المرحلة
            update_stage_rankings(stage, year, semester=sem2, using=alias)
            self.stdout.write(self.style.SUCCESS("تمت مطابقة وحفظ قيود درجات الطلاب والمعدلات بنجاح تام!"))

        finally:
            clear_current_tenant_db()

        self.stdout.write(self.style.SUCCESS("✅ اكتمال تهيئة وبذر البيانات للمنصة بنجاح."))
