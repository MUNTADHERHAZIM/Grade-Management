import os
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils.text import slugify
from django.utils import timezone
from .models import College, PlatformUser, SystemAuditLog, SystemSetting
from .tenant_manager import provision_college_database, test_college_connection, backup_college_database

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard_redirect')
        
    if request.method == 'POST':
        u = request.POST.get('username', '').strip()
        p = request.POST.get('password', '').strip()
        user = authenticate(request, username=u, password=p)
        if user:
            if not user.is_active:
                messages.error(request, "تم تعطيل هذا الحساب من قبل مدير النظام.")
                return render(request, 'core/login.html')
            
            # فحص إذا كان مدير كلية معطلة
            if user.role == PlatformUser.ROLE_COLLEGE_ADMIN:
                if not user.college or not user.college.is_active:
                    messages.error(request, "حساب الكلية معطّل حالياً.")
                    return render(request, 'core/login.html')

            login(request, user)
            
            # تسجيل في التدقيق
            SystemAuditLog.objects.create(
                user=user,
                action="تسجيل دخول",
                college=user.college,
                ip_address=request.META.get('REMOTE_ADDR'),
                details=f"تسجيل دخول ناجح للمستخدم {user.username}"
            )
            return redirect('dashboard_redirect')
        else:
            messages.error(request, "اسم المستخدم أو كلمة المرور غير صحيحة.")

    return render(request, 'core/login.html')

def logout_view(request):
    if request.user.is_authenticated:
        SystemAuditLog.objects.create(
            user=request.user,
            action="تسجيل خروج",
            college=getattr(request.user, 'college', None),
            ip_address=request.META.get('REMOTE_ADDR'),
            details="تسجيل خروج طبيعي"
        )
    logout(request)
    return redirect('login')

@login_required
def dashboard_redirect(request):
    if request.user.role == PlatformUser.ROLE_SUPER_ADMIN or request.user.is_superuser:
        return redirect('superadmin_dashboard')
    elif request.user.role == PlatformUser.ROLE_COLLEGE_ADMIN:
        return redirect('college_dashboard')
    messages.error(request, "ليس لديك صلاحية محددة في النظام.")
    return redirect('login')

# ==========================================
# لوحة تحكم مدير النظام المركزي (Super Admin)
# ==========================================

def superadmin_required(view_func):
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated or not (request.user.role == PlatformUser.ROLE_SUPER_ADMIN or request.user.is_superuser):
            messages.error(request, "هذه الصفحة مخصصة لمدير النظام المركزي فقط.")
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return _wrapped_view

@login_required
@superadmin_required
def superadmin_dashboard(request):
    colleges = College.objects.all()
    total_colleges = colleges.count()
    active_colleges = colleges.filter(is_active=True).count()
    provisioned_colleges = colleges.filter(is_provisioned=True).count()
    users_count = PlatformUser.objects.count()
    recent_logs = SystemAuditLog.objects.select_related('user', 'college')[:10]

    context = {
        'total_colleges': total_colleges,
        'active_colleges': active_colleges,
        'provisioned_colleges': provisioned_colleges,
        'users_count': users_count,
        'colleges': colleges,
        'recent_logs': recent_logs,
    }
    return render(request, 'core/superadmin_dashboard.html', context)

