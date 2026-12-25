import json
from rest_framework import serializers
from .models import AuditLog, BackupRecord, SecurityAlert, SystemConfig


class AuditLogSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)
    details = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            'id', 'sequence', 'timestamp', 'actor_email', 'ip_address',
            'hotel', 'hotel_name', 'category', 'action', 'resource_type',
            'resource_id', 'status', 'details', 'previous_hash', 'record_hash',
        ]
        read_only_fields = fields

    def get_details(self, obj):
        raw = obj.details_encrypted
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except Exception:
            return {'raw': raw}


class SecurityAlertSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)
    resolved_by_email = serializers.EmailField(source='resolved_by.email', read_only=True)

    class Meta:
        model = SecurityAlert
        fields = [
            'id', 'created_at', 'severity', 'title', 'description', 'hotel', 'hotel_name',
            'actor_email', 'ip_address', 'status', 'escalated_to',
            'resolved_by', 'resolved_by_email', 'resolved_at', 'resolution_note',
        ]
        read_only_fields = fields


class BackupRecordSerializer(serializers.ModelSerializer):
    created_by_email = serializers.EmailField(source='created_by.email', read_only=True)

    class Meta:
        model = BackupRecord
        fields = [
            'id', 'created_at', 'created_by_email', 'backup_type', 'file_name',
            'size_bytes', 'sha256_checksum', 'is_encrypted', 'is_immutable',
            'storage_location', 'status', 'last_restored_test_at', 'notes',
        ]
        read_only_fields = fields


class SystemConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemConfig
        fields = ['key', 'value', 'description', 'updated_at']
        read_only_fields = ['updated_at']
