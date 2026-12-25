import nh3
from rest_framework import serializers
from .models import Notification, Payment, Reservation


def clean_str(val: str) -> str:
    return nh3.clean(val.strip(), tags=set()) if val else ''


class PaymentSerializer(serializers.ModelSerializer):
    reservation_ref = serializers.CharField(source='reservation.reference_code', read_only=True)
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)

    class Meta:
        model = Payment
        fields = [
            'id', 'reservation', 'reservation_ref', 'hotel', 'hotel_name',
            'amount', 'method', 'status', 'transaction_ref', 'card_last4',
            'paid_at', 'created_at',
        ]
        read_only_fields = fields


class ReservationSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)
    hotel_city = serializers.CharField(source='hotel.city', read_only=True)
    hotel_slug = serializers.CharField(source='hotel.slug', read_only=True)
    room_type_name = serializers.CharField(source='room_type.name', read_only=True)
    room_number = serializers.CharField(source='room.room_number', read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    guest_id_masked = serializers.SerializerMethodField()

    class Meta:
        model = Reservation
        fields = [
            'id', 'reference_code', 'hotel', 'hotel_name', 'hotel_city', 'hotel_slug',
            'room_type', 'room_type_name', 'room', 'room_number', 'customer',
            'guest_name', 'guest_email', 'guest_phone', 'guest_id_masked',
            'check_in_date', 'check_out_date', 'num_guests', 'total_price',
            'status', 'special_requests', 'checked_in_at', 'checked_out_at',
            'created_at', 'payments',
        ]
        read_only_fields = fields

    def get_guest_id_masked(self, obj):
        val = obj.guest_id_number_encrypted
        if not val:
            return ''
        if len(val) <= 4:
            return '****'
        return '*' * (len(val) - 4) + val[-4:]


class CreateReservationSerializer(serializers.Serializer):
    hotel = serializers.UUIDField()
    room_type = serializers.UUIDField()
    guest_name = serializers.CharField(max_length=150)
    guest_email = serializers.EmailField()
    guest_phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default='')
    guest_id_number = serializers.CharField(max_length=64, required=False, allow_blank=True, default='')
    check_in_date = serializers.DateField()
    check_out_date = serializers.DateField()
    num_guests = serializers.IntegerField(min_value=1, max_value=12)
    special_requests = serializers.CharField(required=False, allow_blank=True, default='', max_length=1000)
    payment_method = serializers.ChoiceField(
        choices=['CARD', 'BANK_TRANSFER', 'CASH', 'MOBILE_MONEY'],
        default='CARD',
    )
    card_last4 = serializers.CharField(max_length=4, required=False, allow_blank=True, default='')

    def validate(self, attrs):
        if attrs['check_out_date'] <= attrs['check_in_date']:
            raise serializers.ValidationError('Check-out date must be after check-in date.')
        attrs['guest_name'] = clean_str(attrs['guest_name'])
        attrs['guest_phone'] = clean_str(attrs.get('guest_phone', ''))
        attrs['guest_id_number'] = clean_str(attrs.get('guest_id_number', ''))
        attrs['special_requests'] = clean_str(attrs.get('special_requests', ''))
        return attrs


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'title', 'message', 'category', 'is_read', 'created_at']
        read_only_fields = fields
