import nh3
from django.utils.text import slugify
from rest_framework import serializers
from .models import Hotel, HotelService, Room, RoomType, StaffTask
from .validators import validate_uploaded_image


def clean_str(val: str) -> str:
    return nh3.clean(val.strip(), tags=set()) if val else ''


class HotelServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = HotelService
        fields = ['id', 'hotel', 'name', 'category', 'description', 'price', 'is_available']
        read_only_fields = ['id']

    def validate_name(self, v):
        return clean_str(v)

    def validate_description(self, v):
        return clean_str(v)


class RoomTypeSerializer(serializers.ModelSerializer):
    available_rooms_count = serializers.SerializerMethodField()

    class Meta:
        model = RoomType
        fields = [
            'id', 'hotel', 'name', 'description', 'base_price', 'max_guests',
            'bed_type', 'size_sqm', 'amenities', 'image_url', 'available_rooms_count',
        ]
        read_only_fields = ['id']

    def get_available_rooms_count(self, obj):
        return obj.rooms.filter(status='AVAILABLE', is_active=True).count()

    def validate_name(self, v):
        return clean_str(v)

    def validate_description(self, v):
        return clean_str(v)


class RoomSerializer(serializers.ModelSerializer):
    room_type_name = serializers.CharField(source='room_type.name', read_only=True)
    base_price = serializers.DecimalField(source='room_type.base_price', max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Room
        fields = ['id', 'hotel', 'room_type', 'room_type_name', 'base_price', 'room_number', 'floor', 'status', 'is_active']
        read_only_fields = ['id']


class StaffTaskSerializer(serializers.ModelSerializer):
    room_number = serializers.CharField(source='room.room_number', read_only=True)
    assigned_to_name = serializers.CharField(source='assigned_to.full_name', read_only=True)

    class Meta:
        model = StaffTask
        fields = [
            'id', 'hotel', 'room', 'room_number', 'assigned_to', 'assigned_to_name',
            'title', 'description', 'priority', 'status', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_title(self, v):
        return clean_str(v)

    def validate_description(self, v):
        return clean_str(v)


class HotelPublicSerializer(serializers.ModelSerializer):
    min_price = serializers.SerializerMethodField()
    available_rooms_count = serializers.SerializerMethodField()
    room_types = RoomTypeSerializer(many=True, read_only=True)
    services = HotelServiceSerializer(many=True, read_only=True)
    display_image = serializers.SerializerMethodField()

    class Meta:
        model = Hotel
        fields = [
            'id', 'name', 'slug', 'description', 'city', 'country', 'address',
            'star_rating', 'contact_email', 'contact_phone', 'cover_image_url',
            'display_image', 'amenities', 'approval_status', 'is_active',
            'min_price', 'available_rooms_count', 'room_types', 'services', 'created_at',
        ]

    def get_min_price(self, obj):
        rt = obj.room_types.order_by('base_price').first()
        return float(rt.base_price) if rt else 0.0

    def get_available_rooms_count(self, obj):
        return obj.rooms.filter(status='AVAILABLE', is_active=True).count()

    def get_display_image(self, obj):
        if obj.uploaded_image:
            request = self.context.get('request')
            return request.build_absolute_uri(obj.uploaded_image.url) if request else obj.uploaded_image.url
        return obj.cover_image_url


class HotelManageSerializer(serializers.ModelSerializer):
    display_image = serializers.SerializerMethodField()

    class Meta:
        model = Hotel
        fields = [
            'id', 'name', 'slug', 'description', 'city', 'country', 'address',
            'star_rating', 'contact_email', 'contact_phone', 'cover_image_url',
            'uploaded_image', 'display_image', 'amenities', 'approval_status',
            'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'slug', 'approval_status', 'created_at', 'updated_at']

    def get_display_image(self, obj):
        if obj.uploaded_image:
            request = self.context.get('request')
            return request.build_absolute_uri(obj.uploaded_image.url) if request else obj.uploaded_image.url
        return obj.cover_image_url

    def validate_uploaded_image(self, value):
        validate_uploaded_image(value)
        return value

    def validate_name(self, v):
        return clean_str(v)

    def validate_description(self, v):
        return clean_str(v)

    def create(self, validated_data):
        base_slug = slugify(validated_data['name']) or 'hotel'
        slug = base_slug
        idx = 1
        while Hotel.objects.filter(slug=slug).exists():
            slug = f'{base_slug}-{idx}'
            idx += 1
        validated_data['slug'] = slug
        return super().create(validated_data)
