from django.db.models import Q
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasHotelPermission, IsSuperAdmin, get_user_hotel_ids
from security.services import log_audit_event
from .models import Hotel, HotelService, Room, RoomType, StaffTask
from .serializers import (
    HotelManageSerializer,
    HotelPublicSerializer,
    HotelServiceSerializer,
    RoomSerializer,
    RoomTypeSerializer,
    StaffTaskSerializer,
)


class PublicHotelListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = HotelPublicSerializer

    def get_queryset(self):
        qs = Hotel.objects.filter(approval_status='APPROVED', is_active=True).prefetch_related('room_types', 'services', 'rooms')
        q = self.request.query_params.get('q', '').strip()
        city = self.request.query_params.get('city', '').strip()
        min_rating = self.request.query_params.get('min_rating')

        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(city__icontains=q) | Q(country__icontains=q) | Q(description__icontains=q))
        if city:
            qs = qs.filter(city__icontains=city)
        if min_rating:
            try:
                qs = qs.filter(star_rating__gte=int(min_rating))
            except ValueError:
                pass
        return qs


class PublicHotelDetailView(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = HotelPublicSerializer
    lookup_field = 'slug'

    def get_queryset(self):
        return Hotel.objects.filter(approval_status='APPROVED', is_active=True).prefetch_related('room_types', 'services', 'rooms')


class ManageHotelListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'hotel.view', 'POST': 'hotel.edit'}
    serializer_class = HotelManageSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_platform_super_admin:
            return Hotel.objects.all()
        return Hotel.objects.filter(id__in=get_user_hotel_ids(user))

    def perform_create(self, serializer):
        status_val = 'APPROVED' if self.request.user.is_platform_super_admin else 'PENDING'
        hotel = serializer.save(created_by=self.request.user, approval_status=status_val)
        log_audit_event(
            action='HOTEL_CREATED',
            category='DATA',
            status='SUCCESS',
            request=self.request,
            actor=self.request.user,
            hotel=hotel,
            resource_type='Hotel',
            resource_id=str(hotel.id),
        )


class ManageHotelDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'hotel.view', 'PATCH': 'hotel.edit', 'PUT': 'hotel.edit'}
    serializer_class = HotelManageSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_platform_super_admin:
            return Hotel.objects.all()
        return Hotel.objects.filter(id__in=get_user_hotel_ids(user))

    def perform_update(self, serializer):
        hotel = serializer.save()
        log_audit_event(
            action='HOTEL_UPDATED',
            category='DATA',
            status='SUCCESS',
            request=self.request,
            actor=self.request.user,
            hotel=hotel,
            resource_type='Hotel',
            resource_id=str(hotel.id),
        )


class ApproveHotelView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        hotel = Hotel.objects.filter(id=pk).first()
        if not hotel:
            return Response({'error': 'Hotel not found.'}, status=status.HTTP_404_NOT_FOUND)
        new_status = request.data.get('approval_status', '').upper()
        if new_status not in ('APPROVED', 'SUSPENDED', 'PENDING'):
            return Response({'error': 'Invalid approval status.'}, status=status.HTTP_400_BAD_REQUEST)
        hotel.approval_status = new_status
        hotel.save(update_fields=['approval_status'])
        log_audit_event(
            action=f'HOTEL_STATUS_{new_status}',
            category='SYSTEM',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=hotel,
            resource_type='Hotel',
            resource_id=str(hotel.id),
        )
        return Response(HotelManageSerializer(hotel, context={'request': request}).data)


class HotelScopedBaseMixin:
    def _scoped_queryset(self, model):
        user = self.request.user
        if user.is_platform_super_admin:
            qs = model.objects.all()
            hotel_id = self.request.query_params.get('hotel_id')
            if hotel_id:
                qs = qs.filter(hotel_id=hotel_id)
            return qs
        return model.objects.filter(hotel_id__in=get_user_hotel_ids(user))


class RoomTypeListCreateView(HotelScopedBaseMixin, generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'hotel.view', 'POST': 'room.manage'}
    serializer_class = RoomTypeSerializer

    def get_queryset(self):
        return self._scoped_queryset(RoomType).prefetch_related('rooms')

    def perform_create(self, serializer):
        rt = serializer.save()
        log_audit_event(
            action='ROOM_TYPE_CREATED',
            category='DATA',
            status='SUCCESS',
            request=self.request,
            actor=self.request.user,
            hotel=rt.hotel,
            resource_type='RoomType',
            resource_id=str(rt.id),
        )


class RoomTypeDetailView(HotelScopedBaseMixin, generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'hotel.view', 'PATCH': 'room.manage', 'DELETE': 'room.manage'}
    serializer_class = RoomTypeSerializer

    def get_queryset(self):
        return self._scoped_queryset(RoomType)


class RoomListCreateView(HotelScopedBaseMixin, generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'hotel.view', 'POST': 'room.manage'}
    serializer_class = RoomSerializer

    def get_queryset(self):
        return self._scoped_queryset(Room).select_related('room_type')


class RoomDetailView(HotelScopedBaseMixin, generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'hotel.view', 'PATCH': 'room.status_update', 'DELETE': 'room.manage'}
    serializer_class = RoomSerializer

    def get_queryset(self):
        return self._scoped_queryset(Room)


class HotelServiceListCreateView(HotelScopedBaseMixin, generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'hotel.view', 'POST': 'hotel.edit'}
    serializer_class = HotelServiceSerializer

    def get_queryset(self):
        return self._scoped_queryset(HotelService)


class HotelServiceDetailView(HotelScopedBaseMixin, generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'hotel.view', 'PATCH': 'hotel.edit', 'DELETE': 'hotel.edit'}
    serializer_class = HotelServiceSerializer

    def get_queryset(self):
        return self._scoped_queryset(HotelService)


class StaffTaskListCreateView(HotelScopedBaseMixin, generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'room.status_update', 'POST': 'room.status_update'}
    serializer_class = StaffTaskSerializer

    def get_queryset(self):
        return self._scoped_queryset(StaffTask).select_related('room', 'assigned_to')


class StaffTaskDetailView(HotelScopedBaseMixin, generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'room.status_update', 'PATCH': 'room.status_update', 'DELETE': 'room.manage'}
    serializer_class = StaffTaskSerializer

    def get_queryset(self):
        return self._scoped_queryset(StaffTask)
