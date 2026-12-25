import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  BedDouble,
  Building2,
  CalendarCheck,
  CheckCircle2,
  ClipboardList,
  Database,
  DollarSign,
  Lock,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Unlock,
  Users,
} from 'lucide-react';
import { apiRequest, unwrapList } from '../api/client';
import { Badge, statusTone } from '../components/Badge';
import { Modal } from '../components/Modal';
import { StatCard } from '../components/StatCard';
import { useAuth } from '../context/AuthContext';
import {
  AuditLogEntry,
  BackupRecord,
  Hotel,
  Membership,
  Reservation,
  Room,
  RoomType,
  SecurityAlert,
  User,
} from '../types';

interface AnalyticsData {
  hotels_count: number;
  total_rooms: number;
  occupied_rooms: number;
  occupancy_rate: number;
  total_revenue: number;
  total_reservations: number;
  status_breakdown: Record<string, number>;
  daily_trend: { date: string; bookings: number; revenue: number }[];
}

interface RoleChangeReq {
  id: string;
  requester_email: string;
  target_user_email: string;
  target_user_name: string;
  hotel_name: string;
  requested_role_code: string;
  requested_role_name: string;
  reason: string;
  status: string;
  reviewed_by_email: string | null;
}

interface StaffTaskItem {
  id: string;
  title: string;
  description: string;
  room_number: string | null;
  assigned_to_name: string | null;
  priority: string;
  status: string;
}

