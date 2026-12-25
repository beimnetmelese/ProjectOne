import nh3
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import HasHotelPermission, IsSuperAdmin, get_user_hotel_ids
from .models import AuditLog, BackupRecord, SecurityAlert, SystemConfig
from .serializers import (
    AuditLogSerializer,
    BackupRecordSerializer,
    SecurityAlertSerializer,
    SystemConfigSerializer,
)
from .services import (
    create_encrypted_backup,
    log_audit_event,
    verify_audit_chain,
    verify_backup_restoration,
)


class AuditLogListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    required_permission = 'audit.view'
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_platform_super_admin:
            qs = AuditLog.objects.all()
        else:
            qs = AuditLog.objects.filter(hotel_id__in=get_user_hotel_ids(user))

        category = self.request.query_params.get('category')
        if category:
            qs = qs.filter(category=category.upper())
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter.upper())
        return qs.select_related('hotel')


class VerifyAuditChainView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        result = verify_audit_chain()
        log_audit_event(
            action='AUDIT_CHAIN_VERIFIED',
            category='SECURITY',
            status='SUCCESS' if result['valid'] else 'FAILURE',
            request=request,
            actor=request.user,
            details=result,
        )
        return Response(result)


class SecurityAlertListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    required_permission = 'audit.view'
    serializer_class = SecurityAlertSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_platform_super_admin:
            qs = SecurityAlert.objects.all()
        else:
            qs = SecurityAlert.objects.filter(hotel_id__in=get_user_hotel_ids(user))
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter.upper())
        return qs.select_related('hotel', 'resolved_by')


class ResolveSecurityAlertView(APIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    required_permission = 'audit.view'

    def post(self, request, pk):
        alert = SecurityAlert.objects.filter(id=pk).first()
        if not alert:
            return Response({'error': 'Security alert not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not request.user.is_platform_super_admin:
            if not alert.hotel_id or alert.hotel_id not in get_user_hotel_ids(request.user):
                return Response({'error': 'Unauthorized for this alert.'}, status=status.HTTP_403_FORBIDDEN)

        new_status = request.data.get('status', 'RESOLVED').upper()
        if new_status not in ('ACKNOWLEDGED', 'RESOLVED'):
            return Response({'error': 'Status must be ACKNOWLEDGED or RESOLVED.'}, status=status.HTTP_400_BAD_REQUEST)

        alert.status = new_status
        alert.resolution_note = nh3.clean(request.data.get('resolution_note', ''), tags=set())
        if new_status == 'RESOLVED':
            alert.resolved_by = request.user
            alert.resolved_at = timezone.now()
        alert.save()

        log_audit_event(
            action=f'SECURITY_ALERT_{new_status}',
            category='SECURITY',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=alert.hotel,
            resource_type='SecurityAlert',
            resource_id=str(alert.id),
        )
        return Response(SecurityAlertSerializer(alert).data)


class BackupListCreateView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        backups = BackupRecord.objects.select_related('created_by').all()
        return Response(BackupRecordSerializer(backups, many=True).data)

    def post(self, request):
        backup_type = request.data.get('backup_type', 'FULL').upper()
        if backup_type not in ('FULL', 'INCREMENTAL'):
            backup_type = 'FULL'
        notes = nh3.clean(request.data.get('notes', ''), tags=set())
        record = create_encrypted_backup(user=request.user, backup_type=backup_type, notes=notes)
        log_audit_event(
            action='ENCRYPTED_BACKUP_CREATED',
            category='BACKUP',
            status='SUCCESS',
            request=request,
            actor=request.user,
            resource_type='BackupRecord',
            resource_id=str(record.id),
            details={'file_name': record.file_name, 'sha256': record.sha256_checksum},
        )
        return Response(BackupRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class VerifyBackupView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        record = BackupRecord.objects.filter(id=pk).first()
        if not record:
            return Response({'error': 'Backup record not found.'}, status=status.HTTP_404_NOT_FOUND)
        result = verify_backup_restoration(record)
        log_audit_event(
            action='BACKUP_RESTORE_VERIFIED',
            category='BACKUP',
            status='SUCCESS' if result.get('valid') else 'FAILURE',
            request=request,
            actor=request.user,
            resource_type='BackupRecord',
            resource_id=str(record.id),
            details=result,
        )
        return Response(result)


class SystemConfigListUpdateView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        configs = SystemConfig.objects.all()
        return Response(SystemConfigSerializer(configs, many=True).data)

    def patch(self, request):
        key = request.data.get('key', '').strip()
        value = request.data.get('value', '')
        if not key:
            return Response({'error': 'Config key is required.'}, status=status.HTTP_400_BAD_REQUEST)
        cfg, _ = SystemConfig.objects.update_or_create(
            key=key,
            defaults={
                'value': nh3.clean(str(value), tags=set()),
                'description': nh3.clean(request.data.get('description', ''), tags=set()),
                'updated_by': request.user,
            },
        )
        log_audit_event(
            action='SYSTEM_CONFIG_UPDATED',
            category='SYSTEM',
            status='SUCCESS',
            request=request,
            actor=request.user,
            resource_type='SystemConfig',
            resource_id=cfg.key,
        )
        return Response(SystemConfigSerializer(cfg).data)


class SecurityOverviewView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        total_users = User.objects.count()
        mfa_users = User.objects.filter(mfa_enabled=True).count()
        locked_users = User.objects.filter(locked_until__gt=timezone.now()).count()
        open_alerts = SecurityAlert.objects.filter(status__in=['OPEN', 'ACKNOWLEDGED']).count()
        critical_alerts = SecurityAlert.objects.filter(status='OPEN', severity__in=['HIGH', 'CRITICAL']).count()
        last_backup = BackupRecord.objects.filter(status__in=['COMPLETED', 'VERIFIED']).first()
        chain_status = verify_audit_chain()

        return Response({
            'total_users': total_users,
            'mfa_enabled_users': mfa_users,
            'mfa_adoption_rate': round((mfa_users / total_users) * 100, 1) if total_users else 0.0,
            'locked_accounts': locked_users,
            'open_alerts': open_alerts,
            'high_severity_alerts': critical_alerts,
            'audit_chain_valid': chain_status['valid'],
            'total_audit_logs': chain_status['total_records'],
            'last_backup_at': last_backup.created_at.isoformat() if last_backup else None,
            'last_backup_status': last_backup.status if last_backup else 'NONE',
        })