@login_required
@superadmin_required
def superadmin_college_create(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        code = request.POST.get('code', '').strip().lower()
        db_engine = request.POST.get('db_engine', 'sqlite')
        db_name = request.POST.get('db_name', '').strip()
        db_user = request.POST.get('db_user', 'postgres').strip()
        db_password = request.POST.get('db_password', '').strip()
        db_host = request.POST.get('db_host', 'localhost').strip()
        db_port = request.POST.get('db_port', '5432').strip()
        university_name = request.POST.get('university_name', 'وزارة التعليم العالي والبحث العلمي').strip()

        # بيانات حساب مدير الكلية
        admin_username = request.POST.get('admin_username', '').strip()
        admin_password = request.POST.get('admin_password', '').strip()
        admin_full_name = request.POST.get('admin_full_name', '').strip()

        if not name or not code or not admin_username or not admin_password:
            messages.error(request, "جميع الحقول الأساسية مطلوبة (اسم الكلية، الرمز، وحساب المدير).")
            return render(request, 'core/college_form.html')

        if not db_name:
            db_name = f"college_{code}_db"

        if College.objects.filter(code=code).exists():
            messages.error(request, "رمز الكلية مستخدم مسبقاً، يرجى اختيار رمز آخر.")
            return render(request, 'core/college_form.html')

        if PlatformUser.objects.filter(username=admin_username).exists():
            messages.error(request, "اسم مستخدم المدير موجود مسبقاً.")
            return render(request, 'core/college_form.html')

        # 1. إنشاء سجل الكلية
        college = College.objects.create(
            name=name,
            code=code,
            db_name=db_name,
            db_engine=db_engine,
            db_user=db_user,
            db_password=db_password,
            db_host=db_host,
            db_port=db_port,
            university_name=university_name,
            is_active=True,
            is_provisioned=False
        )

        # 2. تجهيز قاعدة البيانات وتطبيق Migrations فوراً
        success, message = provision_college_database(college)
        if not success:
            messages.error(request, f"فشل تجهيز قاعدة بيانات الكلية: {message}. تم تسجيل الخطأ لمنع التفعيل غير المكتمل.")
            SystemAuditLog.objects.create(
                user=request.user,
                action="فشل إنشاء كلية",
                college=college,
                ip_address=request.META.get('REMOTE_ADDR'),
                details=f"فشل تجهيز قاعدة البيانات: {message}"
            )
            return redirect('superadmin_dashboard')

        # 3. إنشاء حساب مدير الكلية
        user = PlatformUser.objects.create_user(
            username=admin_username,
            password=admin_password,
            role=PlatformUser.ROLE_COLLEGE_ADMIN,
            college=college,
            full_name=admin_full_name or f"مدير {name}"
        )

        # 4. تسجيل في سجل التدقيق
        SystemAuditLog.objects.create(
            user=request.user,
            action="إنشاء كلية جديدة",
            college=college,
            ip_address=request.META.get('REMOTE_ADDR'),
            details=f"تم إنشاء وتجهيز الكلية '{name}' بقاعدة بيانات مستقلة '{db_name}' وإنشاء حساب مديرها '{admin_username}'."
        )

        messages.success(request, f"تم إنشاء الكلية '{name}' وتجهيز قاعدة بياناتها وحساب مديرها بنجاح تام!")
        return redirect('superadmin_dashboard')

    return render(request, 'core/college_form.html')

@login_required
@superadmin_required
def superadmin_college_edit(request, college_id):
    """تعديل بيانات الكلية، إعدادات الاتصال، وبيانات حساب المدير"""
    college = get_object_or_404(College, id=college_id)
    admin_user = PlatformUser.objects.filter(college=college, role=PlatformUser.ROLE_COLLEGE_ADMIN).first()

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        code = request.POST.get('code', '').strip().lower()
        university_name = request.POST.get('university_name', '').strip()
        contact_email = request.POST.get('contact_email', '').strip()
        phone_number = request.POST.get('phone_number', '').strip()
        address = request.POST.get('address', '').strip()
        
        # إعدادات قاعدة البيانات المعزولة
        db_engine = request.POST.get('db_engine', college.db_engine).strip()
        db_name = request.POST.get('db_name', college.db_name).strip()
        db_host = request.POST.get('db_host', college.db_host).strip()
        db_port = request.POST.get('db_port', college.db_port).strip()
        db_user = request.POST.get('db_user', college.db_user).strip()
        db_password = request.POST.get('db_password', '').strip()
        
        # حساب المدير
        admin_username = request.POST.get('admin_username', '').strip()
        admin_full_name = request.POST.get('admin_full_name', '').strip()
        new_admin_password = request.POST.get('new_admin_password', '').strip()

        if not name:
            messages.error(request, "اسم الكلية مطلوب.")
            return render(request, 'core/college_edit.html', {'college': college, 'admin_user': admin_user})

        # التحقق من المعرف البرمجي
        if code and code != college.code:
            if College.objects.filter(code=code).exclude(id=college.id).exists():
                messages.error(request, "الرمز البرمجي المعرف (Code) مستخدم مسبقاً لكلية أخرى.")
                return render(request, 'core/college_edit.html', {'college': college, 'admin_user': admin_user})
            college.code = code

        # التحقق من اسم قاعدة البيانات وتحديثها على خادم PostgreSQL آلياً
        if db_name and db_name != college.db_name:
            if College.objects.filter(db_name=db_name).exclude(id=college.id).exists():
                messages.error(request, "اسم قاعدة البيانات (DB Name) مستخدم مسبقاً لكلية أخرى.")
                return render(request, 'core/college_edit.html', {'college': college, 'admin_user': admin_user})
            
            old_db_name = college.db_name
            college.db_name = db_name

            # إعادة تسمية أو إنشاء القاعدة فيزياوياً في PostgreSQL لتفادي خطأ database does not exist
            if college.db_engine == 'postgresql':
                try:
                    import psycopg2
                    from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
                    p_conn = psycopg2.connect(
                        dbname='postgres',
                        user=college.db_user or 'postgres',
                        password=college.db_password or '',
                        host=college.db_host or 'localhost',
                        port=college.db_port or '5432'
                    )
                    p_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
                    p_cur = p_conn.cursor()
                    
                    p_cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (db_name,))
                    new_exists = p_cur.fetchone()
                    
                    p_cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (old_db_name,))
                    old_exists = p_cur.fetchone()
                    
                    if old_exists and not new_exists:
                        p_cur.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid != pg_backend_pid();", (old_db_name,))
                        p_cur.execute(f'ALTER DATABASE "{old_db_name}" RENAME TO "{db_name}";')
                    elif not new_exists:
                        p_cur.execute(f'CREATE DATABASE "{db_name}" ENCODING \'UTF8\';')
                    
                    p_cur.close()
                    p_conn.close()
                except Exception as p_err:
                    messages.warning(request, f"تنبيه: تم حفظ الاسم في النظام ولكن لم يتمكن من تعديله على خادم PostgreSQL تلقائياً ({p_err}).")

        # التحقق من اسم المستخدم إذا تم تغييره
        if admin_user and admin_username and admin_username != admin_user.username:
            if PlatformUser.objects.filter(username=admin_username).exclude(id=admin_user.id).exists():
                messages.error(request, "اسم مستخدم المدير مستخدم مسبقاً، يرجى اختيار اسم مستخدم آخر.")
                return render(request, 'core/college_edit.html', {'college': college, 'admin_user': admin_user})
            admin_user.username = admin_username

        # تحديث بيانات الكلية
        college.name = name
        if university_name:
            college.university_name = university_name
        college.contact_email = contact_email
        college.phone_number = phone_number
        college.address = address
        college.db_engine = db_engine
        college.db_host = db_host
        college.db_port = db_port
        college.db_user = db_user
        if db_password:
            college.db_password = db_password

        if 'logo' in request.FILES:
            college.logo = request.FILES['logo']

        college.save()

        # تحديث حساب المدير
        if admin_user:
            if admin_full_name:
                admin_user.full_name = admin_full_name
            if new_admin_password:
                admin_user.set_password(new_admin_password)
                messages.info(request, f"تم تعيين كلمة مرور جديدة للمدير ({admin_user.username}): {new_admin_password}")
            admin_user.save()

        # مزامنة الاسم الرسمي داخل قاعدة بيانات الكلية المعزولة إن كانت مجهزة
        try:
            from core.tenant_manager import register_college_connection
            from academic.models import CollegeProfile
            alias = register_college_connection(college)
            profile = CollegeProfile.get_profile(using=alias)
            profile.college_name = college.name
            profile.university_name = college.university_name
            profile.save(using=alias)
        except Exception:
            pass

        # توثيق في سجل العمليات
        SystemAuditLog.objects.create(
            user=request.user,
            action="تعديل بيانات كلية",
            college=college,
            ip_address=request.META.get('REMOTE_ADDR'),
            details=f"تم تعديل وتحديث بيانات كلية '{college.name}' بنجاح."
        )

        messages.success(request, f"تم حفظ تعديلات كلية '{college.name}' بنجاح.")
        return redirect('superadmin_dashboard')

    return render(request, 'core/college_edit.html', {
        'college': college,
        'admin_user': admin_user,
    })

