import secrets
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasHotelPermission, get_user_hotel_ids
from hotels.models import Hotel, Room, RoomType
from security.services import log_audit_event
from .models import Notification, Payment, Reservation
from .serializers import (
    CreateReservationSerializer,
    NotificationSerializer,
    PaymentSerializer,
    ReservationSerializer,
)


class CustomerReservationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = (
            Reservation.objects.filter(customer=request.user)
            .select_related('hotel', 'room_type', 'room')
            .prefetch_related('payments')
        )
        return Response(ReservationSerializer(qs, many=True).data)

    def post(self, request):
        serializer = CreateReservationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        hotel = Hotel.objects.filter(id=data['hotel'], approval_status='APPROVED', is_active=True).first()
        if not hotel:
            return Response({'error': 'Selected hotel is not available for booking.'}, status=status.HTTP_404_NOT_FOUND)

        room_type = RoomType.objects.filter(id=data['room_type'], hotel=hotel).first()
        if not room_type:
            return Response({'error': 'Selected room type does not belong to this hotel.'}, status=status.HTTP_400_BAD_REQUEST)

        if data['num_guests'] > room_type.max_guests:
            return Response(
                {'error': f'Maximum capacity for {room_type.name} is {room_type.max_guests} guests.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check availability against overlapping active reservations
        total_rooms = Room.objects.filter(room_type=room_type, is_active=True).exclude(status='MAINTENANCE').count()
        overlapping = Reservation.objects.filter(
            room_type=room_type,
            status__in=['PENDING', 'CONFIRMED', 'CHECKED_IN'],
            check_in_date__lt=data['check_out_date'],
            check_out_date__gt=data['check_in_date'],
        ).count()

        if total_rooms == 0 or overlapping >= total_rooms:
            return Response(
                {'error': 'No rooms of this type are available for the selected dates.'},
                status=status.HTTP_409_CONFLICT,
            )

        # Authoritative backend price calculation
        nights = (data['check_out_date'] - data['check_in_date']).days
        total_price = (room_type.base_price * Decimal(nights)).quantize(Decimal('0.01'))

        with transaction.atomic():
            reservation = Reservation.objects.create(
                hotel=hotel,
                room_type=room_type,
                customer=request.user,
                guest_name=data['guest_name'],
                guest_email=data['guest_email'],
                guest_phone=data['guest_phone'],
                guest_id_number_encrypted=data['guest_id_number'],
                check_in_date=data['check_in_date'],
                check_out_date=data['check_out_date'],
                num_guests=data['num_guests'],
                total_price=total_price,
                status='CONFIRMED' if data['payment_method'] == 'CARD' else 'PENDING',
                special_requests=data['special_requests'],
            )
            Payment.objects.create(
                reservation=reservation,
                hotel=hotel,
                amount=total_price,
                method=data['payment_method'],
                status='PAID' if data['payment_method'] == 'CARD' else 'PENDING',
                transaction_ref='TXN-' + secrets.token_hex(6).upper(),
                card_last4=data.get('card_last4', '')[:4],
                paid_at=timezone.now() if data['payment_method'] == 'CARD' else None,
            )
            Notification.objects.create(
                user=request.user,
                title=f'Booking {reservation.reference_code} {reservation.status.title()}',
                message=f'Your reservation at {hotel.name} ({room_type.name}) from {data["check_in_date"]} to {data["check_out_date"]} has been created.',
                category='BOOKING',
            )

        log_audit_event(
            action='RESERVATION_CREATED',
            category='DATA',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=hotel,
            resource_type='Reservation',
            resource_id=str(reservation.id),
            details={'reference_code': reservation.reference_code, 'total_price': str(total_price)},
        )
        return Response(ReservationSerializer(reservation).data, status=status.HTTP_201_CREATED)


class CancelCustomerReservationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        reservation = Reservation.objects.filter(id=pk, customer=request.user).first()
        if not reservation:
            return Response({'error': 'Reservation not found.'}, status=status.HTTP_404_NOT_FOUND)
        if reservation.status not in ('PENDING', 'CONFIRMED'):
            return Response({'error': 'Only pending or confirmed reservations can be cancelled.'}, status=status.HTTP_400_BAD_REQUEST)

        reservation.status = 'CANCELLED'
        reservation.save(update_fields=['status'])
        Notification.objects.create(
            user=request.user,
            title=f'Booking {reservation.reference_code} Cancelled',
            message=f'Your reservation at {reservation.hotel.name} has been cancelled.',
            category='BOOKING',
        )
        log_audit_event(
            action='RESERVATION_CANCELLED_BY_CUSTOMER',
            category='DATA',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=reservation.hotel,
            resource_type='Reservation',
            resource_id=str(reservation.id),
        )
        return Response(ReservationSerializer(reservation).data)


class HotelReservationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    required_permission = 'reservation.view'
    serializer_class = ReservationSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_platform_super_admin:
            qs = Reservation.objects.all()
            hotel_id = self.request.query_params.get('hotel_id')
            if hotel_id:
                qs = qs.filter(hotel_id=hotel_id)
        else:
            qs = Reservation.objects.filter(hotel_id__in=get_user_hotel_ids(user))

        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter.upper())
        return qs.select_related('hotel', 'room_type', 'room').prefetch_related('payments')


class TransitionReservationStatusView(APIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    required_permission = 'reservation.checkin_checkout'

    def post(self, request, pk):
        reservation = Reservation.objects.select_related('hotel', 'room_type', 'room').filter(id=pk).first()
        if not reservation:
            return Response({'error': 'Reservation not found.'}, status=status.HTTP_404_NOT_FOUND)

        self.check_object_permissions(request, reservation)

        new_status = request.data.get('status', '').upper()
        room_id = request.data.get('room_id')

        valid_transitions = {
            'PENDING': ['CONFIRMED', 'CHECKED_IN', 'CANCELLED'],
            'CONFIRMED': ['CHECKED_IN', 'CANCELLED'],
            'CHECKED_IN': ['COMPLETED'],
        }
        allowed_next = valid_transitions.get(reservation.status, [])
        if new_status not in allowed_next:
            return Response(
                {'error': f'Cannot transition reservation from {reservation.status} to {new_status}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            if new_status == 'CHECKED_IN':
                room = None
                if room_id:
                    room = Room.objects.filter(id=room_id, hotel=reservation.hotel, status='AVAILABLE').first()
                else:
                    room = Room.objects.filter(
                        hotel=reservation.hotel,
                        room_type=reservation.room_type,
                        status='AVAILABLE',
                        is_active=True,
                    ).first()
                if not room:
                    return Response({'error': 'No available room found for check-in.'}, status=status.HTTP_409_CONFLICT)
                room.status = 'OCCUPIED'
                room.save(update_fields=['status'])
                reservation.room = room
                reservation.checked_in_at = timezone.now()

            elif new_status == 'COMPLETED':
                if reservation.room:
                    reservation.room.status = 'CLEANING'
                    reservation.room.save(update_fields=['status'])
                reservation.checked_out_at = timezone.now()
                # Mark pending payments as PAID on checkout
                reservation.payments.filter(status='PENDING').update(status='PAID', paid_at=timezone.now())

            reservation.status = new_status
            reservation.save()

            Notification.objects.create(
                user=reservation.customer,
                title=f'Reservation {reservation.reference_code}: {new_status.replace("_", " ").title()}',
                message=f'Your stay at {reservation.hotel.name} is now {new_status.replace("_", " ").lower()}.',
                category='BOOKING',
            )

        log_audit_event(
            action=f'RESERVATION_STATUS_{new_status}',
            category='DATA',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=reservation.hotel,
            resource_type='Reservation',
            resource_id=str(reservation.id),
        )
        return Response(ReservationSerializer(reservation).data)


class HotelPaymentListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    required_permission = 'finance.view'
    serializer_class = PaymentSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_platform_super_admin:
            qs = Payment.objects.all()
            hotel_id = self.request.query_params.get('hotel_id')
            if hotel_id:
                qs = qs.filter(hotel_id=hotel_id)
            return qs.select_related('reservation', 'hotel')
        return Payment.objects.filter(hotel_id__in=get_user_hotel_ids(user)).select_related('reservation', 'hotel')


class OperationalAnalyticsView(APIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    required_permission = 'report.view'

    def get(self, request):
        user = request.user
        if user.is_platform_super_admin:
            hotel_id = request.query_params.get('hotel_id')
            res_qs = Reservation.objects.filter(hotel_id=hotel_id) if hotel_id else Reservation.objects.all()
            room_qs = Room.objects.filter(hotel_id=hotel_id) if hotel_id else Room.objects.all()
            pay_qs = Payment.objects.filter(hotel_id=hotel_id) if hotel_id else Payment.objects.all()
            hotel_count = Hotel.objects.count()
        else:
            hotel_ids = get_user_hotel_ids(user)
            res_qs = Reservation.objects.filter(hotel_id__in=hotel_ids)
            room_qs = Room.objects.filter(hotel_id__in=hotel_ids)
            pay_qs = Payment.objects.filter(hotel_id__in=hotel_ids)
            hotel_count = len(hotel_ids)

        total_rooms = room_qs.filter(is_active=True).count()
        occupied_rooms = room_qs.filter(status='OCCUPIED', is_active=True).count()
        occupancy_rate = round((occupied_rooms / total_rooms) * 100, 1) if total_rooms else 0.0

        total_revenue = pay_qs.filter(status='PAID').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        status_counts = dict(res_qs.values_list('status').annotate(count=Count('id')))

        # Recent 6-day booking trend for chart
        today = timezone.now().date()
        daily_trend = []
        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            day_count = res_qs.filter(created_at__date=day).count()
            day_rev = pay_qs.filter(status='PAID', created_at__date=day).aggregate(total=Sum('amount'))['total'] or 0
            daily_trend.append({
                'date': day.strftime('%b %d'),
                'bookings': day_count,
                'revenue': float(day_rev),
            })

        return Response({
            'hotels_count': hotel_count,
            'total_rooms': total_rooms,
            'occupied_rooms': occupied_rooms,
            'occupancy_rate': occupancy_rate,
            'total_revenue': float(total_revenue),
            'total_reservations': res_qs.count(),
            'status_breakdown': {
                'PENDING': status_counts.get('PENDING', 0),
                'CONFIRMED': status_counts.get('CONFIRMED', 0),
                'CHECKED_IN': status_counts.get('CHECKED_IN', 0),
                'COMPLETED': status_counts.get('COMPLETED', 0),
                'CANCELLED': status_counts.get('CANCELLED', 0),
            },
            'daily_trend': daily_trend,
        })


class NotificationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


class MarkNotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notif = Notification.objects.filter(id=pk, user=request.user).first()
        if not notif:
            return Response({'error': 'Notification not found.'}, status=status.HTTP_404_NOT_FOUND)
        notif.is_read = True
        notif.save(update_fields=['is_read'])
        return Response({'detail': 'Marked as read.'})
