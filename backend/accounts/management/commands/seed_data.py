import secrets
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import HotelMembership, Permission, Role, RoleChangeRequest, User
from bookings.models import Notification, Payment, Reservation
from hotels.models import Hotel, HotelService, Room, RoomType, StaffTask
from security.models import AuditLog, SecurityAlert, SystemConfig
from security.services import create_encrypted_backup, log_audit_event


PERMISSIONS_DEF = [
    ('hotel.view', 'View Hotel Details', 'Hotel'),
    ('hotel.edit', 'Edit Hotel Profile & Services', 'Hotel'),
    ('room.manage', 'Create & Manage Rooms / Room Types', 'Rooms'),
    ('room.status_update', 'Update Room Status & Staff Tasks', 'Rooms'),
    ('reservation.view', 'View Hotel Reservations', 'Reservations'),
    ('reservation.create', 'Create Reservations', 'Reservations'),
    ('reservation.manage', 'Manage & Cancel Reservations', 'Reservations'),
    ('reservation.checkin_checkout', 'Check-in & Check-out Guests', 'Reservations'),
    ('employee.view', 'View Hotel Employees', 'Employees'),
    ('employee.manage', 'Register & Manage Employees', 'Employees'),
    ('role.assign', 'Request Role Assignments', 'RBAC'),
    ('role.approve', 'Approve Role Changes & Reviews', 'RBAC'),
    ('finance.view', 'View Payments & Financial Data', 'Finance'),
    ('report.view', 'View Operational Reports & Analytics', 'Reports'),
    ('audit.view', 'View Hotel Audit Logs & Alerts', 'Security'),
    ('backup.manage', 'Create & Verify Encrypted Backups', 'Security'),
    ('system.config', 'Manage Platform System Config', 'System'),
]

ROLE_PERMISSIONS = {
    Role.SUPER_ADMIN: [p[0] for p in PERMISSIONS_DEF],
    Role.HOTEL_ADMIN: [
        'hotel.view', 'hotel.edit', 'room.manage', 'room.status_update',
        'reservation.view', 'reservation.create', 'reservation.manage', 'reservation.checkin_checkout',
        'employee.view', 'employee.manage', 'role.assign', 'role.approve',
        'finance.view', 'report.view', 'audit.view',
    ],
    Role.HOTEL_MANAGER: [
        'hotel.view', 'room.manage', 'room.status_update',
        'reservation.view', 'reservation.manage', 'reservation.checkin_checkout',
        'employee.view', 'role.assign', 'report.view',
    ],
    Role.RECEPTIONIST: [
        'hotel.view', 'room.status_update',
        'reservation.view', 'reservation.create', 'reservation.checkin_checkout',
    ],
    Role.HOTEL_STAFF: [
        'hotel.view', 'room.status_update',
    ],
    Role.CUSTOMER: [
        'reservation.create',
    ],
}


