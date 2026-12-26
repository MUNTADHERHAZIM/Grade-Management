# النشر على PythonAnywhere

## قبل البدء

- أنشئ Web app على PythonAnywhere باستخدام إصدار Python 3.10 أو أحدث متوافق مع Django 5.2.
- أنشئ قاعدة MySQL من تبويب Databases. يستخدم التطبيق MySQL للبيانات المركزية، وملف SQLite منفصلًا لكل كلية.
- احتفظ بنسخة احتياطية من أي بيانات موجودة قبل الترحيل. لا تشغّل أمر `seed_academic_data` على الإنتاج؛ فهو ينشئ حسابات وبيانات تجريبية ثابتة.
- إذا كانت لديك سجلات كليات قديمة، تحقق من قيمة `db_engine` لكل كلية؛ الترحيل يغيّر القيمة الافتراضية للكليات الجديدة فقط ولا يحوّل قواعد البيانات الموجودة تلقائيًا.
- مجلد المشروع و`data/` و`media/` يجب أن تكون قابلة للكتابة من مستخدم PythonAnywhere.

## تثبيت التطبيق

في Bash console على PythonAnywhere:

```bash
cd /home/USERNAME/PROJECT
python3.10 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

استبدل `USERNAME` و`PROJECT` بمسار حسابك الفعلي. إذا لم يدعم إصدار Python المحدد أحد الحزم، اختر إصدارًا مدعومًا في Web app وأنشئ البيئة الافتراضية به.

## إعداد Web app وWSGI

من تبويب **Web**، اربط خانة **Source code** بمجلد المشروع وخانة **Virtualenv** بـ`.venv`. افتح ملف WSGI الذي تعرضه الصفحة، واستبدل محتواه بما يلي بعد تعديل المسار والقيم:

```python
import os
import sys

project_path = "/home/USERNAME/PROJECT"
if project_path not in sys.path:
    sys.path.insert(0, project_path)

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
os.environ["DJANGO_SECRET_KEY"] = "ضع-مفتاحا-عشوائيا-طويلا-هنا"
os.environ["DJANGO_DEBUG"] = "False"
os.environ["DJANGO_ALLOWED_HOSTS"] = "USERNAME.pythonanywhere.com"
os.environ["DJANGO_CSRF_TRUSTED_ORIGINS"] = "https://USERNAME.pythonanywhere.com"
os.environ["DB_ENGINE"] = "mysql"
os.environ["DB_NAME"] = "USERNAME$DATABASE"
os.environ["DB_USER"] = "USERNAME"
os.environ["DB_PASSWORD"] = "كلمة-مرور-قاعدة-البيانات"
os.environ["DB_HOST"] = "USERNAME.mysql.pythonanywhere-services.com"
os.environ["DB_PORT"] = "3306"

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

استبدل كل القيم النائبة بالقيم الحقيقية من حسابك. أنشئ مفتاحًا بـ`python -c "import secrets; print(secrets.token_urlsafe(50))"`. لا تضع كلمات المرور أو المفتاح في ملفات المشروع التي ترفعها أو تشاركها. لا تستخدم `*` في `DJANGO_ALLOWED_HOSTS`.

## إعداد قاعدة البيانات والملفات

من وحدة التحكم نفسها، مع تفعيل البيئة الافتراضية وضبط متغيرات MySQL كما في WSGI:

```bash
python manage.py check --deploy
python manage.py migrate
python manage.py createsuperuser
python manage.py collectstatic --noinput
```

قد يعرض `check --deploy` تحذيرين اختياريين عن HSTS للنطاقات الفرعية وتهيئة preload. لا تفعّل HSTS للنطاقات الفرعية أو preload إلا بعد التأكد من أن جميع النطاقات التابعة ستعمل عبر HTTPS دائمًا.

بعد إنشاء المستخدم الخارق، اجعل دوره مدير النظام المركزي:

```bash
python manage.py shell -c "from core.models import PlatformUser; u=PlatformUser.objects.get(username='YOUR_ADMIN'); u.role=PlatformUser.ROLE_SUPER_ADMIN; u.save(update_fields=['role'])"
```

استبدل `YOUR_ADMIN` باسم المستخدم الذي أنشأته. من صفحة **Web > Static files** أضف:

- URL `/static/` إلى المسار الكامل `.../PROJECT/staticfiles`
- URL `/media/` إلى المسار الكامل `.../PROJECT/media`

فعّل HTTPS من تبويب **Web** ثم أعد تحميل التطبيق. عند إضافة كلية جديدة اترك محركها على SQLite؛ ينشئ التطبيق قاعدة بياناتها في `data/tenants/`. لا تختر PostgreSQL إلا إذا كان لديك خادم PostgreSQL خارجي مُعدّ وواصل إليه، إذ لا يوفر PythonAnywhere خادم PostgreSQL مُدارًا ضمن إعداداته المعتادة.

## البيانات الموجودة والنسخ الاحتياطي

ملف قاعدة كلية الكنوز الموجود في `data/tenants/kunooz.sqlite3` مستقل عن قاعدة المنصة المركزية. ارفعه إلى المسار نفسه إن أردت استخدام بياناته، ولا تستبدله بملف فارغ. إعداد قاعدة MySQL المركزية الجديد لا يستورد تلقائيًا بيانات PostgreSQL المحلية؛ انقل هذه البيانات بأداة مناسبة قبل توجيه الإنتاج إليها. ضع نسخًا احتياطية دورية لقاعدة MySQL ومجلدي `data/tenants/` و`media/` خارج مجلد التطبيق.
