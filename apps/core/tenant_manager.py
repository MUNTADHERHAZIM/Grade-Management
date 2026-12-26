import os
from django.conf import settings
from django.db import connections
from django.core.management import call_command
from .tenant_context import set_current_tenant_db, clear_current_tenant_db

def get_tenant_db_config(college):
    """توليد قاموس إعدادات الاتصال لقاعدة بيانات الكلية"""
    if college.db_engine == 'postgresql':
        return {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': college.db_name,
            'USER': college.db_user or 'postgres',
            'PASSWORD': college.db_password or '',
            'HOST': college.db_host or 'localhost',
            'PORT': college.db_port or '5432',
            'CONN_MAX_AGE': 600,
            'CONN_HEALTH_CHECKS': False,
            'OPTIONS': {},
            'TIME_ZONE': None,
            'AUTOCOMMIT': True,
            'ATOMIC_REQUESTS': False,
            'TEST': {},
        }
    else:
        # SQLite Engine
        tenants_dir = os.path.join(settings.BASE_DIR, 'data', 'tenants')
        os.makedirs(tenants_dir, exist_ok=True)
        db_path = os.path.join(tenants_dir, f"{college.code}.sqlite3")
        return {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': db_path,
            'CONN_MAX_AGE': 0,
            'CONN_HEALTH_CHECKS': False,
            'OPTIONS': {},
            'TIME_ZONE': None,
            'AUTOCOMMIT': True,
            'ATOMIC_REQUESTS': False,
            'TEST': {},
        }

def register_college_connection(college):
    """تسجيل اتصال الكلية برمجياً في اتصالات Django النشطة"""
    alias = college.connection_alias
    config = get_tenant_db_config(college)
    settings.DATABASES[alias] = config
    connections.databases[alias] = config
    return alias

def provision_college_database(college):
    """
    تجهيز قاعدة بيانات الكلية آلياً:
    1. إنشاء قاعدة البيانات الفيزيائية في PostgreSQL أو تهيئة ملف SQLite.
    2. تسجيل الاتصال في Django.
    3. تطبيق الـ Migrations الخاصة بتطبيق academic على قاعدة الكلية.
    4. تهيئة ملف هوية الكلية CollegeProfile.
    5. التحقق الصارم من نجاح الاتصال.
    """
    try:
        alias = college.connection_alias

        if college.db_engine == 'postgresql':
            import psycopg2
            from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

            # إنشاء قاعدة البيانات في PostgreSQL
            conn = psycopg2.connect(
                dbname='postgres',
                user=college.db_user or 'postgres',
                password=college.db_password or '',
                host=college.db_host or 'localhost',
                port=college.db_port or '5432'
            )
            conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
            cur = conn.cursor()
            
            # فحص إذا كانت موجودة مسبقاً
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (college.db_name,))
            exists = cur.fetchone()
            if not exists:
                cur.execute(f'CREATE DATABASE "{college.db_name}" ENCODING \'UTF8\';')
            cur.close()
            conn.close()

        # تسجيل الاتصال
        register_college_connection(college)

        # تطبيق ترحيلات الجداول الأكاديمية على قاعدة الكلية المخصصة
        call_command('migrate', app_label='academic', database=alias, interactive=False)

        # تهيئة ملف هوية الكلية واللجنة الامتحانية في قاعدة الكلية
        from academic.models import CollegeProfile
        set_current_tenant_db(alias)
        try:
            profile, created = CollegeProfile.objects.using(alias).get_or_create(id=1)
            profile.college_name = college.name
            profile.university_name = college.university_name
            profile.save(using=alias)
        finally:
            clear_current_tenant_db()

        # تحديث حالة الكلية بنجاح
        college.is_provisioned = True
        college.provisioning_error = None
        college.save(update_fields=['is_provisioned', 'provisioning_error'])
        return True, "تم إنشاء وتجهيز قاعدة بيانات الكلية بنجاح وبشكل معزول تماماً."

    except Exception as e:
        error_msg = f"فشل تجهيز قاعدة البيانات: {str(e)}"
        college.is_provisioned = False
        college.provisioning_error = error_msg
        college.save(update_fields=['is_provisioned', 'provisioning_error'])
        return False, error_msg

def test_college_connection(college):
    """فحص واختبار الاتصال الفعلي بقاعدة بيانات الكلية"""
    try:
        alias = register_college_connection(college)
        with connections[alias].cursor() as cursor:
            cursor.execute("SELECT 1;")
            res = cursor.fetchone()
            if res and res[0] == 1:
                return True, "الاتصال بقاعدة بيانات الكلية سليم ويعمل بكفاءة."
        return False, "فشل استعلام الفحص."
    except Exception as e:
        return False, f"تعذر الاتصال بقاعدة البيانات: {str(e)}"

def backup_college_database(college):
    """إنشاء نسخة احتياطية معزولة لقاعدة بيانات الكلية المحددة"""
    import datetime
    import subprocess
    
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_dir = os.path.join(settings.BASE_DIR, 'backups', college.code)
    os.makedirs(backup_dir, exist_ok=True)

    if college.db_engine == 'postgresql':
        backup_file = os.path.join(backup_dir, f"{college.db_name}_{timestamp}.sql")
        # تشغيل pg_dump
        cmd = [
            'pg_dump',
            '-h', str(college.db_host or 'localhost'),
            '-p', str(college.db_port or '5432'),
            '-U', str(college.db_user or 'postgres'),
            '-d', str(college.db_name),
            '-F', 'c', # custom format
            '-f', backup_file
        ]
        env = os.environ.copy()
        if college.db_password:
            env['PGPASSWORD'] = college.db_password
            
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
        if proc.returncode == 0:
            college.last_backup_at = datetime.datetime.now()
            college.save(update_fields=['last_backup_at'])
            return True, f"تم إنشاء النسخة الاحتياطية بنجاح: {os.path.basename(backup_file)}"
        else:
            return False, f"فشل إنشاء النسخة الاحتياطية: {proc.stderr}"
    else:
        # SQLite
        import shutil
        src = os.path.join(settings.BASE_DIR, 'data', 'tenants', f"{college.code}.sqlite3")
        backup_file = os.path.join(backup_dir, f"{college.code}_{timestamp}.sqlite3")
        if os.path.exists(src):
            shutil.copy2(src, backup_file)
            college.last_backup_at = datetime.datetime.now()
            college.save(update_fields=['last_backup_at'])
            return True, f"تم إنشاء النسخة الاحتياطية بنجاح: {os.path.basename(backup_file)}"
        return False, "ملف قاعدة البيانات غير موجود."
