from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (EnvironmentViewSet, AutomationTaskViewSet, ExecutionHistoryViewSet,
                    ReportViewSet, WebhookConfigViewSet, WebhookDeliveryViewSet)
from .webhooks import git_webhook

router = DefaultRouter()
router.register(r'environments', EnvironmentViewSet, basename='environment')
router.register(r'tasks', AutomationTaskViewSet, basename='automation-task')
router.register(r'executions', ExecutionHistoryViewSet, basename='execution')
router.register(r'reports', ReportViewSet, basename='report')
router.register(r'webhook-configs', WebhookConfigViewSet, basename='webhook-config')
router.register(r'webhook-deliveries', WebhookDeliveryViewSet, basename='webhook-delivery')

urlpatterns = [
    # CI入口：无认证，靠HMAC签名验证（webhooks.py内实现）
    path('webhooks/git/', git_webhook, name='git-webhook'),
    path('', include(router.urls)),
]