@login_required
@superadmin_required
def superadmin_college_toggle(request, college_id):
    college = get_object_or_404(College, id=college_id)
    college.is_active = not college.is_active
    college.save()
    status_str = "تفعيل" if college.is_active else "تعطيل"
    messages.success(request, f"تم {status_str} الكلية '{college.name}' بنجاح.")
    
    SystemAuditLog.objects.create(
        user=request.user,
        action=f"{status_str} كلية",
        college=college,
        ip_address=request.META.get('REMOTE_ADDR'),
        details=f"قام مدير النظام المركزي بـ {status_str} الكلية"
    )
    return redirect('superadmin_dashboard')

@login_required
@superadmin_required
def superadmin_college_test(request, college_id):
    college = get_object_or_404(College, id=college_id)
    success, msg = test_college_connection(college)
    if success:
        messages.success(request, f"الكلية '{college.name}': {msg}")
    else:
        messages.error(request, f"الكلية '{college.name}': {msg}")
    return redirect('superadmin_dashboard')

@login_required
@superadmin_required
def superadmin_college_backup(request, college_id):
    college = get_object_or_404(College, id=college_id)
    success, msg = backup_college_database(college)
    if success:
        messages.success(request, msg)
        SystemAuditLog.objects.create(
            user=request.user,
            action="نسخ احتياطي",
            college=college,
            ip_address=request.META.get('REMOTE_ADDR'),
            details=f"تم أخذ نسخة احتياطية: {msg}"
        )
    else:
        messages.error(request, msg)
    return redirect('superadmin_dashboard')

@login_required
@superadmin_required
def superadmin_college_inspect(request, college_id):
    college = get_object_or_404(College, id=college_id)
    request.session['inspecting_college_id'] = college.id
    SystemAuditLog.objects.create(
        user=request.user,
        action="معاينة كلية",
        college=college,
        ip_address=request.META.get('REMOTE_ADDR'),
        details="قام مدير النظام المركزي ببدء معاينة بيانات الكلية"
    )
    messages.info(request, f"أنت تتصفح الآن بيانات الكلية '{college.name}' بصلاحية إشراف مركزي.")
    return redirect('college_dashboard')

@login_required
@superadmin_required
def superadmin_leave_inspection(request):
    request.session.pop('inspecting_college_id', None)
    messages.info(request, "تمت العودة إلى لوحة تحكم المنصة المركزية.")
    return redirect('superadmin_dashboard')

@login_required
@superadmin_required
def superadmin_audit_logs(request):
    logs = SystemAuditLog.objects.select_related('user', 'college').all()[:200]
    return render(request, 'core/audit_logs.html', {'logs': logs})
