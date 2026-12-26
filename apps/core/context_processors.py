from .models import SystemSetting

def platform_context(request):
    """Context processor providing college and system details to all templates."""
    context = {
        'system_setting': SystemSetting.get_settings(),
        'current_college': getattr(request, 'current_college', None),
        'tenant_db': getattr(request, 'tenant_db', None),
    }

    if hasattr(request, 'user') and request.user.is_authenticated:
        context['is_super_admin'] = request.user.role == 'SUPER_ADMIN' or request.user.is_superuser
        context['is_college_admin'] = request.user.role == 'COLLEGE_ADMIN'
        
        # إذا كان مدير كلية، نوفر هوية الكلية الأكاديمية
        if request.user.role == 'COLLEGE_ADMIN' and getattr(request, 'current_college', None):
            try:
                from academic.models import CollegeProfile
                context['college_profile'] = CollegeProfile.get_profile()
            except Exception:
                context['college_profile'] = None

    return context
