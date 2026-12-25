import React, { useEffect, useState } from 'react';
import { Bell, Calendar, Check, CreditCard, MapPin, XCircle } from 'lucide-react';
import { apiRequest, unwrapList } from '../api/client';
import { Badge, statusTone } from '../components/Badge';
import { Reservation } from '../types';

interface NotificationItem {
  id: string;
  title: string;
  message: string;
  category: string;
  is_read: boolean;
  created_at: string;
}

export const MyBookingsPage: React.FC = () => {
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    setLoading(true);
    try {
      const [resData, notifData] = await Promise.all([
        apiRequest<Reservation[] | { results: Reservation[] }>('/api/bookings/reservations/'),
        apiRequest<NotificationItem[] | { results: NotificationItem[] }>('/api/bookings/notifications/'),
      ]);
      setReservations(unwrapList(resData));
      setNotifications(unwrapList(notifData));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCancel = async (id: string) => {
    await apiRequest(`/api/bookings/reservations/${id}/cancel/`, { method: 'POST' });
    loadData();
  };

  const markRead = async (id: string) => {
    await apiRequest(`/api/bookings/notifications/${id}/read/`, { method: 'POST' });
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <h1 className="font-display text-3xl font-bold text-slate-900">My Reservations & Notifications</h1>
      <p className="mt-1 text-sm text-slate-600">Track upcoming stays, payment receipts, and booking updates.</p>

      <div className="mt-8 grid gap-8 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          {loading ? (
            <div className="h-48 animate-pulse rounded-2xl bg-slate-200" />
          ) : reservations.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
              <p className="text-sm text-slate-600">You have no reservations yet.</p>
            </div>
          ) : (
            reservations.map((r) => (
              <div key={r.id} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-amber-700">{r.reference_code}</span>
                      <Badge label={r.status.replace('_', ' ')} tone={statusTone(r.status)} />
                    </div>
                    <h2 className="mt-1 text-lg font-bold text-slate-900">{r.hotel_name}</h2>
                    <p className="flex items-center gap-1 text-xs text-slate-500">
                      <MapPin className="h-3.5 w-3.5" /> {r.hotel_city} • {r.room_type_name}
                      {r.room_number ? ` • Room #${r.room_number}` : ''}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-xl font-bold text-slate-900">\${r.total_price}</p>
                    <p className="inline-flex items-center gap-1 text-xs text-slate-500">
                      <CreditCard className="h-3.5 w-3.5" />
                      {r.payments[0]?.method || 'CARD'} ({r.payments[0]?.status || 'PAID'})
                    </p>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4 text-xs text-slate-600">
                  <span className="inline-flex items-center gap-1.5 font-medium">
                    <Calendar className="h-4 w-4 text-slate-400" />
                    {r.check_in_date} → {r.check_out_date} ({r.num_guests} guest{r.num_guests > 1 ? 's' : ''})
                  </span>
                  {['PENDING', 'CONFIRMED'].includes(r.status) && (
                    <button
                      type="button"
                      onClick={() => handleCancel(r.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-3 py-1.5 font-semibold text-rose-700 transition hover:bg-rose-50"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Cancel Booking
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <aside className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-2">
            <Bell className="h-5 w-5 text-amber-600" />
            <h2 className="text-lg font-bold text-slate-900">Notifications</h2>
          </div>
          <div className="mt-4 space-y-3">
            {notifications.length === 0 ? (
              <p className="text-xs text-slate-500">No notifications yet.</p>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={`rounded-xl border p-3.5 ${
                    n.is_read ? 'border-slate-100 bg-slate-50' : 'border-amber-200 bg-amber-50/50'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-xs font-bold text-slate-900">{n.title}</p>
                    {!n.is_read && (
                      <button
                        type="button"
                        onClick={() => markRead(n.id)}
                        title="Mark as read"
                        className="rounded p-1 text-amber-700 hover:bg-amber-100"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slate-600">{n.message}</p>
                </div>
              ))
            )}
          </div>
        </aside>
      </div>
    </div>
  );
};
