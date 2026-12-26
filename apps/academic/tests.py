import io
import openpyxl
from django.test import TestCase
from academic.models import (
    Department, Stage, Subject, AcademicYear, Semester, Student, StudentEnrollment, GradeRecord, CollegeProfile
)
from academic.services.excel_service import generate_submaster_template, import_grades_from_excel

class SubmasterExcelTests(TestCase):
    def setUp(self):
        CollegeProfile.objects.create(
            college_name="كلية الكنوز الجامعة الأهلية",
            university_name="وزارة التعليم العالي"
        )
        self.year = AcademicYear.objects.create(name="2021-2022", is_current=True)
        self.dept = Department.objects.create(name="إدارة الأعمال", code="BA")
        from academic.models import Program
        self.program = Program.objects.create(department=self.dept, name="بكالوريوس إدارة الأعمال")
        self.stage = Stage.objects.create(name="المرحلة الثانية", program=self.program, stage_number=2)
        self.semester = Semester.objects.create(name="الكورس الأول", term_type=Semester.TERM_FIRST, stage=self.stage)
        self.subject = Subject.objects.create(
            name="السلوك التنظيمي",
            code="OB201",
            stage=self.stage,
            semester=self.semester,
            units=3,
            has_practical=True,
            max_coursework_theory=30.0,
            max_coursework_practical=10.0,
            max_final_theory=50.0,
            max_final_practical=10.0
        )
        from academic.models import StudyType
        self.study_type = StudyType.objects.create(name='MORNING')
        self.st1 = Student.objects.create(student_id="2021001", full_name="محمد باقر هاني طه جايد", department=self.dept, study_type=self.study_type)
        self.st2 = Student.objects.create(student_id="2021002", full_name="علي حسين علوان", department=self.dept, study_type=self.study_type)
        self.enr1 = StudentEnrollment.objects.create(student=self.st1, stage=self.stage, academic_year=self.year, study_type=self.study_type)
        self.enr2 = StudentEnrollment.objects.create(student=self.st2, stage=self.stage, academic_year=self.year, study_type=self.study_type)

    def test_generate_submaster_template_structure_and_protection(self):
        buf = generate_submaster_template(self.stage, subject=self.subject)
        wb = openpyxl.load_workbook(buf)
        ws = wb.active

        # Check that sheet is completely unlocked for smooth editing
        self.assertFalse(ws.protection.sheet)

        # Check official metadata header rows
        row1_text = str(ws['A1'].value)
        row3_text = str(ws['A3'].value)
        self.assertIn("كلية الكنوز", row1_text)
        self.assertIn("السلوك التنظيمي", row3_text)
        self.assertIn("عدد الوحدات: 3", row3_text)

        # Check table headers on row 6
        headers = [ws.cell(row=6, column=c).value for c in range(1, 11)]
        self.assertIn("الرقم الجامعي", headers)
        self.assertIn("اسم الطالب الرباعي واللقب", headers)

        # Check locked vs unlocked cells on row 7
        # Col 2 (ID) should be locked
        self.assertTrue(ws.cell(row=7, column=2).protection.locked)
        # Col 3 (Name) should be locked
        self.assertTrue(ws.cell(row=7, column=3).protection.locked)
        # Col 4 (Coursework Theory) should be UNLOCKED for teacher editing
        self.assertFalse(ws.cell(row=7, column=4).protection.locked)
        # Col 6 (Round 1 Theory) should be UNLOCKED
        self.assertFalse(ws.cell(row=7, column=6).protection.locked)

    def test_import_grades_from_excel_smart_detection(self):
        # Generate the template
        buf = generate_submaster_template(self.stage, subject=self.subject)
        wb = openpyxl.load_workbook(buf)
        ws = wb.active

        # Fill grades in row 7 (Student 1) with Hindi numerals and commas
        ws.cell(row=7, column=4, value="٣٥") # Coursework theory = 35
        ws.cell(row=7, column=5, value="٥")  # Coursework practical = 5
        ws.cell(row=7, column=6, value="٤٥,٥") # Round 1 theory = 45.5
        ws.cell(row=7, column=7, value="٠")  # Round 1 practical = 0

        # Fill grades in row 8 (Student 2) with English numerals
        ws.cell(row=8, column=4, value="25")
        ws.cell(row=8, column=5, value="0")
        ws.cell(row=8, column=6, value="20")
        ws.cell(row=8, column=7, value="0")

        save_buf = io.BytesIO()
        wb.save(save_buf)
        save_buf.seek(0)

        # Import into DB
        success_count, errors = import_grades_from_excel(save_buf, self.stage, self.subject, self.year)
        self.assertEqual(success_count, 2)
        self.assertEqual(len(errors), 0)

        # Verify Student 1 (محمد باقر - Row 8) grade record in DB
        g1 = GradeRecord.objects.get(enrollment=self.enr1, subject=self.subject)
        self.assertEqual(g1.coursework_theory, 25.0)
        self.assertEqual(g1.coursework_practical, 0.0)
        self.assertEqual(g1.round1_theory, 20.0)
        self.assertEqual(g1.coursework_total, 25.0)
        self.assertEqual(g1.effective_final_grade, 45.0)

        # Verify Student 2 (علي حسين - Row 7 with Arabic numerals) grade record in DB
        g2 = GradeRecord.objects.get(enrollment=self.enr2, subject=self.subject)
        self.assertEqual(g2.coursework_theory, 35.0)
        self.assertEqual(g2.coursework_practical, 5.0)
        self.assertEqual(g2.round1_theory, 45.5)
        self.assertEqual(g2.coursework_total, 40.0)
        self.assertEqual(g2.effective_final_grade, 85.5)

    def test_verify_security_password_unlock_and_lock(self):
        from core.models import PlatformUser
        user = PlatformUser.objects.create_user(username="test_admin", password="SecretPassword123")
        user.role = PlatformUser.ROLE_SUPER_ADMIN
        user.save()

        self.client.force_login(user)

        # 1. Invalid password
        res = self.client.post('/college/verify-security-password/', data={'password': 'WrongPassword'})
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.json()['success'])

        # 2. Valid password
        res = self.client.post('/college/verify-security-password/', data={'password': 'SecretPassword123'})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['success'])
        self.assertFalse(res.json()['locked'])
        self.assertTrue(self.client.session.get('grades_unlocked'))

        # 3. Lock action
        res = self.client.post('/college/verify-security-password/', data={'action': 'lock'})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['locked'])
        self.assertFalse(self.client.session.get('grades_unlocked'))
