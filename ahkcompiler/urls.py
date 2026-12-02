from django.contrib import admin
from django.urls import re_path
from django.views.generic import TemplateView
from myapp.views import *
from myapp.search_pages import search_sitemap
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    re_path(r'^robots\.txt$', TemplateView.as_view(template_name='robots.txt', content_type='text/plain')),
    re_path(r'^sitemap\.xml$', search_sitemap),
    re_path(r'^admin/', admin.site.urls),
    re_path(r'^ads\.txt$', TemplateView.as_view(template_name='ads.txt', content_type='text/plain')),
    re_path(r'^privacy/?$', ahk_webpage, {'subpage': 'privacy'}),

    re_path(r'^$', homepage),
    re_path(r'^(?P<subpage>ahktool)/?$', ahk_webpage),
    re_path(r'^(?P<subpage>ahkblockly)/?$', ahk_webpage),
    re_path(r'^(?P<subpage>updateDiary)/?$', ahk_webpage),
    re_path(r'^(?P<subpage>about)/?$', ahk_webpage),
    re_path(r'^(?P<subpage>faq)/?$', ahk_webpage),


    re_path(r'^dl$', dl),
    re_path(r'^cp$', cp),
    re_path(r'^rm$', rm),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
