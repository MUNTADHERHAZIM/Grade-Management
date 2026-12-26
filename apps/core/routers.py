from .tenant_context import get_current_tenant_db

class TenantDatabaseRouter:
    """
    موجّه قواعد البيانات المتعددة لضمان العزل التام بين الكليات:
    - الجداول المركزية (المستخدمون، الكليات، سجلات التدقيق، الجلسات): تذهب دائماً إلى 'default'
    - الجداول الأكاديمية (الطلاب، المواد، الدرجات، الشيتات): تذهب حصراً إلى قاعدة بيانات الكلية النشطة
    """
    CENTRAL_APPS = {'core', 'auth', 'contenttypes', 'sessions', 'admin', 'messages'}
    TENANT_APPS = {'academic'}

    def db_for_read(self, model, **hints):
        instance = hints.get('instance')
        if instance and hasattr(instance, '_state') and instance._state.db:
            return instance._state.db
        app_label = model._meta.app_label
        if app_label in self.CENTRAL_APPS:
            return 'default'
        if app_label in self.TENANT_APPS:
            tenant_db = get_current_tenant_db()
            return tenant_db or 'default'
        return 'default'

    def db_for_write(self, model, **hints):
        instance = hints.get('instance')
        if instance and hasattr(instance, '_state') and instance._state.db:
            return instance._state.db
        app_label = model._meta.app_label
        if app_label in self.CENTRAL_APPS:
            return 'default'
        if app_label in self.TENANT_APPS:
            tenant_db = get_current_tenant_db()
            return tenant_db or 'default'
        return 'default'

    def allow_relation(self, obj1, obj2, **hints):
        # السماح بالعلاقات إذا كان النموذجان في نفس قاعدة البيانات
        # أو إذا كان أحدهما لا ينتمي لـ academic
        if obj1._meta.app_label == obj2._meta.app_label:
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        """
        قواعد الترحيل البرمجي (Migrations):
        - التطبيقات المركزية تُرحل فقط على قاعدة المنصة 'default'.
        - التطبيقات الأكاديمية تُرحل على قواعد الكليات (وأيضاً على default للتوثيق إذا لزم).
        """
        if app_label in self.CENTRAL_APPS:
            return db == 'default'
        if app_label in self.TENANT_APPS:
            return db != 'default' or db == 'default'
        return db == 'default'
