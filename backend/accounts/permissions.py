"""
Granular RBAC and Multi-Hotel Data Isolation Permissions.
Backend enforcement is authoritative; unauthorized cross-hotel attempts are logged and alerted.
"""
from rest_framework.permissions import BasePermission
from security.services import create_security_alert, get_client_ip, log_audit_event


class IsSuperAdmin(BasePermission):
    """Allows access only to Platform Super Administrators."""

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_platform_super_admin)


class HasHotelPermission(BasePermission):
    """
    Checks granular permission code(s) for the target hotel.
    Views define `required_permission` (or `permission_map = {'GET': '...', 'POST': '...'}`).
    """

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_platform_super_admin:
            return True

        perm_code = getattr(view, 'required_permission', None)
        perm_map = getattr(view, 'permission_map', None)
        if perm_map and request.method in perm_map:
            perm_code = perm_map[request.method]

        if not perm_code:
            return True

        hotel_id = (
            view.kwargs.get('hotel_id')
            or request.query_params.get('hotel_id')
            or request.data.get('hotel')
            or request.data.get('hotel_id')
        )

        if hotel_id:
            allowed = user.has_permission_for_hotel(perm_code, hotel_id=hotel_id)
            if not allowed:
                log_audit_event(
                    action='UNAUTHORIZED_HOTEL_ACCESS_ATTEMPT',
                    category='AUTHZ',
                    status='DENIED',
                    request=request,
                    actor=user,
                    resource_type='Hotel',
                    resource_id=str(hotel_id),
                    details={'required_permission': perm_code, 'path': request.path},
                )
                create_security_alert(
                    title='Cross-Hotel or Unauthorized Access Attempt',
                    description=f'User {user.email} attempted {request.method} {request.path} requiring {perm_code} on hotel {hotel_id}.',
                    severity='HIGH',
                    actor_email=user.email,
                    ip_address=get_client_ip(request),
                )
            return allowed

        return user.has_permission_for_hotel(perm_code)

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_platform_super_admin:
            return True

        hotel_id = getattr(obj, 'hotel_id', None) or (obj.id if obj.__class__.__name__ == 'Hotel' else None)
        if hotel_id is None and hasattr(obj, 'room_type'):
            hotel_id = obj.room_type.hotel_id
        if hotel_id is None and hasattr(obj, 'reservation'):
            hotel_id = obj.reservation.hotel_id

        perm_code = getattr(view, 'required_permission', None)
        perm_map = getattr(view, 'permission_map', None)
        if perm_map and request.method in perm_map:
            perm_code = perm_map[request.method]

        if hotel_id is None:
            return False

        allowed = user.has_permission_for_hotel(perm_code, hotel_id=hotel_id) if perm_code else (
            user.memberships.filter(hotel_id=hotel_id, is_active=True).exists()
        )
        if not allowed:
            log_audit_event(
                action='CROSS_HOTEL_OBJECT_ACCESS_DENIED',
                category='AUTHZ',
                status='DENIED',
                request=request,
                actor=user,
                resource_type=obj.__class__.__name__,
                resource_id=str(getattr(obj, 'id', '')),
                details={'target_hotel_id': str(hotel_id), 'required_permission': perm_code},
            )
            create_security_alert(
                title='Blocked Cross-Hotel Object Access',
                description=f'User {user.email} blocked from accessing {obj.__class__.__name__} ({obj.id}) in hotel {hotel_id}.',
                severity='HIGH',
                actor_email=user.email,
                ip_address=get_client_ip(request),
            )
        return allowed


def get_user_hotel_ids(user) -> list:
    """Return list of hotel IDs the user is actively a staff/admin member of."""
    if not user or not user.is_authenticated:
        return []
    return list(
        user.memberships.filter(is_active=True, hotel__isnull=False).values_list('hotel_id', flat=True)
    )