class Command(BaseCommand):
    help = 'Seeds roles, permissions, luxury hotels, rooms, users, reservations, and security records.'

    def handle(self, *args, **options):
        self.stdout.write('Seeding permissions and roles...')
        perm_map = {}
        for code, name, cat in PERMISSIONS_DEF:
            p, _ = Permission.objects.get_or_create(code=code, defaults={'name': name, 'category': cat})
            perm_map[code] = p

        role_defs = [
            (Role.SUPER_ADMIN, 'Super Administrator', 100, 'Complete platform control and security oversight'),
            (Role.HOTEL_ADMIN, 'Hotel General Administrator', 80, 'Full isolated management of assigned hotel'),
            (Role.HOTEL_MANAGER, 'Hotel Manager', 60, 'Operations monitoring, staff supervision, and reports'),
            (Role.RECEPTIONIST, 'Receptionist', 40, 'Front-desk reservations, check-in, and check-out'),
            (Role.HOTEL_STAFF, 'Hotel Staff', 20, 'Housekeeping, maintenance, and assigned tasks'),
            (Role.CUSTOMER, 'Customer / Guest', 10, 'Discover hotels, book rooms, manage personal stays'),
        ]
        roles = {}
        for code, name, level, desc in role_defs:
            r, _ = Role.objects.get_or_create(
                code=code,
                defaults={'name': name, 'hierarchy_level': level, 'description': desc},
            )
            r.permissions.set([perm_map[c] for c in ROLE_PERMISSIONS[code]])
            roles[code] = r

        if Hotel.objects.exists():
            self.stdout.write(self.style.WARNING('Database already seeded. Skipping duplicate seed.'))
            return

        self.stdout.write('Creating users...')
        super_admin = User.objects.create_superuser(
            email='superadmin@aureliastay.com',
            password='SuperAdmin!2026#',
            full_name='Abebe Bikila (Super Admin)',
            phone='+251-911-000001',
        )

        admin_aurelia = User.objects.create_user(
            email='admin.aurelia@aureliastay.com',
            password='HotelAdmin!2026#',
            full_name='Selamawit Tadesse',
            phone='+251-911-220100',
            is_verified=True,
        )
        manager_aurelia = User.objects.create_user(
            email='manager.aurelia@aureliastay.com',
            password='Manager!2026#',
            full_name='Dawit Mekonnen',
            phone='+251-911-220101',
            is_verified=True,
        )
        desk_aurelia = User.objects.create_user(
            email='desk.aurelia@aureliastay.com',
            password='Reception!2026#',
            full_name='Hanna Girma',
            phone='+251-911-220102',
            is_verified=True,
        )
        staff_aurelia = User.objects.create_user(
            email='staff.aurelia@aureliastay.com',
            password='StaffMember!2026#',
            full_name='Yohannes Kebede',
            phone='+251-911-220103',
            is_verified=True,
        )
        admin_azure = User.objects.create_user(
            email='admin.azure@aureliastay.com',
            password='HotelAdmin!2026#',
            full_name='Amina Hassan',
            phone='+255-777-310200',
            is_verified=True,
        )
        customer = User.objects.create_user(
            email='guest@aureliastay.com',
            password='CustomerGuest!2026#',
            full_name='Liam Mercer',
            phone='+1-415-555-0192',
            is_verified=True,
        )
        HotelMembership.objects.create(user=customer, hotel=None, role=roles[Role.CUSTOMER])

        self.stdout.write('Creating hotels, room types, rooms, and services...')
        hotels_data = [
            {
                'name': 'The Grand Aurelia Addis',
                'slug': 'the-grand-aurelia-addis',
                'city': 'Addis Ababa',
                'country': 'Ethiopia',
                'address': 'Bole Sub-City, Cameroon Street, Addis Ababa',
                'star_rating': 5,
                'contact_email': 'concierge@grandaurelia.com',
                'contact_phone': '+251-11-667-8900',
                'cover_image_url': 'https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=1200&q=80',
                'description': 'An architectural landmark in the heart of Addis Ababa featuring panoramic skyline suites, a heated rooftop infinity pool, and world-class Ethiopian & Continental gastronomy.',
                'amenities': ['Infinity Pool', 'Full-Service Spa', 'High-Speed Wi-Fi', 'Executive Lounge', 'Airport Limousine', '24/7 Concierge'],
                'approval_status': 'APPROVED',
                'room_types': [
                    ('Deluxe King Room', 185, 2, 'King Bed', 38, 'https://images.unsplash.com/photo-1611892440504-42a792e24d32?auto=format&fit=crop&w=900&q=80'),
                    ('Executive Skyline Suite', 310, 3, 'King + Sofa Bed', 62, 'https://images.unsplash.com/photo-1582719478250-c89cae4dc85b?auto=format&fit=crop&w=900&q=80'),
                    ('Presidential Penthouse', 640, 4, '2 King Beds', 120, 'https://images.unsplash.com/photo-1631049307264-da0ec9d70304?auto=format&fit=crop&w=900&q=80'),
                ],
                'services': [
                    ('Bole VIP Airport Transfer', 'TRANSPORT', Decimal('45.00')),
                    ('Aurelia Signature Hammam & Massage', 'SPA', Decimal('110.00')),
                    ('Rooftop Tasting Dinner for Two', 'DINING', Decimal('140.00')),
                ],
            },
            {
                'name': 'Azure Cliff Resort & Spa',
                'slug': 'azure-cliff-resort-spa',
                'city': 'Zanzibar',
                'country': 'Tanzania',
                'address': 'Nungwi Peninsula, North Coast, Zanzibar',
                'star_rating': 5,
                'contact_email': 'stay@azurecliff.tz',
                'contact_phone': '+255-24-223-4410',
                'cover_image_url': 'https://images.unsplash.com/photo-1520250497591-112f2f40a3f4?auto=format&fit=crop&w=1200&q=80',
                'description': 'Perched above crystal-clear Indian Ocean waters, Azure Cliff Resort offers private plunge-pool villas, coral-reef excursions, and tranquil oceanfront dining.',
                'amenities': ['Private Beach', 'Oceanfront Pool', 'Diving Center', 'Ayurvedic Spa', 'Sunset Bar', 'Complimentary Breakfast'],
                'approval_status': 'APPROVED',
                'room_types': [
                    ('Ocean Breeze Pavilion', 260, 2, 'King Bed', 48, 'https://images.unsplash.com/photo-1590490360182-c33d57733427?auto=format&fit=crop&w=900&q=80'),
                    ('Cliffside Plunge Pool Villa', 490, 4, 'King + Twin', 95, 'https://images.unsplash.com/photo-1578683010236-d716f9a3f461?auto=format&fit=crop&w=900&q=80'),
                ],
                'services': [
                    ('Private Dhow Sunset Cruise', 'CONCIERGE', Decimal('180.00')),
                    ('Oceanfront Couples Spa Ritual', 'SPA', Decimal('210.00')),
                ],
            },
            {
                'name': 'Kigali Emerald Boutique Hotel',
                'slug': 'kigali-emerald-boutique',
                'city': 'Kigali',
                'country': 'Rwanda',
                'address': 'Kiyovu Ridge, KN 27 St, Kigali',
                'star_rating': 4,
                'contact_email': 'hello@kigaliemerald.rw',
                'contact_phone': '+250-788-401-200',
                'cover_image_url': 'https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?auto=format&fit=crop&w=1200&q=80',
                'description': 'A serene hillside sanctuary in Kigali blending contemporary African craftsmanship with effortless business connectivity and lush botanical terraces.',
                'amenities': ['Botanical Courtyard', 'Co-Working Lounge', 'Fitness Studio', 'Artisan Coffee Bar', 'EV Charging'],
                'approval_status': 'APPROVED',
                'room_types': [
                    ('Garden Terrace Queen', 145, 2, 'Queen Bed', 32, 'https://images.unsplash.com/photo-1595576508898-0ad5c879a061?auto=format&fit=crop&w=900&q=80'),
                    ('Kiyovu Junior Suite', 230, 3, 'King Bed', 52, 'https://images.unsplash.com/photo-1566665797739-1674de7a421a?auto=format&fit=crop&w=900&q=80'),
                ],
                'services': [
                    ('Kigali Cultural & Coffee Tour', 'CONCIERGE', Decimal('75.00')),
                ],
            },
            {
                'name': 'Nairobi Safari Skyline Lodge',
                'slug': 'nairobi-safari-skyline-lodge',
                'city': 'Nairobi',
                'country': 'Kenya',
                'address': 'Karen Hardy Road, Nairobi',
                'star_rating': 4,
                'contact_email': 'info@nairobiskyline.ke',
                'contact_phone': '+254-722-510-800',
                'cover_image_url': 'https://images.unsplash.com/photo-1551882547-ff40c63fe5fa?auto=format&fit=crop&w=1200&q=80',
                'description': 'Pending platform approval: Eco-luxury lodge bordering Nairobi National Park with private decks and guided dawn game drives.',
                'amenities': ['Wildlife Deck', 'Heated Pool', 'Safari Concierge', 'Organic Restaurant'],
                'approval_status': 'PENDING',
                'room_types': [
                    ('Savannah Canopy Suite', 220, 2, 'King Bed', 46, 'https://images.unsplash.com/photo-1571896349842-33c89424de2d?auto=format&fit=crop&w=900&q=80'),
                ],
                'services': [],
            },
        ]

        created_hotels = []
        for hdata in hotels_data:
            hotel = Hotel.objects.create(
                name=hdata['name'],
                slug=hdata['slug'],
                city=hdata['city'],
                country=hdata['country'],
                address=hdata['address'],
                star_rating=hdata['star_rating'],
                contact_email=hdata['contact_email'],
                contact_phone=hdata['contact_phone'],
                cover_image_url=hdata['cover_image_url'],
                description=hdata['description'],
                amenities=hdata['amenities'],
                approval_status=hdata['approval_status'],
                created_by=super_admin,
            )
            created_hotels.append(hotel)

            for idx, (rt_name, price, guests, bed, sqm, img) in enumerate(hdata['room_types']):
                rt = RoomType.objects.create(
                    hotel=hotel,
                    name=rt_name,
                    description=f'Spacious {rt_name} featuring {bed}, climate control, smart TV, and luxury bath amenities.',
                    base_price=Decimal(str(price)),
                    max_guests=guests,
                    bed_type=bed,
                    size_sqm=sqm,
                    amenities=['High-Speed Wi-Fi', 'Smart TV', 'Rain Shower', 'Minibar'],
                    image_url=img,
                )
                for r_idx in range(1, 5):
                    room_num = f'{idx + 1}0{r_idx}'
                    Room.objects.create(
                        hotel=hotel,
                        room_type=rt,
                        room_number=room_num,
                        floor=idx + 1,
                        status='AVAILABLE',
                    )

            for s_name, s_cat, s_price in hdata['services']:
                HotelService.objects.create(
                    hotel=hotel,
                    name=s_name,
                    category=s_cat,
                    description=f'Curated {s_cat.lower()} experience at {hotel.name}.',
                    price=s_price,
                )

        grand_aurelia = created_hotels[0]
        azure_cliff = created_hotels[1]

        # Assign hotel memberships (strictly isolated per hotel)
        HotelMembership.objects.create(user=admin_aurelia, hotel=grand_aurelia, role=roles[Role.HOTEL_ADMIN], department='Executive', assigned_by=super_admin)
        HotelMembership.objects.create(user=manager_aurelia, hotel=grand_aurelia, role=roles[Role.HOTEL_MANAGER], department='Operations', assigned_by=admin_aurelia)
        HotelMembership.objects.create(user=desk_aurelia, hotel=grand_aurelia, role=roles[Role.RECEPTIONIST], department='Front Desk', assigned_by=admin_aurelia)
        HotelMembership.objects.create(user=staff_aurelia, hotel=grand_aurelia, role=roles[Role.HOTEL_STAFF], department='Housekeeping', assigned_by=manager_aurelia)
        HotelMembership.objects.create(user=admin_azure, hotel=azure_cliff, role=roles[Role.HOTEL_ADMIN], department='Executive', assigned_by=super_admin)

        # Sample Role Change Request (for Separation of Duties workflow)
        RoleChangeRequest.objects.create(
            requester=manager_aurelia,
            target_user=desk_aurelia,
            hotel=grand_aurelia,
            requested_role=roles[Role.HOTEL_MANAGER],
            reason='Promoting senior receptionist Hanna Girma to Assistant Operations Manager for Q1.',
            status='PENDING',
        )

        # Sample Staff Tasks
        first_room = grand_aurelia.rooms.first()
        StaffTask.objects.create(
            hotel=grand_aurelia,
            room=first_room,
            assigned_to=staff_aurelia,
            title='Prepare VIP Welcome Amenities',
            description='Place fresh fruit basket and sparkling water before guest arrival.',
            priority='HIGH',
            status='IN_PROGRESS',
        )

        # Sample Reservations & Payments
        today = timezone.now().date()
        rt_deluxe = grand_aurelia.room_types.first()
        rt_suite = grand_aurelia.room_types.last()
        res_confirmed = Reservation.objects.create(
            hotel=grand_aurelia,
            room_type=rt_deluxe,
            customer=customer,
            guest_name=customer.full_name,
            guest_email=customer.email,
            guest_phone=customer.phone,
            guest_id_number_encrypted='P98234112',
            check_in_date=today + timedelta(days=2),
            check_out_date=today + timedelta(days=5),
            num_guests=2,
            total_price=rt_deluxe.base_price * 3,
            status='CONFIRMED',
            special_requests='High floor room away from elevator.',
        )
        Payment.objects.create(
            reservation=res_confirmed,
            hotel=grand_aurelia,
            amount=res_confirmed.total_price,
            method='CARD',
            status='PAID',
            transaction_ref='TXN-' + secrets.token_hex(6).upper(),
            card_last4='4242',
            paid_at=timezone.now(),
        )

        checked_in_room = grand_aurelia.rooms.filter(room_type=rt_suite).first()
        checked_in_room.status = 'OCCUPIED'
        checked_in_room.save()
        res_checked_in = Reservation.objects.create(
            hotel=grand_aurelia,
            room_type=rt_suite,
            room=checked_in_room,
            customer=customer,
            guest_name=customer.full_name,
            guest_email=customer.email,
            guest_phone=customer.phone,
            guest_id_number_encrypted='P98234112',
            check_in_date=today - timedelta(days=1),
            check_out_date=today + timedelta(days=2),
            num_guests=2,
            total_price=rt_suite.base_price * 3,
            status='CHECKED_IN',
            checked_in_at=timezone.now() - timedelta(days=1),
        )
        Payment.objects.create(
            reservation=res_checked_in,
            hotel=grand_aurelia,
            amount=res_checked_in.total_price,
            method='CARD',
            status='PAID',
            transaction_ref='TXN-' + secrets.token_hex(6).upper(),
            card_last4='4242',
            paid_at=timezone.now() - timedelta(days=1),
        )

        Notification.objects.create(
            user=customer,
            title=f'Welcome to AureliaStay — {res_confirmed.reference_code} Confirmed',
            message=f'Your upcoming stay at {grand_aurelia.name} is confirmed.',
            category='BOOKING',
        )

        # System Config & Initial Security Records
        configs = [
            ('BACKUP_RPO_MINUTES', '15', 'Recovery Point Objective for critical reservation data'),
            ('BACKUP_RTO_MINUTES', '60', 'Recovery Time Objective for platform restoration'),
            ('LOG_RETENTION_DAYS', '365', 'Minimum audit log retention period in days'),
            ('ROLE_REVIEW_INTERVAL_DAYS', '90', 'Quarterly periodic access review interval'),
            ('SESSION_IDLE_TIMEOUT_MINUTES', '30', 'Automatic idle session expiration timeout'),
        ]
        for k, v, desc in configs:
            SystemConfig.objects.get_or_create(key=k, defaults={'value': v, 'description': desc, 'updated_by': super_admin})

        log_audit_event(
            action='PLATFORM_INITIALIZED',
            category='SYSTEM',
            status='SUCCESS',
            actor=super_admin,
            details={'hotels_seeded': len(created_hotels)},
        )
        SecurityAlert.objects.create(
            title='Routine Security Baseline Check Completed',
            description='Argon2id hashing, HttpOnly JWT cookies, CSRF protection, and hash-chained audit logging verified active.',
            severity='LOW',
            status='RESOLVED',
            resolved_by=super_admin,
            resolved_at=timezone.now(),
            resolution_note='Initial baseline verified.',
        )
        create_encrypted_backup(user=super_admin, backup_type='FULL', notes='Initial baseline encrypted snapshot')

        self.stdout.write(self.style.SUCCESS('Database seeded successfully!'))
