export interface Membership {
  id: string;
  user: string;
  user_email: string;
  user_name: string;
  hotel: string | null;
  hotel_name: string | null;
  role: string;
  role_code: 'SUPER_ADMIN' | 'HOTEL_ADMIN' | 'HOTEL_MANAGER' | 'RECEPTIONIST' | 'HOTEL_STAFF' | 'CUSTOMER';
  role_name: string;
  department: string;
  is_active: boolean;
  last_reviewed_at: string | null;
  created_at: string;
  permissions: string[];
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  phone: string;
  is_active: boolean;
  is_verified: boolean;
  is_platform_super_admin: boolean;
  mfa_enabled: boolean;
  biometric_enabled: boolean;
  failed_login_attempts: number;
  locked_until: string | null;
  is_locked: boolean;
  created_at: string;
  memberships: Membership[];
}

export interface RoomType {
  id: string;
  hotel: string;
  name: string;
  description: string;
  base_price: string;
  max_guests: number;
  bed_type: string;
  size_sqm: number;
  amenities: string[];
  image_url: string;
  available_rooms_count: number;
}

export interface HotelService {
  id: string;
  hotel: string;
  name: string;
  category: string;
  description: string;
  price: string;
  is_available: boolean;
}

export interface Hotel {
  id: string;
  name: string;
  slug: string;
  description: string;
  city: string;
  country: string;
  address: string;
  star_rating: number;
  contact_email: string;
  contact_phone: string;
  cover_image_url: string;
  display_image: string;
  amenities: string[];
  approval_status: 'PENDING' | 'APPROVED' | 'SUSPENDED';
  is_active: boolean;
  min_price?: number;
  available_rooms_count?: number;
  room_types?: RoomType[];
  services?: HotelService[];
}

export interface Room {
  id: string;
  hotel: string;
  room_type: string;
  room_type_name: string;
  base_price: string;
  room_number: string;
  floor: number;
  status: 'AVAILABLE' | 'OCCUPIED' | 'CLEANING' | 'MAINTENANCE';
  is_active: boolean;
}

export interface Payment {
  id: string;
  reservation: string;
  reservation_ref: string;
  hotel: string;
  hotel_name: string;
  amount: string;
  method: string;
  status: string;
  transaction_ref: string;
  card_last4: string;
  paid_at: string | null;
  created_at: string;
}

export interface Reservation {
  id: string;
  reference_code: string;
  hotel: string;
  hotel_name: string;
  hotel_city: string;
  hotel_slug: string;
  room_type: string;
  room_type_name: string;
  room: string | null;
  room_number: string | null;
  guest_name: string;
  guest_email: string;
  guest_phone: string;
  guest_id_masked: string;
  check_in_date: string;
  check_out_date: string;
  num_guests: number;
  total_price: string;
  status: 'PENDING' | 'CONFIRMED' | 'CHECKED_IN' | 'COMPLETED' | 'CANCELLED';
  special_requests: string;
  checked_in_at: string | null;
  checked_out_at: string | null;
  created_at: string;
  payments: Payment[];
}

export interface AuditLogEntry {
  id: string;
  sequence: number;
  timestamp: string;
  actor_email: string;
  ip_address: string | null;
  hotel: string | null;
  hotel_name: string | null;
  category: string;
  action: string;
  resource_type: string;
  resource_id: string;
  status: 'SUCCESS' | 'FAILURE' | 'DENIED';
  details: Record<string, unknown>;
  previous_hash: string;
  record_hash: string;
}

export interface SecurityAlert {
  id: string;
  created_at: string;
  severity: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  title: string;
  description: string;
  hotel: string | null;
  hotel_name: string | null;
  actor_email: string;
  ip_address: string | null;
  status: 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED';
  escalated_to: string;
  resolved_by_email: string | null;
  resolved_at: string | null;
  resolution_note: string;
}

export interface BackupRecord {
  id: string;
  created_at: string;
  created_by_email: string;
  backup_type: string;
  file_name: string;
  size_bytes: number;
  sha256_checksum: string;
  is_encrypted: boolean;
  is_immutable: boolean;
  storage_location: string;
  status: 'COMPLETED' | 'VERIFIED' | 'FAILED';
  last_restored_test_at: string | null;
  notes: string;
}
