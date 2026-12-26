from django.utils.deprecation import MiddlewareMixin
from django.shortcuts import redirect
from django.contrib import messages
from .tenant_context import set_current_tenant_db, clear_current_tenant_db
from .tenant_manager import register_college_connection

class TenantSecurityMiddleware(MiddlewareMixin):
    """
    وسيط الأمان والعزل التام:
    - يحدد قاعدة البيانات حصراً من حساب المستخدم الموثّق في الجلسة.
    - يمنع تماماً التلاعب بالروابط أو الاستعلام عن قاعدة كلية أخرى.
    - يضمن تفريغ سياق الخيط البرمجي (Thread-local) عند نهاية كل طلب.
    """

    def process_request(self, request):
        request.current_college = None
        request.tenant_db = None

        if hasattr(request, 'user') and request.user.is_authenticated:
            user = request.user
            
            # إذا كان مدير كلية
            if hasattr(user, 'role') and user.role == 'COLLEGE_ADMIN':
                if not user.college or not user.college.is_active:
                    from django.contrib.auth import logout
                    logout(request)
                    messages.error(request, "حساب الكلية غير مفعّل أو معطّل من قبل مدير النظام المركزي.")
                    return redirect('login')

                # تسجيل الاتصال وضبط العزل
                college = user.college
                alias = register_college_connection(college)
                set_current_tenant_db(alias)
                request.current_college = college
                request.tenant_db = alias

            # إذا كان مدير النظام المركزي
            elif hasattr(user, 'role') and user.role == 'SUPER_ADMIN':
                # يمكن لمدير النظام المركزي الانتقال لمعاينة كلية محددة عند الحاجة من الجلسة
                active_college_id = request.session.get('inspecting_college_id')
                if active_college_id:
                    from .models import College
                    try:
                        college = College.objects.get(id=active_college_id)
                        alias = register_college_connection(college)
                        set_current_tenant_db(alias)
                        request.current_college = college
                        request.tenant_db = alias
                    except College.DoesNotExist:
                        request.session.pop('inspecting_college_id', None)
                        clear_current_tenant_db()
                else:
                    clear_current_tenant_db()
            else:
                clear_current_tenant_db()
        else:
            clear_current_tenant_db()

    def process_response(self, request, response):
        clear_current_tenant_db()
        return response

    def process_exception(self, request, exception):
        clear_current_tenant_db()
        return None