export const DashboardPage: React.FC = () => {
  const { user, hasPermission, primaryRoleCode } = useAuth();
  const isSuperAdmin = Boolean(user?.is_platform_super_admin);

  const tabs = [
    { id: 'overview', label: 'Overview', icon: Activity, show: isSuperAdmin || hasPermission('report.view') },
    { id: 'reservations', label: 'Reservations', icon: CalendarCheck, show: isSuperAdmin || hasPermission('reservation.view') },
    { id: 'rooms', label: 'Rooms & Types', icon: BedDouble, show: isSuperAdmin || hasPermission('hotel.view') },
    { id: 'tasks', label: 'Staff Tasks', icon: ClipboardList, show: isSuperAdmin || hasPermission('room.status_update') },
    { id: 'employees', label: 'Employees & RBAC', icon: Users, show: isSuperAdmin || hasPermission('employee.view') },
    { id: 'hotels', label: isSuperAdmin ? 'Hotels & Approvals' : 'Hotel Settings', icon: Building2, show: isSuperAdmin || hasPermission('hotel.edit') },
    { id: 'security', label: 'Security & SIEM', icon: ShieldAlert, show: isSuperAdmin || hasPermission('audit.view') },
    { id: 'backups', label: 'Backups & Users', icon: Database, show: isSuperAdmin },
  ].filter((t) => t.show);

  const [activeTab, setActiveTab] = useState(tabs[0]?.id || 'reservations');
  const [bannerMsg, setBannerMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Data states
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [roomTypes, setRoomTypes] = useState<RoomType[]>([]);
  const [tasks, setTasks] = useState<StaffTaskItem[]>([]);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [roleRequests, setRoleRequests] = useState<RoleChangeReq[]>([]);
  const [hotels, setHotels] = useState<Hotel[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [alerts, setAlerts] = useState<SecurityAlert[]>([]);
  const [backups, setBackups] = useState<BackupRecord[]>([]);
  const [platformUsers, setPlatformUsers] = useState<User[]>([]);
  const [chainResult, setChainResult] = useState<{ valid: boolean; total_records: number } | null>(null);

  // Modals
  const [empModalOpen, setEmpModalOpen] = useState(false);
  const [empEmail, setEmpEmail] = useState('');
  const [empName, setEmpName] = useState('');
  const [empRole, setEmpRole] = useState('RECEPTIONIST');
  const [empDept, setEmpDept] = useState('Front Desk');
  const [empPass, setEmpPass] = useState('');

  const [hotelModalOpen, setHotelModalOpen] = useState(false);
  const [newHotelName, setNewHotelName] = useState('');
  const [newHotelCity, setNewHotelCity] = useState('');
  const [newHotelCountry, setNewHotelCountry] = useState('');
  const [newHotelAddress, setNewHotelAddress] = useState('');
  const [newHotelDesc, setNewHotelDesc] = useState('');

  const notify = (type: 'ok' | 'err', text: string) => {
    setBannerMsg({ type, text });
    setTimeout(() => setBannerMsg(null), 5000);
  };

  const loadTabData = useCallback(async () => {
    try {
      if (activeTab === 'overview' && (isSuperAdmin || hasPermission('report.view'))) {
        const data = await apiRequest<AnalyticsData>('/api/bookings/analytics/');
        setAnalytics(data);
      }
      if (activeTab === 'reservations') {
        const data = await apiRequest<Reservation[] | { results: Reservation[] }>('/api/bookings/hotel-reservations/');
        setReservations(unwrapList(data));
      }
      if (activeTab === 'rooms') {
        const [rData, rtData] = await Promise.all([
          apiRequest<Room[] | { results: Room[] }>('/api/hotels/rooms/'),
          apiRequest<RoomType[] | { results: RoomType[] }>('/api/hotels/room-types/'),
        ]);
        setRooms(unwrapList(rData));
        setRoomTypes(unwrapList(rtData));
      }
      if (activeTab === 'tasks') {
        const data = await apiRequest<StaffTaskItem[] | { results: StaffTaskItem[] }>('/api/hotels/tasks/');
        setTasks(unwrapList(data));
      }
      if (activeTab === 'employees') {
        const [mData, reqData] = await Promise.all([
          apiRequest<Membership[] | { results: Membership[] }>('/api/auth/memberships/'),
          apiRequest<RoleChangeReq[] | { results: RoleChangeReq[] }>('/api/auth/role-requests/'),
        ]);
        setMemberships(unwrapList(mData));
        setRoleRequests(unwrapList(reqData));
      }
      if (activeTab === 'hotels') {
        const data = await apiRequest<Hotel[] | { results: Hotel[] }>('/api/hotels/manage/');
        setHotels(unwrapList(data));
      }
      if (activeTab === 'security') {
        const [lData, aData] = await Promise.all([
          apiRequest<AuditLogEntry[] | { results: AuditLogEntry[] }>('/api/security/audit-logs/'),
          apiRequest<SecurityAlert[] | { results: SecurityAlert[] }>('/api/security/alerts/'),
        ]);
        setAuditLogs(unwrapList(lData));
        setAlerts(unwrapList(aData));
      }
      if (activeTab === 'backups' && isSuperAdmin) {
        const [bData, uData] = await Promise.all([
          apiRequest<BackupRecord[] | { results: BackupRecord[] }>('/api/security/backups/'),
          apiRequest<User[] | { results: User[] }>('/api/auth/users/'),
        ]);
        setBackups(unwrapList(bData));
        setPlatformUsers(unwrapList(uData));
      }
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Failed to load data.');
    }
  }, [activeTab, isSuperAdmin, hasPermission]);

  useEffect(() => {
    loadTabData();
  }, [loadTabData]);

  const handleTransitionReservation = async (id: string, status: string) => {
    try {
      await apiRequest(`/api/bookings/reservations/${id}/transition/`, {
        method: 'POST',
        body: JSON.stringify({ status }),
      });
      notify('ok', `Reservation updated to ${status}.`);
      loadTabData();
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Action failed.');
    }
  };

  const handleRoomStatus = async (id: string, status: string) => {
    try {
      await apiRequest(`/api/hotels/rooms/${id}/`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      });
      notify('ok', 'Room status updated.');
      loadTabData();
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Update failed.');
    }
  };

  const handleTaskStatus = async (id: string, status: string) => {
    await apiRequest(`/api/hotels/tasks/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    });
    loadTabData();
  };

  const handleCreateEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const hotelId = user?.memberships.find((m) => m.hotel)?.hotel || hotels[0]?.id;
      await apiRequest('/api/auth/memberships/', {
        method: 'POST',
        body: JSON.stringify({
          hotel: hotelId,
          email: empEmail,
          full_name: empName,
          role_code: empRole,
          department: empDept,
          password: empPass,
        }),
      });
      setEmpModalOpen(false);
      setEmpEmail('');
      setEmpName('');
      setEmpPass('');
      notify('ok', 'Employee registered and assigned role.');
      loadTabData();
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Failed to register employee.');
    }
  };

  const handleReviewRoleReq = async (id: string, decision: 'APPROVED' | 'REJECTED') => {
    try {
      await apiRequest(`/api/auth/role-requests/${id}/review/`, {
        method: 'POST',
        body: JSON.stringify({ decision, review_note: `${decision} via management portal` }),
      });
      notify('ok', `Role change request ${decision.toLowerCase()}.`);
      loadTabData();
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Review blocked.');
    }
  };

  const handleApproveHotel = async (id: string, approval_status: string) => {
    await apiRequest(`/api/hotels/manage/${id}/approve/`, {
      method: 'POST',
      body: JSON.stringify({ approval_status }),
    });
    notify('ok', `Hotel status set to ${approval_status}.`);
    loadTabData();
  };

  const handleCreateHotel = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest('/api/hotels/manage/', {
        method: 'POST',
        body: JSON.stringify({
          name: newHotelName,
          city: newHotelCity,
          country: newHotelCountry,
          address: newHotelAddress,
          description: newHotelDesc,
          star_rating: 4,
          contact_email: `info@${newHotelName.toLowerCase().replace(/\s+/g, '')}.com`,
          contact_phone: '+251-11-555-0100',
          cover_image_url: 'https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=1200&q=80',
          amenities: ['Wi-Fi', '24/7 Concierge', 'Restaurant'],
        }),
      });
      setHotelModalOpen(false);
      notify('ok', 'Hotel registered.');
      loadTabData();
    } catch (err) {
      notify('err', err instanceof Error ? err.message : 'Failed to create hotel.');
    }
  };

  const handleVerifyChain = async () => {
    const res = await apiRequest<{ valid: boolean; total_records: number }>('/api/security/audit-logs/verify-chain/');
    setChainResult(res);
    notify(res.valid ? 'ok' : 'err', res.valid ? `Hash chain verified (${res.total_records} records intact).` : 'Hash chain integrity violation detected!');
  };

  const handleResolveAlert = async (id: string) => {
    await apiRequest(`/api/security/alerts/${id}/resolve/`, {
      method: 'POST',
      body: JSON.stringify({ status: 'RESOLVED', resolution_note: 'Reviewed and mitigated by administrator.' }),
    });
    notify('ok', 'Security alert resolved.');
    loadTabData();
  };

  const handleCreateBackup = async () => {
    await apiRequest('/api/security/backups/', {
      method: 'POST',
      body: JSON.stringify({ backup_type: 'FULL', notes: 'Manual encrypted snapshot from Security Console' }),
    });
    notify('ok', 'Encrypted immutable backup created.');
    loadTabData();
  };

  const handleVerifyBackup = async (id: string) => {
    const res = await apiRequest<{ valid: boolean; record_count?: number; error?: string }>(
      `/api/security/backups/${id}/verify/`,
      { method: 'POST' }
    );
    notify(res.valid ? 'ok' : 'err', res.valid ? `Restore test passed (${res.record_count} records decrypted & verified).` : res.error || 'Verification failed.');
    loadTabData();
  };

  const handleUnlockUser = async (id: string) => {
    await apiRequest(`/api/auth/users/${id}/unlock/`, { method: 'POST' });
    notify('ok', 'User account unlocked.');
    loadTabData();
  };

  const activeHotelName =
    isSuperAdmin
      ? 'Platform-Wide Oversight'
      : user?.memberships.find((m) => m.hotel)?.hotel_name || 'Assigned Hotel';

  return (
    <div className="min-h-screen bg-slate-50 pb-16">
      {/* Top Header */}
      <div className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <Badge label={primaryRoleCode?.replace('_', ' ') || 'STAFF'} tone="indigo" />
                <span className="text-xs font-medium text-slate-500">Isolated Tenant: {activeHotelName}</span>
              </div>
              <h1 className="font-display mt-1 text-2xl font-bold text-slate-900 sm:text-3xl">
                Operations & Security Console
              </h1>
            </div>
          </div>

          <div className="mt-6 flex gap-1.5 overflow-x-auto pb-1">
            {tabs.map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setActiveTab(t.id)}
                  className={`inline-flex shrink-0 items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
                    activeTab === t.id
                      ? 'bg-slate-900 text-white shadow-sm'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {t.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <div className="mx-auto mt-8 max-w-7xl px-4 sm:px-6 lg:px-8">
        {bannerMsg && (
          <div
            className={`mb-6 flex items-center gap-2 rounded-xl border px-4 py-3 text-sm font-medium ${
              bannerMsg.type === 'ok'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : 'border-rose-200 bg-rose-50 text-rose-800'
            }`}
          >
            {bannerMsg.type === 'ok' ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
            {bannerMsg.text}
          </div>
        )}

        {/* OVERVIEW TAB */}
        {activeTab === 'overview' && analytics && (
          <div className="space-y-8">
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard label="Total Revenue" value={`$${analytics.total_revenue.toLocaleString()}`} icon={DollarSign} />
              <StatCard
                label="Occupancy Rate"
                value={`${analytics.occupancy_rate}%`}
                subtext={`${analytics.occupied_rooms} / ${analytics.total_rooms} rooms occupied`}
                icon={BedDouble}
              />
              <StatCard label="Total Reservations" value={analytics.total_reservations} icon={CalendarCheck} />
              <StatCard label="Managed Properties" value={analytics.hotels_count} icon={Building2} />
            </div>

            <div className="grid gap-6 lg:grid-cols-3">
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
                <h2 className="text-base font-bold text-slate-900">7-Day Booking Activity</h2>
                <div className="mt-6 flex h-44 items-end gap-3">
                  {analytics.daily_trend.map((d) => {
                    const maxB = Math.max(1, ...analytics.daily_trend.map((x) => x.bookings));
                    const heightPct = Math.max(12, Math.round((d.bookings / maxB) * 100));
                    return (
                      <div key={d.date} className="flex flex-1 flex-col items-center gap-2">
                        <span className="text-xs font-bold text-slate-700">{d.bookings}</span>
                        <div className="w-full rounded-t-lg bg-slate-900 transition-all" style={{ height: `${heightPct}%` }} />
                        <span className="text-[11px] text-slate-500">{d.date}</span>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <h2 className="text-base font-bold text-slate-900">Reservation Breakdown</h2>
                <div className="mt-4 space-y-3">
                  {Object.entries(analytics.status_breakdown).map(([st, cnt]) => (
                    <div key={st} className="flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2.5">
                      <Badge label={st.replace('_', ' ')} tone={statusTone(st)} />
                      <span className="text-sm font-bold text-slate-900">{cnt}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* RESERVATIONS TAB */}
        {activeTab === 'reservations' && (
          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-100 px-6 py-4">
              <h2 className="text-lg font-bold text-slate-900">Hotel Reservations & Front Desk</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-6 py-3">Reference</th>
                    <th className="px-6 py-3">Guest (Masked ID)</th>
                    <th className="px-6 py-3">Room Type</th>
                    <th className="px-6 py-3">Dates</th>
                    <th className="px-6 py-3">Total</th>
                    <th className="px-6 py-3">Status</th>
                    <th className="px-6 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {reservations.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50/70">
                      <td className="px-6 py-4 font-mono text-xs font-bold text-amber-700">{r.reference_code}</td>
                      <td className="px-6 py-4">
                        <p className="font-semibold text-slate-900">{r.guest_name}</p>
                        <p className="text-xs text-slate-500">
                          {r.guest_email} {r.guest_id_masked ? `• ID: ${r.guest_id_masked}` : ''}
                        </p>
                      </td>
                      <td className="px-6 py-4 text-xs">
                        {r.room_type_name}
                        {r.room_number && <span className="block font-semibold text-slate-700">Room #{r.room_number}</span>}
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-600">
                        {r.check_in_date} → {r.check_out_date}
                      </td>
                      <td className="px-6 py-4 font-semibold">\${r.total_price}</td>
                      <td className="px-6 py-4">
                        <Badge label={r.status.replace('_', ' ')} tone={statusTone(r.status)} />
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex flex-wrap gap-1.5">
                          {r.status === 'PENDING' && (
                            <button
                              type="button"
                              onClick={() => handleTransitionReservation(r.id, 'CONFIRMED')}
                              className="rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white"
                            >
                              Confirm
                            </button>
                          )}
                          {['PENDING', 'CONFIRMED'].includes(r.status) && (
                            <button
                              type="button"
                              onClick={() => handleTransitionReservation(r.id, 'CHECKED_IN')}
                              className="rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-semibold text-white"
                            >
                              Check In
                            </button>
                          )}
                          {r.status === 'CHECKED_IN' && (
                            <button
                              type="button"
                              onClick={() => handleTransitionReservation(r.id, 'COMPLETED')}
                              className="rounded-lg bg-sky-600 px-2.5 py-1 text-xs font-semibold text-white"
                            >
                              Check Out
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* ROOMS TAB */}
        {activeTab === 'rooms' && (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-3">
              {roomTypes.map((rt) => (
                <div key={rt.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h3 className="font-bold text-slate-900">{rt.name}</h3>
                  <p className="mt-1 text-xs text-slate-500">{rt.bed_type} • Max {rt.max_guests} guests</p>
                  <p className="mt-3 text-xl font-bold text-amber-700">\${rt.base_price} / night</p>
                </div>
              ))}
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {rooms.map((rm) => (
                <div key={rm.id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex items-center justify-between">
                    <span className="text-lg font-bold text-slate-900">Room #{rm.room_number}</span>
                    <Badge label={rm.status} tone={statusTone(rm.status)} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500">{rm.room_type_name} • Floor {rm.floor}</p>
                  {hasPermission('room.status_update') && (
                    <select
                      value={rm.status}
                      onChange={(e) => handleRoomStatus(rm.id, e.target.value)}
                      className="mt-3 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                    >
                      <option value="AVAILABLE">Available</option>
                      <option value="OCCUPIED">Occupied</option>
                      <option value="CLEANING">Cleaning</option>
                      <option value="MAINTENANCE">Maintenance</option>
                    </select>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* STAFF TASKS TAB */}
        {activeTab === 'tasks' && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-lg font-bold text-slate-900">Assigned Operational Tasks</h2>
            <div className="mt-4 space-y-3">
              {tasks.map((t) => (
                <div key={t.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge label={t.priority} tone={statusTone(t.priority)} />
                      <span className="font-semibold text-slate-900">{t.title}</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {t.room_number ? `Room #${t.room_number} • ` : ''}{t.description}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge label={t.status} tone={statusTone(t.status)} />
                    {t.status !== 'COMPLETED' && (
                      <button
                        type="button"
                        onClick={() => handleTaskStatus(t.id, 'COMPLETED')}
                        className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Mark Done
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* EMPLOYEES & RBAC TAB */}
        {activeTab === 'employees' && (
          <div className="space-y-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-slate-900">Hotel Staff & Role Assignments</h2>
                {hasPermission('employee.manage') && (
                  <button
                    type="button"
                    onClick={() => setEmpModalOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
                  >
                    <Plus className="h-4 w-4" /> Register Employee
                  </button>
                )}
              </div>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">Employee</th>
                      <th className="px-4 py-2.5">Hotel</th>
                      <th className="px-4 py-2.5">Role</th>
                      <th className="px-4 py-2.5">Department</th>
                      <th className="px-4 py-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {memberships.map((m) => (
                      <tr key={m.id}>
                        <td className="px-4 py-3">
                          <p className="font-semibold text-slate-900">{m.user_name}</p>
                          <p className="text-xs text-slate-500">{m.user_email}</p>
                        </td>
                        <td className="px-4 py-3 text-xs">{m.hotel_name || 'Platform'}</td>
                        <td className="px-4 py-3"><Badge label={m.role_name} tone="indigo" /></td>
                        <td className="px-4 py-3 text-xs text-slate-600">{m.department || '—'}</td>
                        <td className="px-4 py-3">
                          <Badge label={m.is_active ? 'Active' : 'Revoked'} tone={m.is_active ? 'emerald' : 'rose'} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-bold text-slate-900">
                Dynamic Role Change Requests (Separation of Duties Enforced)
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                No user can approve their own request or a role change targeting themselves.
              </p>
              <div className="mt-4 space-y-3">
                {roleRequests.map((req) => (
                  <div key={req.id} className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 p-4">
                    <div>
                      <p className="text-sm font-bold text-slate-900">
                        {req.target_user_name} → {req.requested_role_name}
                      </p>
                      <p className="text-xs text-slate-500">
                        Requested by {req.requester_email} • {req.reason}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge label={req.status} tone={statusTone(req.status)} />
                      {req.status === 'PENDING' && hasPermission('role.approve') && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleReviewRoleReq(req.id, 'APPROVED')}
                            className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => handleReviewRoleReq(req.id, 'REJECTED')}
                            className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white"
                          >
                            Reject
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* HOTELS TAB */}
        {activeTab === 'hotels' && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-slate-900">Registered Hotels</h2>
              {isSuperAdmin && (
                <button
                  type="button"
                  onClick={() => setHotelModalOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
                >
                  <Plus className="h-4 w-4" /> Register Hotel
                </button>
              )}
            </div>
            <div className="mt-4 space-y-3">
              {hotels.map((h) => (
                <div key={h.id} className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 p-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-bold text-slate-900">{h.name}</h3>
                      <Badge label={h.approval_status} tone={statusTone(h.approval_status)} />
                    </div>
                    <p className="text-xs text-slate-500">{h.city}, {h.country} • {h.contact_email}</p>
                  </div>
                  {isSuperAdmin && (
                    <div className="flex gap-2">
                      {h.approval_status !== 'APPROVED' && (
                        <button
                          type="button"
                          onClick={() => handleApproveHotel(h.id, 'APPROVED')}
                          className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white"
                        >
                          Approve
                        </button>
                      )}
                      {h.approval_status !== 'SUSPENDED' && (
                        <button
                          type="button"
                          onClick={() => handleApproveHotel(h.id, 'SUSPENDED')}
                          className="rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-semibold text-rose-700"
                        >
                          Suspend
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* SECURITY & SIEM TAB */}
        {activeTab === 'security' && (
          <div className="space-y-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">Security Alerts & Escalations</h2>
                  <p className="text-xs text-slate-500">Automated alerts for brute-force lockouts, SoD violations, and cross-hotel blocks.</p>
                </div>
                {isSuperAdmin && (
                  <button
                    type="button"
                    onClick={handleVerifyChain}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
                  >
                    <ShieldCheck className="h-4 w-4 text-amber-400" />
                    Verify Audit Hash Chain
                  </button>
                )}
              </div>

              {chainResult && (
                <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-semibold text-emerald-800">
                  Cryptographic Chain Status: {chainResult.valid ? 'VALID (Tamper-Free)' : 'BROKEN'} • {chainResult.total_records} logs verified.
                </div>
              )}

              <div className="mt-4 space-y-3">
                {alerts.map((al) => (
                  <div key={al.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-4">
                    <div>
                      <div className="flex items-center gap-2">
                        <Badge label={al.severity} tone={statusTone(al.severity)} />
                        <Badge label={al.status} tone={statusTone(al.status)} />
                        <span className="text-sm font-bold text-slate-900">{al.title}</span>
                      </div>
                      <p className="mt-1 text-xs text-slate-600">{al.description}</p>
                    </div>
                    {al.status !== 'RESOLVED' && (
                      <button
                        type="button"
                        onClick={() => handleResolveAlert(al.id)}
                        className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Resolve Alert
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
              <div className="border-b border-slate-100 px-6 py-4">
                <h2 className="text-lg font-bold text-slate-900">Tamper-Evident Audit Trail (Hash-Chained & Encrypted)</h2>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">#</th>
                      <th className="px-4 py-3">Timestamp</th>
                      <th className="px-4 py-3">Actor</th>
                      <th className="px-4 py-3">Action</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Record Hash</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {auditLogs.slice(0, 25).map((log) => (
                      <tr key={log.id}>
                        <td className="px-4 py-2.5 font-mono">{log.sequence}</td>
                        <td className="px-4 py-2.5 text-slate-500">{new Date(log.timestamp).toLocaleString()}</td>
                        <td className="px-4 py-2.5 font-medium">{log.actor_email}</td>
                        <td className="px-4 py-2.5 font-semibold text-slate-800">{log.action}</td>
                        <td className="px-4 py-2.5"><Badge label={log.status} tone={statusTone(log.status)} /></td>
                        <td className="px-4 py-2.5 font-mono text-[10px] text-slate-400">{log.record_hash.slice(0, 16)}...</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* BACKUPS & USERS TAB (SUPER ADMIN) */}
        {activeTab === 'backups' && isSuperAdmin && (
          <div className="space-y-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">Encrypted Immutable Backups (3-2-1 Vault)</h2>
                  <p className="text-xs text-slate-500">Fernet-encrypted snapshots with SHA-256 integrity verification.</p>
                </div>
                <button
                  type="button"
                  onClick={handleCreateBackup}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
                >
                  <Lock className="h-4 w-4 text-amber-400" /> Create Encrypted Backup
                </button>
              </div>
              <div className="mt-4 space-y-3">
                {backups.map((b) => (
                  <div key={b.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-4 text-xs">
                    <div>
                      <p className="font-mono font-bold text-slate-900">{b.file_name}</p>
                      <p className="text-slate-500">
                        {(b.size_bytes / 1024).toFixed(1)} KB • SHA-256: {b.sha256_checksum.slice(0, 18)}...
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge label={b.status} tone={statusTone(b.status)} />
                      <button
                        type="button"
                        onClick={() => handleVerifyBackup(b.id)}
                        className="rounded-lg border border-slate-300 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        Test Restore
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-bold text-slate-900">Platform Users & Account Lockouts</h2>
              <div className="mt-4 divide-y divide-slate-100">
                {platformUsers.map((u) => (
                  <div key={u.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs">
                    <div>
                      <p className="font-semibold text-slate-900">{u.full_name} ({u.email})</p>
                      <p className="text-slate-500">
                        MFA: {u.mfa_enabled ? 'Enabled' : 'Off'} • Failed attempts: {u.failed_login_attempts}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge label={u.is_locked ? 'LOCKED' : u.is_verified ? 'Verified' : 'Unverified'} tone={u.is_locked ? 'rose' : 'emerald'} />
                      {u.is_locked && (
                        <button
                          type="button"
                          onClick={() => handleUnlockUser(u.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 font-semibold text-slate-950"
                        >
                          <Unlock className="h-3.5 w-3.5" /> Unlock
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Register Employee Modal */}
      <Modal open={empModalOpen} onClose={() => setEmpModalOpen(false)} title="Register Hotel Employee">
        <form onSubmit={handleCreateEmployee} className="space-y-3">
          <input type="text" required placeholder="Full Name" value={empName} onChange={(e) => setEmpName(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          <input type="email" required placeholder="Work Email" value={empEmail} onChange={(e) => setEmpEmail(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          <select value={empRole} onChange={(e) => setEmpRole(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm">
            <option value="HOTEL_MANAGER">Hotel Manager</option>
            <option value="RECEPTIONIST">Receptionist</option>
            <option value="HOTEL_STAFF">Hotel Staff</option>
            <option value="HOTEL_ADMIN">Hotel General Administrator</option>
          </select>
          <input type="text" placeholder="Department" value={empDept} onChange={(e) => setEmpDept(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          <input type="password" required placeholder="Initial Password (12+ chars, strong)" value={empPass} onChange={(e) => setEmpPass(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">Create & Assign Role</button>
        </form>
      </Modal>

      {/* Register Hotel Modal */}
      <Modal open={hotelModalOpen} onClose={() => setHotelModalOpen(false)} title="Register New Hotel">
        <form onSubmit={handleCreateHotel} className="space-y-3">
          <input type="text" required placeholder="Hotel Name" value={newHotelName} onChange={(e) => setNewHotelName(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          <div className="grid grid-cols-2 gap-2">
            <input type="text" required placeholder="City" value={newHotelCity} onChange={(e) => setNewHotelCity(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
            <input type="text" required placeholder="Country" value={newHotelCountry} onChange={(e) => setNewHotelCountry(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          </div>
          <input type="text" required placeholder="Street Address" value={newHotelAddress} onChange={(e) => setNewHotelAddress(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          <textarea required rows={3} placeholder="Description" value={newHotelDesc} onChange={(e) => setNewHotelDesc(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">Create Hotel</button>
        </form>
      </Modal>
    </div>
  );
};
