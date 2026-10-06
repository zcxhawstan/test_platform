"""
产品项目管理路由

注意路由顺序：DefaultRouter 对 r'' 注册的 ProductViewSet 会把
'projects/'、'versions/' 当作 product 的 detail pk 匹配，
因此子资源 ViewSet 必须注册在前（列表在前匹配优先）。
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ProductViewSet, ProjectViewSet, VersionViewSet, TestSetViewSet

router = DefaultRouter()
# 子资源先注册（路由列表按顺序匹配）
router.register(r'projects', ProjectViewSet, basename='project')
router.register(r'versions', VersionViewSet, basename='version')
router.register(r'test-sets', TestSetViewSet, basename='test-set')
router.register(r'', ProductViewSet, basename='product')

urlpatterns = [
    path('', include(router.urls)),
]
