from django.test import TestCase, RequestFactory
from django.contrib.auth import get_user_model
from core.models import College, PlatformUser
from core.middleware import TenantSecurityMiddleware
from core.tenant_context import get_current_tenant_db, set_current_tenant_db, clear_current_tenant_db

class TenantIsolationTestCase(TestCase):
    """اختبارات العزل الصارم بين الكليات ومنع الوصول المتبادل"""
    databases = {'default'}

    def setUp(self):
        self.factory = RequestFactory()
        self.middleware = TenantSecurityMiddleware(lambda req: None)

        # الكلية الأولى
        self.college_a = College.objects.create(
            name="كلية المنصور الجامعة",
            code="almansour",
            db_name="college_almansour_test",
            db_engine="sqlite"
        )
        self.admin_a = PlatformUser.objects.create_user(
            username="admin_a",
            password="passwordA123",
            role=PlatformUser.ROLE_COLLEGE_ADMIN,
            college=self.college_a
        )

        # الكلية الثانية
        self.college_b = College.objects.create(
            name="كلية الرافدين الجامعة",
            code="alrafidain",
            db_name="college_alrafidain_test",
            db_engine="sqlite"
        )
        self.admin_b = PlatformUser.objects.create_user(
            username="admin_b",
            password="passwordB123",
            role=PlatformUser.ROLE_COLLEGE_ADMIN,
            college=self.college_b
        )

    def tearDown(self):
        from django.conf import settings
        from django.db import connections
        clear_current_tenant_db()
        for c in [self.college_a, self.college_b]:
            alias = c.connection_alias
            if alias in connections.databases:
                del connections.databases[alias]
            if alias in settings.DATABASES:
                del settings.DATABASES[alias]

    def test_tenant_context_set_from_authenticated_user_only(self):
        """التحقق من أن النظام يحدد قاعدة البيانات حصراً من حساب المستخدم الموثق"""
        # محاولة طلب مع محاولة تلاعب بمعرف كلية أخرى في الرابط
        request = self.factory.get('/college/?college_id=' + str(self.college_b.id))
        request.user = self.admin_a

        self.middleware.process_request(request)

        # يجب أن يكون الاتصال موجهاً حصراً إلى قاعدة الكلية A وليس B
        self.assertEqual(get_current_tenant_db(), self.college_a.connection_alias)
        self.assertNotEqual(get_current_tenant_db(), self.college_b.connection_alias)
        self.assertEqual(request.current_college, self.college_a)

    def test_inactive_college_admin_blocked(self):
        """التحقق من حظر تسجيل الدخول لأي كلية يتم تعطيلها من مدير النظام"""
        self.college_b.is_active = False
        self.college_b.save()

        request = self.factory.get('/college/')
        request.user = self.admin_b

        from django.contrib.sessions.middleware import SessionMiddleware
        from django.contrib.messages.middleware import MessageMiddleware
        SessionMiddleware(lambda req: None).process_request(request)
        MessageMiddleware(lambda req: None).process_request(request)

        response = self.middleware.process_request(request)
        # يجب إعادة توجيهه لصفحة الدخول
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/login/')

    def test_thread_local_cleanup_on_response(self):
        """التحقق من تفريغ سياق العزل بعد انتهاء الطلب لمنع تسريب الخيوط البرمجية"""
        request = self.factory.get('/college/')
        request.user = self.admin_a
        self.middleware.process_request(request)
        self.assertEqual(get_current_tenant_db(), self.college_a.connection_alias)

        from django.http import HttpResponse
        response = HttpResponse("OK")
        self.middleware.process_response(request, response)

        # التأكد من مسح السياق
        self.assertIsNone(get_current_tenant_db())
