from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _

class College(models.Model):
    DB_ENGINE_CHOICES = (
        ('postgresql', 'PostgreSQL (Dedicated Database)'),
        ('sqlite', 'SQLite (Isolated File Database)'),
    )

    name = models.CharField(_("اسم الكلية"), max_length=255)
    code = models.SlugField(_("رمز الكلية / المعرف البرمجي"), max_length=50, unique=True)
    db_name = models.CharField(_("اسم قاعدة البيانات"), max_length=100, unique=True)
    db_engine = models.CharField(_("نوع محرك قاعدة البيانات"), max_length=20, choices=DB_ENGINE_CHOICES, default='sqlite')
    db_user = models.CharField(_("مستخدم قاعدة البيانات"), max_length=100, default='postgres')
    db_password = models.CharField(_("كلمة مرور قاعدة البيانات"), max_length=255, blank=True, default='')
    db_host = models.CharField(_("مضيف قاعدة البيانات"), max_length=100, default='localhost')
    db_port = models.CharField(_("منفذ قاعدة البيانات"), max_length=10, default='5432')
    
    # Official Details
    university_name = models.CharField(_("اسم الجامعة التابعة لها"), max_length=255, default='وزارة التعليم العالي والبحث العلمي')
    logo = models.ImageField(_("شعار الكلية"), upload_to='college_logos/', blank=True, null=True)
    contact_email = models.EmailField(_("البريد الإلكتروني للكلية"), blank=True)
    phone_number = models.CharField(_("رقم هاتف الكلية"), max_length=50, blank=True)
    address = models.CharField(_("عنوان الكلية"), max_length=255, blank=True)

    # State & Provisioning
    is_active = models.BooleanField(_("مفعلة وتعمل"), default=True)
    is_provisioned = models.BooleanField(_("تم تجهيز قاعدة البيانات بنجاح"), default=False)
    provisioning_error = models.TextField(_("أخطاء التجهيز إن وُجدت"), blank=True, null=True)
    last_backup_at = models.DateTimeField(_("تاريخ آخر نسخة احتياطية"), blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("كلية")
        verbose_name_plural = _("الكليات")
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    @property
    def connection_alias(self):
        """Django connection alias used for routing."""
        return f"college_{self.code}"


class PlatformUser(AbstractUser):
    ROLE_SUPER_ADMIN = 'SUPER_ADMIN'
    ROLE_COLLEGE_ADMIN = 'COLLEGE_ADMIN'

    ROLE_CHOICES = (
        (ROLE_SUPER_ADMIN, _('مدير النظام المركزي')),
        (ROLE_COLLEGE_ADMIN, _('مدير الكلية')),
    )

    role = models.CharField(_("الدور / الصلاحية"), max_length=20, choices=ROLE_CHOICES, default=ROLE_COLLEGE_ADMIN)
    college = models.ForeignKey(
        College,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='administrators',
        verbose_name=_("الكلية التابع لها")
    )
    full_name = models.CharField(_("الاسم الكامل"), max_length=150, blank=True)
    phone = models.CharField(_("رقم الهاتف"), max_length=50, blank=True)
    must_change_password = models.BooleanField(_("يجب تغيير كلمة المرور عند أول دخول"), default=False)

    class Meta:
        verbose_name = _("مستخدم المنصة")
        verbose_name_plural = _("مستخدمو المنصة")

    @property
    def is_super_admin(self):
        return self.role == self.ROLE_SUPER_ADMIN or self.is_superuser

    @property
    def is_college_admin(self):
        return self.role == self.ROLE_COLLEGE_ADMIN and self.college is not None

    def __str__(self):
        role_label = self.get_role_display()
        if self.college:
            return f"{self.username} ({self.college.name}) - {role_label}"
        return f"{self.username} - {role_label}"


class SystemAuditLog(models.Model):
    user = models.ForeignKey(PlatformUser, on_delete=models.SET_NULL, null=True, blank=True, verbose_name=_("المستخدم"))
    action = models.CharField(_("العملية / الإجراء"), max_length=100)
    college = models.ForeignKey(College, on_delete=models.SET_NULL, null=True, blank=True, verbose_name=_("الكلية المعنية"))
    ip_address = models.GenericIPAddressField(_("عنوان IP"), null=True, blank=True)
    details = models.TextField(_("تفاصيل الإجراء"), blank=True)
    timestamp = models.DateTimeField(_("الوقت والتاريخ"), auto_now_add=True)

    class Meta:
        verbose_name = _("سجل تدقيق النظام")
        verbose_name_plural = _("سجلات تدقيق النظام")
        ordering = ['-timestamp']

    def __str__(self):
        return f"[{self.timestamp.strftime('%Y-%m-%d %H:%M')}] {self.action} by {self.user}"


class SystemSetting(models.Model):
    platform_name = models.CharField(_("اسم المنصة"), max_length=255, default="المنصة الأكاديمية المركزية لإدارة الدرجات")
    ministry_name = models.CharField(_("اسم الوزارة"), max_length=255, default="وزارة التعليم العالي والبحث العلمي")
    platform_logo = models.ImageField(_("شعار المنصة"), upload_to='platform/', blank=True, null=True)
    maintenance_mode = models.BooleanField(_("وضع الصيانة"), default=False)
    allow_excel_import = models.BooleanField(_("السماح بالاستيراد من Excel"), default=True)
    allow_excel_export = models.BooleanField(_("السماح بالتصدير إلى Excel"), default=True)

    class Meta:
        verbose_name = _("إعدادات المنصة")
        verbose_name_plural = _("إعدادات المنصة")

    def __str__(self):
        return self.platform_name

    @classmethod
    def get_settings(cls):
        obj, _ = cls.objects.get_or_create(id=1)
        return obj
