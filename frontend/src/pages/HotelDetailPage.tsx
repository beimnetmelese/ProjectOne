import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { BedDouble, CheckCircle2, Lock, MapPin, Phone, Shield, Star, Users } from 'lucide-react';
import { apiRequest } from '../api/client';
import { Modal } from '../components/Modal';
import { useAuth } from '../context/AuthContext';
import { Hotel, RoomType } from '../types';

export const HotelDetailPage: React.FC = () => {
  const { slug } = useParams<{ slug: string }>();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [hotel, setHotel] = useState<Hotel | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedRoomType, setSelectedRoomType] = useState<RoomType | null>(null);

  // Booking form state
  const todayStr = new Date().toISOString().split('T')[0];
  const nextDayStr = new Date(Date.now() + 86400000 * 2).toISOString().split('T')[0];
  const [checkIn, setCheckIn] = useState(todayStr);
  const [checkOut, setCheckOut] = useState(nextDayStr);
  const [numGuests, setNumGuests] = useState(1);
  const [guestName, setGuestName] = useState('');
  const [guestEmail, setGuestEmail] = useState('');
  const [guestPhone, setGuestPhone] = useState('');
  const [guestIdNumber, setGuestIdNumber] = useState('');
  const [paymentMethod, setPaymentMethod] = useState('CARD');
  const [cardLast4, setCardLast4] = useState('4242');
  const [specialRequests, setSpecialRequests] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    apiRequest<Hotel>(`/api/hotels/public/${slug}/`)
      .then(setHotel)
      .catch(() => setHotel(null))
      .finally(() => setLoading(false));
  }, [slug]);

  useEffect(() => {
    if (user) {
      setGuestName(user.full_name);
      setGuestEmail(user.email);
      setGuestPhone(user.phone || '');
    }
  }, [user]);

  const openBookingModal = (rt: RoomType) => {
    if (!user) {
      navigate('/login');
      return;
    }
    setError('');
    setSelectedRoomType(rt);
  };

  const nights = Math.max(
    1,
    Math.round((new Date(checkOut).getTime() - new Date(checkIn).getTime()) / 86400000) || 1
  );
  const estimatedTotal = selectedRoomType ? (Number(selectedRoomType.base_price) * nights).toFixed(2) : '0.00';

  const handleBook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hotel || !selectedRoomType) return;
    setSubmitting(true);
    setError('');
    try {
      await apiRequest('/api/bookings/reservations/', {
        method: 'POST',
        body: JSON.stringify({
          hotel: hotel.id,
          room_type: selectedRoomType.id,
          guest_name: guestName,
          guest_email: guestEmail,
          guest_phone: guestPhone,
          guest_id_number: guestIdNumber,
          check_in_date: checkIn,
          check_out_date: checkOut,
          num_guests: numGuests,
          special_requests: specialRequests,
          payment_method: paymentMethod,
          card_last4: paymentMethod === 'CARD' ? cardLast4 : '',
        }),
      });
      setSelectedRoomType(null);
      navigate('/my-bookings');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to complete booking.');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return <div className="mx-auto max-w-6xl p-8"><div className="h-96 animate-pulse rounded-2xl bg-slate-200" /></div>;
  }

  if (!hotel) {
    return (
      <div className="mx-auto max-w-4xl p-12 text-center">
        <h1 className="text-2xl font-bold text-slate-900">Hotel not found</h1>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 pb-16">
      {/* Banner */}
      <div className="relative h-80 bg-slate-900 sm:h-96">
        <img
          src={hotel.display_image || hotel.cover_image_url}
          alt={hotel.name}
          className="h-full w-full object-cover opacity-65"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-slate-950/90 via-slate-900/40 to-transparent" />
        <div className="absolute bottom-0 left-0 right-0 mx-auto max-w-7xl px-4 pb-8 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2 text-amber-400">
            <Star className="h-4 w-4 fill-amber-400" />
            <span className="text-sm font-semibold">{hotel.star_rating}-Star Luxury Property</span>
          </div>
          <h1 className="font-display mt-2 text-3xl font-bold text-white sm:text-5xl">{hotel.name}</h1>
          <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-slate-200">
            <span className="inline-flex items-center gap-1.5">
              <MapPin className="h-4 w-4 text-amber-400" />
              {hotel.address}, {hotel.city}, {hotel.country}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Phone className="h-4 w-4 text-amber-400" />
              {hotel.contact_phone}
            </span>
          </div>
        </div>
      </div>

      <div className="mx-auto mt-10 max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid gap-8 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-xl font-bold text-slate-900">About this property</h2>
              <p className="mt-3 leading-relaxed text-slate-600">{hotel.description}</p>
              <div className="mt-6 flex flex-wrap gap-2">
                {(hotel.amenities || []).map((a) => (
                  <span
                    key={a}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    {a}
                  </span>
                ))}
              </div>
            </section>

            <h2 className="font-display mt-10 text-2xl font-bold text-slate-900">Available Room Types</h2>
            <div className="mt-4 space-y-5">
              {(hotel.room_types || []).map((rt) => (
                <div
                  key={rt.id}
                  className="flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm sm:flex-row"
                >
                  <img
                    src={rt.image_url || hotel.cover_image_url}
                    alt={rt.name}
                    className="h-52 w-full object-cover sm:h-auto sm:w-64"
                  />
                  <div className="flex flex-1 flex-col justify-between p-6">
                    <div>
                      <div className="flex items-start justify-between gap-4">
                        <h3 className="text-lg font-bold text-slate-900">{rt.name}</h3>
                        <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                          {rt.available_rooms_count} available
                        </span>
                      </div>
                      <p className="mt-2 text-sm text-slate-600">{rt.description}</p>
                      <div className="mt-3 flex flex-wrap gap-4 text-xs font-medium text-slate-500">
                        <span className="inline-flex items-center gap-1">
                          <Users className="h-4 w-4" /> Up to {rt.max_guests} guests
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <BedDouble className="h-4 w-4" /> {rt.bed_type} • {rt.size_sqm} m²
                        </span>
                      </div>
                    </div>

                    <div className="mt-6 flex items-center justify-between border-t border-slate-100 pt-4">
                      <div>
                        <span className="text-2xl font-bold text-slate-900">\${rt.base_price}</span>
                        <span className="text-xs text-slate-500"> / night</span>
                      </div>
                      <button
                        type="button"
                        disabled={rt.available_rooms_count === 0}
                        onClick={() => openBookingModal(rt)}
                        className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-amber-600 disabled:cursor-not-allowed disabled:bg-slate-300"
                      >
                        {rt.available_rooms_count === 0 ? 'Sold Out' : 'Reserve Suite'}
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <aside className="space-y-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h3 className="text-lg font-bold text-slate-900">Concierge & Add-On Services</h3>
              <div className="mt-4 space-y-3">
                {(hotel.services || []).length === 0 ? (
                  <p className="text-sm text-slate-500">Standard complimentary concierge included.</p>
                ) : (
                  (hotel.services || []).map((svc) => (
                    <div key={svc.id} className="flex items-start justify-between rounded-xl bg-slate-50 p-3">
                      <div>
                        <p className="text-sm font-semibold text-slate-800">{svc.name}</p>
                        <p className="text-xs text-slate-500">{svc.category}</p>
                      </div>
                      <span className="text-sm font-bold text-amber-700">\${svc.price}</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5">
              <div className="flex items-center gap-2 text-emerald-800">
                <Shield className="h-5 w-5" />
                <h4 className="text-sm font-bold">Protected Booking Guarantee</h4>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-emerald-900/80">
                Guest identification numbers are encrypted at rest with AES/Fernet, and pricing is verified
                authoritatively on the server.
              </p>
            </div>
          </aside>
        </div>
      </div>

      <Modal
        open={Boolean(selectedRoomType)}
        onClose={() => setSelectedRoomType(null)}
        title={`Reserve ${selectedRoomType?.name || ''}`}
      >
        <form onSubmit={handleBook} className="space-y-4">
          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="checkIn" className="block text-xs font-semibold text-slate-700">
                Check-in Date
              </label>
              <input
                id="checkIn"
                type="date"
                required
                min={todayStr}
                value={checkIn}
                onChange={(e) => setCheckIn(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="checkOut" className="block text-xs font-semibold text-slate-700">
                Check-out Date
              </label>
              <input
                id="checkOut"
                type="date"
                required
                min={checkIn}
                value={checkOut}
                onChange={(e) => setCheckOut(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="guestName" className="block text-xs font-semibold text-slate-700">
                Guest Full Name
              </label>
              <input
                id="guestName"
                type="text"
                required
                autoComplete="name"
                value={guestName}
                onChange={(e) => setGuestName(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="numGuests" className="block text-xs font-semibold text-slate-700">
                Guests (max {selectedRoomType?.max_guests})
              </label>
              <input
                id="numGuests"
                type="number"
                min={1}
                max={selectedRoomType?.max_guests || 4}
                value={numGuests}
                onChange={(e) => setNumGuests(Number(e.target.value))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="guestEmail" className="block text-xs font-semibold text-slate-700">
                Email
              </label>
              <input
                id="guestEmail"
                type="email"
                required
                autoComplete="email"
                value={guestEmail}
                onChange={(e) => setGuestEmail(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="guestId" className="block text-xs font-semibold text-slate-700">
                Passport / National ID (Encrypted)
              </label>
              <input
                id="guestId"
                type="text"
                placeholder="Optional for check-in"
                value={guestIdNumber}
                onChange={(e) => setGuestIdNumber(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="payMethod" className="block text-xs font-semibold text-slate-700">
                Payment Method
              </label>
              <select
                id="payMethod"
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="CARD">Credit / Debit Card</option>
                <option value="MOBILE_MONEY">Mobile Money</option>
                <option value="CASH">Pay at Hotel Desk</option>
              </select>
            </div>
            {paymentMethod === 'CARD' && (
              <div>
                <label htmlFor="cardLast4" className="block text-xs font-semibold text-slate-700">
                  Card Last 4 Digits (Tokenized)
                </label>
                <input
                  id="cardLast4"
                  type="text"
                  maxLength={4}
                  value={cardLast4}
                  onChange={(e) => setCardLast4(e.target.value.replace(/\D/g, ''))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            )}
          </div>

          <div>
            <label htmlFor="specialReq" className="block text-xs font-semibold text-slate-700">
              Special Requests
            </label>
            <textarea
              id="specialReq"
              rows={2}
              value={specialRequests}
              onChange={(e) => setSpecialRequests(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex items-center justify-between rounded-xl bg-slate-900 p-4 text-white">
            <div>
              <p className="text-xs text-slate-300">{nights} night(s) • Server-verified total</p>
              <p className="text-xl font-bold">\${estimatedTotal}</p>
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-xl bg-amber-500 px-5 py-2.5 text-sm font-bold text-slate-950 transition hover:bg-amber-400 disabled:opacity-50"
            >
              <Lock className="h-4 w-4" />
              {submitting ? 'Confirming...' : 'Confirm Reservation'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
