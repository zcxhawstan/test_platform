"""
Test case URLs.
"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import TestCaseViewSet
from .module_views import ModuleViewSet

router = DefaultRouter()
router.register(r'modules', ModuleViewSet, basename='module')
router.register(r'', TestCaseViewSet, basename='testcase')

urlpatterns = [
    path('', include(router.urls)),
]
