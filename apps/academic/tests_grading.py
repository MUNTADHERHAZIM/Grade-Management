from django.test import TestCase
from academic.models import (
    Department, Program, Stage, Semester, Subject, Student, StudentEnrollment, GradeRecord, StudyType, AcademicYear
)
from academic.services.grading_engine import (
    calculate_grade_record, apply_iraqi_decision_marks, recalculate_enrollment_results,
    get_iraqi_appreciation
)

class GradingEngineTestCase(TestCase):
    """اختبارات محرك الدرجات والقرار الوزاري وسلم التقديرات العراقي"""

    def setUp(self):
        self.year = AcademicYear.objects.create(name="2021-2022", is_current=True)
        self.study = StudyType.objects.create(code="MORNING", name="الصباحية")
        self.dept = Department.objects.create(name="إدارة الأعمال", code="BA")
        self.program = Program.objects.create(department=self.dept, name="بكالوريوس", system_type=Program.SYSTEM_SEMESTER)
        self.stage = Stage.objects.create(program=self.program, stage_number=2, name="المرحلة الثانية")
        self.semester = Semester.objects.create(stage=self.stage, term_type=Semester.TERM_SECOND, name="الكورس الثاني")
        
        self.subject1 = Subject.objects.create(stage=self.stage, semester=self.semester, name="المادة 1", units=3, order_index=1)
        self.subject2 = Subject.objects.create(stage=self.stage, semester=self.semester, name="المادة 2", units=2, order_index=2)

        self.student = Student.objects.create(
            student_id="1001",
            full_name="طالب تجريبي للاختبار",
            department=self.dept,
            study_type=self.study,
            current_stage=self.stage
        )

        self.enrollment = StudentEnrollment.objects.create(
            student=self.student,
            academic_year=self.year,
            stage=self.stage,
            study_type=self.study,
            semester=self.semester
        )

    def test_appreciation_scales(self):
        """التحقق من سلم التقديرات والرموز العراقية الرسمية"""
        self.assertEqual(get_iraqi_appreciation(95), ("امتياز", "أ"))
        self.assertEqual(get_iraqi_appreciation(85), ("جيد جداً", "جـ جـ"))
        self.assertEqual(get_iraqi_appreciation(75), ("جيد", "جـ"))
        self.assertEqual(get_iraqi_appreciation(65), ("متوسط", "م"))
        self.assertEqual(get_iraqi_appreciation(55), ("مقبول", "ل"))
        self.assertEqual(get_iraqi_appreciation(45), ("راسب", "ر"))

    def test_weighted_average_calculation(self):
        """التحقق من احتساب المعدل الموزون بالوحدات: مجموع (الدرجة × الوحدات) / مجموع الوحدات"""
        # مادة 1 (3 وحدات): درجة 80 -> نقاط = 240
        g1 = GradeRecord.objects.create(
            enrollment=self.enrollment, subject=self.subject1,
            coursework_theory=30, round1_theory=50
        )
        calculate_grade_record(g1)

        # مادة 2 (2 وحدة): درجة 60 -> نقاط = 120
        g2 = GradeRecord.objects.create(
            enrollment=self.enrollment, subject=self.subject2,
            coursework_theory=20, round1_theory=40
        )
        calculate_grade_record(g2)

        recalculate_enrollment_results(self.enrollment)

        # المجموع: (240 + 120) / 5 وحدات = 360 / 5 = 72.000 (جيد)
        self.assertEqual(self.enrollment.total_units, 5)
        self.assertEqual(self.enrollment.calculated_average, 72.0)
        self.assertEqual(self.enrollment.appreciation, "جيد")
        self.assertEqual(self.enrollment.final_result, StudentEnrollment.RESULT_PASSED_R1)

    def test_iraqi_decision_marks_application(self):
        """التحقق من تطبيق درجات القرار (5 درجات) لإنقاذ طالب من الرسوب (48 -> 50)"""
        # مادة 1: 48 (تحتاج درجتين)
        g1 = GradeRecord.objects.create(
            enrollment=self.enrollment, subject=self.subject1,
            coursework_theory=20, round1_theory=28 # مجموع 48
        )
        calculate_grade_record(g1)

        # مادة 2: 70 (ناجح)
        g2 = GradeRecord.objects.create(
            enrollment=self.enrollment, subject=self.subject2,
            coursework_theory=30, round1_theory=40 # مجموع 70
        )
        calculate_grade_record(g2)

        recalculate_enrollment_results(self.enrollment)
        self.assertFalse(g1.is_passed)

        # تطبيق القرار
        used = apply_iraqi_decision_marks(self.enrollment, max_allowed_marks=5)
        self.assertEqual(used, 2)

        g1.refresh_from_db()
        self.assertTrue(g1.is_passed)
        self.assertEqual(g1.effective_final_grade, 50.0)
        self.assertTrue(g1.is_decision_used)
        self.assertEqual(g1.decision_applied, 2.0)

        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.decision_marks_used, 2)
        self.assertEqual(self.enrollment.remaining_decision_marks, 3)
        self.assertIn("قرار", self.enrollment.remarks)
