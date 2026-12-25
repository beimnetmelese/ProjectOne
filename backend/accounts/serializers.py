import nh3
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from .models import (
    HotelMembership,
    Permission,
    Role,
    RoleAccessReview,
    RoleChangeRequest,
    User,
    UserSession,
)


def sanitize_text(value: str) -> str:
    return nh3.clean(value.strip(), tags=set()) if value else ''


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ['id', 'code', 'name', 'category', 'description']


class RoleSerializer(serializers.ModelSerializer):
    permissions = PermissionSerializer(many=True, read_only=True)

    class Meta:
        model = Role
        fields = ['id', 'code', 'name', 'description', 'hierarchy_level', 'permissions']


class HotelMembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source='user.email', read_only=True)
    user_name = serializers.CharField(source='user.full_name', read_only=True)
    role_code = serializers.CharField(source='role.code', read_only=True)
    role_name = serializers.CharField(source='role.name', read_only=True)
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = HotelMembership
        fields = [
            'id', 'user', 'user_email', 'user_name', 'hotel', 'hotel_name',
            'role', 'role_code', 'role_name', 'department', 'is_active',
            'last_reviewed_at', 'created_at', 'permissions',
        ]
        read_only_fields = ['id', 'created_at', 'last_reviewed_at']

    def get_permissions(self, obj):
        return list(obj.role.permissions.values_list('code', flat=True))


class UserSerializer(serializers.ModelSerializer):
    memberships = serializers.SerializerMethodField()
    is_locked = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'full_name', 'phone', 'is_active', 'is_verified',
            'is_platform_super_admin', 'mfa_enabled', 'biometric_enabled',
            'failed_login_attempts', 'locked_until', 'is_locked',
            'created_at', 'memberships',
        ]
        read_only_fields = fields

    def get_memberships(self, obj):
        qs = obj.memberships.filter(is_active=True).select_related('role', 'hotel')
        return HotelMembershipSerializer(qs, many=True).data

    def get_is_locked(self, obj):
        return obj.is_locked()


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    full_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')
    password = serializers.CharField(write_only=True, min_length=12)
    captcha_token = serializers.CharField(write_only=True)
    captcha_answer = serializers.CharField(write_only=True)

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return email

    def validate_full_name(self, value):
        cleaned = sanitize_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError('Full name must be at least 2 characters.')
        return cleaned

    def validate_phone(self, value):
        return sanitize_text(value)

    def validate_password(self, value):
        validate_password(value)
        return value


class ProfileUpdateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)

    def validate_full_name(self, value):
        cleaned = sanitize_text(value)
        if len(cleaned) < 2:
            raise serializers.ValidationError('Full name must be at least 2 characters.')
        return cleaned

    def validate_phone(self, value):
        return sanitize_text(value)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=12)

    def validate_new_password(self, value):
        validate_password(value)
        return value


class RoleChangeRequestSerializer(serializers.ModelSerializer):
    requester_email = serializers.EmailField(source='requester.email', read_only=True)
    target_user_email = serializers.EmailField(source='target_user.email', read_only=True)
    target_user_name = serializers.CharField(source='target_user.full_name', read_only=True)
    requested_role_code = serializers.CharField(source='requested_role.code', read_only=True)
    requested_role_name = serializers.CharField(source='requested_role.name', read_only=True)
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)
    reviewed_by_email = serializers.EmailField(source='reviewed_by.email', read_only=True)

    class Meta:
        model = RoleChangeRequest
        fields = [
            'id', 'requester', 'requester_email', 'target_user', 'target_user_email',
            'target_user_name', 'hotel', 'hotel_name', 'requested_role',
            'requested_role_code', 'requested_role_name', 'reason', 'status',
            'reviewed_by', 'reviewed_by_email', 'reviewed_at', 'review_note', 'created_at',
        ]
        read_only_fields = [
            'id', 'requester', 'status', 'reviewed_by', 'reviewed_at', 'review_note', 'created_at',
        ]

    def validate_reason(self, value):
        return sanitize_text(value)


class RoleAccessReviewSerializer(serializers.ModelSerializer):
    reviewer_email = serializers.EmailField(source='reviewer.email', read_only=True)
    member_email = serializers.EmailField(source='membership.user.email', read_only=True)
    role_name = serializers.CharField(source='membership.role.name', read_only=True)
    hotel_name = serializers.CharField(source='membership.hotel.name', read_only=True)

    class Meta:
        model = RoleAccessReview
        fields = [
            'id', 'membership', 'member_email', 'role_name', 'hotel_name',
            'reviewer', 'reviewer_email', 'decision', 'notes', 'reviewed_at',
        ]
        read_only_fields = ['id', 'reviewer', 'reviewed_at']


class UserSessionSerializer(serializers.ModelSerializer):
    is_active = serializers.SerializerMethodField()

    class Meta:
        model = UserSession
        fields = ['id', 'ip_address', 'user_agent', 'created_at', 'last_activity_at', 'expires_at', 'revoked_at', 'is_active']

    def get_is_active(self, obj):
        return obj.is_active()
