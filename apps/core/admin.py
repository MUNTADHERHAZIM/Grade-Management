from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.translation import gettext_lazy as _
from .models import College, PlatformUser, SystemSetting, SystemAuditLog

@admin.register(PlatformUser)
class PlatformUserAdmin(UserAdmin):
    list_display = ('username', 'full_name', 'role', 'college', 'is_staff', 'is_active', 'date_joined')
    list_filter = ('role', 'is_staff', 'is_superuser', 'is_active', 'college')
    search_fields = ('username', 'full_name', 'email')
    ordering = ('username',)
    
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        (_('المعلومات الشخصية'), {'fields': ('full_name', 'email')}),
        (_('الصلاحيات والأدوار الأكاديمية'), {'fields': ('role', 'college', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        (_('تواريخ مهمة'), {'fields': ('last_login', 'date_joined')}),
    )

@admin.register(College)
class CollegeAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'db_name', 'db_engine', 'university_name', 'is_active', 'is_provisioned', 'last_backup_at', 'created_at')
    list_filter = ('db_engine', 'is_active', 'is_provisioned')
    search_fields = ('name', 'code', 'db_name', 'university_name', 'contact_email')
    readonly_fields = ('created_at', 'updated_at', 'last_backup_at')
    fieldsets = (
        (_('بيانات الكلية الرسمية'), {
            'fields': ('name', 'code', 'university_name', 'logo', 'contact_email', 'phone_number', 'address')
        }),
        (_('إعدادات قاعدة البيانات المعزولة'), {
            'fields': ('db_engine', 'db_name', 'db_host', 'db_port', 'db_user', 'db_password')
        }),
        (_('الحالة الفنية والتجهيز'), {
            'fields': ('is_active', 'is_provisioned', 'provisioning_error', 'last_backup_at', 'created_at', 'updated_at')
        }),
    )

@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = ('platform_name', 'ministry_name', 'maintenance_mode', 'allow_excel_import', 'allow_excel_export')
    fieldsets = (
        (_('الإعدادات العامة'), {
            'fields': ('platform_name', 'ministry_name', 'platform_logo', 'maintenance_mode', 'allow_excel_import', 'allow_excel_export')
        }),
    )

@admin.register(SystemAuditLog)
class SystemAuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'user', 'action', 'college', 'ip_address')
    list_filter = ('action', 'college', 'timestamp')
    search_fields = ('action', 'details', 'ip_address', 'user__username', 'college__name')
    readonly_fields = ('timestamp', 'user', 'action', 'college', 'ip_address', 'details')

    def has_add_permission(self, request):
        return False
