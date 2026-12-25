from django.urls import path
from .views import (
    AuditLogListView,
    BackupListCreateView,
    ResolveSecurityAlertView,
    SecurityAlertListView,
    SecurityOverviewView,
    SystemConfigListUpdateView,
    VerifyAuditChainView,
    VerifyBackupView,
)

urlpatterns = [
    path('audit-logs/', AuditLogListView.as_view(), name='audit-logs'),
    path('audit-logs/verify-chain/', VerifyAuditChainView.as_view(), name='verify-audit-chain'),
    path('alerts/', SecurityAlertListView.as_view(), name='security-alerts'),
    path('alerts/<uuid:pk>/resolve/', ResolveSecurityAlertView.as_view(), name='resolve-security-alert'),
    path('backups/', BackupListCreateView.as_view(), name='backups'),
    path('backups/<uuid:pk>/verify/', VerifyBackupView.as_view(), name='verify-backup'),
    path('config/', SystemConfigListUpdateView.as_view(), name='system-config'),
    path('overview/', SecurityOverviewView.as_view(), name='security-overview'),
]
