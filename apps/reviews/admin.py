from django.contrib import admin

from .models import ContactMessage, Report, Review

admin.site.register(Review)
admin.site.register(Report)
admin.site.register(ContactMessage)