import re
import unicodedata

def normalize_arabic(text: str) -> str:
    """
    تطبيع النصوص والأسماء العربية بمرونة فائقة:
    1. توحيد الهمزات: (أ، إ، آ، ٱ) -> (ا)
    2. توحيد التاء المربوطة والهاء: (ة) -> (ه)
    3. توحيد الياء والألف المقصورة: (ى، ي) -> (ي)
    4. إزالة التطويل والكشيدة (ـ)
    5. إزالة التشكيل والحركات والتنوين
    6. إزالة المسافات الزائدة
    """
    if not text:
        return ""
    
    text = str(text).strip()
    
    # 1. إزالة الحركات والتنوين (Tashkeel)
    tashkeel_regex = re.compile(r'[\u0617-\u061A\u064B-\u0652\u0670]')
    text = tashkeel_regex.sub('', text)
    
    # 2. إزالة الكشيدة / التطويل
    text = re.sub(r'[\u0640]', '', text)
    
    # 3. توحيد الألفات والهمزات
    text = re.sub(r'[أإآٱ]', 'ا', text)
    
    # 4. توحيد التاء المربوطة
    text = re.sub(r'ة', 'ه', text)
    
    # 5. توحيد الياء والألف المقصورة
    text = re.sub(r'[ىي]', 'ي', text)
    
    # 6. توحيد المسافات (المسافات المزدوجة والمخفية)
    text = re.sub(r'\s+', ' ', text)
    
    return text.strip().lower()

def arabic_matches(text1: str, text2: str) -> bool:
    """مقارنة مرنة بين نصين عربيين"""
    return normalize_arabic(text1) == normalize_arabic(text2)

def find_student_flexible(students_queryset, query_identifier: str, query_name: str = ""):
    """
    البحث المرن عن الطالب في قاعدة البيانات:
    1. أولاً: مطابقة دقيقة بالرقم الجامعي / كود الطالب
    2. ثانياً: مطابقة مرنة بالاسم العربي بالتسامح مع الهمزات والتاء المربوطة
    """
    clean_id = str(query_identifier).strip() if query_identifier else ""
    if clean_id:
        st = students_queryset.filter(student_id=clean_id).first()
        if st:
            return st

    if query_name:
        norm_target = normalize_arabic(query_name)
        # فحص مباشر
        for st in students_queryset:
            if normalize_arabic(st.full_name) == norm_target:
                return st
            # فحص إذا كان الاسم مطابقاً بنسبة 90% أو يحتوي الكلمات
            target_words = norm_target.split()
            st_words = normalize_arabic(st.full_name).split()
            if len(target_words) >= 3 and len(st_words) >= 3:
                if target_words[:3] == st_words[:3]:
                    return st
                    
    return None

def convert_arabic_digits(text: str) -> str:
    """تحويل الأرقام الهندية/العربية (٠-٩) إلى أرقام إنجليزية (0-9)"""
    if text is None:
        return ""
    trans_table = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
    return str(text).translate(trans_table).strip()
