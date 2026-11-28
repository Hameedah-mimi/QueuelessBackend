import inspect
from django.urls import resolve
from django.apps import apps

def src(obj):
    try:
        return inspect.getsource(obj)
    except Exception as e:
        return f"(could not read source: {e})"

for path in ["/api/v1/manage/dashboard/", "/api/v1/services/1/availability/", "/api/v1/contact/"]:
    cb = resolve(path).func
    target = getattr(cb, "view_class", None) or getattr(cb, "cls", None) or cb
    print("=" * 20, path)
    print(src(target))

for label, name in [("appointments", "Appointment"), ("organizations", "Organization"), ("organizations", "Service"), ("organizations", "Worker"), ("reviews", "ContactMessage")]:
    print("=" * 20, label, name)
    print(src(apps.get_model(label, name)))
