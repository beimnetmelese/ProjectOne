import React, { useEffect, useState } from 'react';
import { Fingerprint, KeyRound, Laptop, ShieldCheck, Trash2 } from 'lucide-react';
import { apiRequest, unwrapList } from '../api/client';
import { Badge } from '../components/Badge';
import { useAuth } from '../context/AuthContext';
import { createPasskeyCredential, isWebAuthnSupported } from '../utils/webauthn';

interface SessionItem {
  id: string;
  ip_address: string | null;
  user_agent: string;
  created_at: string;
  last_activity_at: string;
  is_active: boolean;
}

export const AccountSecurityPage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [phone, setPhone] = useState(user?.phone || '');
  const [profileMsg, setProfileMsg] = useState('');

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [pwMsg, setPwMsg] = useState('');
  const [pwErr, setPwErr] = useState('');

  // MFA enrollment state
  const [qrUrl, setQrUrl] = useState('');
  const [mfaSecret, setMfaSecret] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [backupCodes, setBackupCodes] = useState<string[]>([]);
  const [mfaErr, setMfaErr] = useState('');

  // Sessions
  const [sessions, setSessions] = useState<SessionItem[]>([]);

  const loadSessions = async () => {
    try {
      const data = await apiRequest<SessionItem[] | { results: SessionItem[] }>('/api/auth/sessions/');
      setSessions(unwrapList(data));
    } catch {
      setSessions([]);
    }
  };

  useEffect(() => {
    if (user) {
      setFullName(user.full_name);
      setPhone(user.phone || '');
      loadSessions();
    }
  }, [user]);

  const handleProfileSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfileMsg('');
    await apiRequest('/api/auth/me/', {
      method: 'PATCH',
      body: JSON.stringify({ full_name: fullName, phone }),
    });
    await refreshUser();
    setProfileMsg('Profile updated securely.');
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg('');
    setPwErr('');
    try {
      await apiRequest('/api/auth/change-password/', {
        method: 'POST',
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setPwMsg('Password changed. All other sessions revoked.');
      setCurrentPassword('');
      setNewPassword('');
    } catch (err) {
      setPwErr(err instanceof Error ? err.message : 'Unable to update password.');
    }
  };

  const startMfaEnroll = async () => {
    setMfaErr('');
    const res = await apiRequest<{ qr_code_data_url: string; secret: string }>('/api/auth/mfa/enroll/', {
      method: 'POST',
    });
    setQrUrl(res.qr_code_data_url);
    setMfaSecret(res.secret);
  };

  const confirmMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    setMfaErr('');
    try {
      const res = await apiRequest<{ backup_codes: string[] }>('/api/auth/mfa/confirm/', {
        method: 'POST',
        body: JSON.stringify({ code: totpCode }),
      });
      setBackupCodes(res.backup_codes);
      setQrUrl('');
      await refreshUser();
    } catch (err) {
      setMfaErr(err instanceof Error ? err.message : 'Invalid TOTP code.');
    }
  };

  const [bioMsg, setBioMsg] = useState('');
  const [bioErr, setBioErr] = useState('');

  const enrollBiometric = async () => {
    setBioMsg('');
    setBioErr('');
    if (!isWebAuthnSupported()) {
      setBioErr('WebAuthn / Biometrics is not supported by this browser.');
      return;
    }
    try {
      const optionsRes = await apiRequest<{ challenge_token: string; publicKey: Parameters<typeof createPasskeyCredential>[0] }>(
        '/api/auth/biometric/register-options/',
        { method: 'POST' }
      );
      const cred = await createPasskeyCredential(optionsRes.publicKey);
      await apiRequest('/api/auth/biometric/register-verify/', {
        method: 'POST',
        body: JSON.stringify({
          challenge_token: optionsRes.challenge_token,
          ...cred,
        }),
      });
      await refreshUser();
      setBioMsg('Biometric passkey enrolled and cryptographically verified.');
    } catch (err) {
      setBioErr(err instanceof Error ? err.message : 'Biometric enrollment failed.');
    }
  };

  const revokeSession = async (id: string) => {
    await apiRequest(`/api/auth/sessions/${id}/`, { method: 'DELETE' });
    loadSessions();
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
      <h1 className="font-display text-3xl font-bold text-slate-900">Account & Security Settings</h1>
      <p className="mt-1 text-sm text-slate-600">
        Manage your personal profile, Multi-Factor Authentication (TOTP), passkeys, and active sessions.
      </p>

      <div className="mt-8 grid gap-6 md:grid-cols-2">
        {/* Profile */}
        <form onSubmit={handleProfileSave} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-bold text-slate-900">Personal Information</h2>
          <div className="mt-4 space-y-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600">Email</label>
              <input
                type="email"
                disabled
                value={user?.email || ''}
                className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-500"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600">Full Name</label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600">Phone</label>
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            {profileMsg && <p className="text-xs font-semibold text-emerald-700">{profileMsg}</p>}
            <button type="submit" className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white">
              Save Profile
            </button>
          </div>
        </form>

        {/* Password Change */}
        <form onSubmit={handleChangePassword} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-bold text-slate-900">Change Password (Argon2id)</h2>
          <div className="mt-4 space-y-3">
            {pwErr && <p className="rounded-lg bg-rose-50 p-2 text-xs text-rose-700">{pwErr}</p>}
            {pwMsg && <p className="rounded-lg bg-emerald-50 p-2 text-xs text-emerald-700">{pwMsg}</p>}
            <div>
              <label className="block text-xs font-semibold text-slate-600">Current Password</label>
              <input
                type="password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600">New Password (12+ chars)</label>
              <input
                type="password"
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button type="submit" className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white">
              Update Password
            </button>
          </div>
        </form>

        {/* MFA & Biometrics */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm md:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-100 text-amber-700">
                <KeyRound className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-slate-900">Multi-Factor Authentication (TOTP) & Passkeys</h2>
                <p className="text-xs text-slate-500">
                  Protect your account with Google Authenticator / TOTP and single-use backup codes.
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Badge label={user?.mfa_enabled ? 'TOTP Enabled' : 'TOTP Off'} tone={user?.mfa_enabled ? 'emerald' : 'amber'} />
              <Badge label={user?.biometric_enabled ? 'Passkey Enrolled' : 'No Passkey'} tone={user?.biometric_enabled ? 'emerald' : 'slate'} />
            </div>
          </div>

          <div className="mt-5 flex flex-wrap gap-3">
            {!user?.mfa_enabled && !qrUrl && (
              <button
                type="button"
                onClick={startMfaEnroll}
                className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
              >
                <ShieldCheck className="h-4 w-4" /> Enable TOTP MFA
              </button>
            )}
            {!user?.biometric_enabled && (
              <button
                type="button"
                onClick={enrollBiometric}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Fingerprint className="h-4 w-4" /> Enroll Biometric / Passkey (WebAuthn)
              </button>
            )}
          </div>
          {bioMsg && <p className="mt-2 text-xs font-semibold text-emerald-700">{bioMsg}</p>}
          {bioErr && <p className="mt-2 text-xs font-semibold text-rose-600">{bioErr}</p>}

          {qrUrl && (
            <form onSubmit={confirmMfa} className="mt-6 grid gap-6 rounded-2xl border border-slate-200 bg-slate-50 p-5 sm:grid-cols-2">
              <div className="flex flex-col items-center justify-center">
                <img src={qrUrl} alt="TOTP QR Code" className="h-44 w-44 rounded-xl border border-slate-200 bg-white p-2" />
                <p className="mt-2 font-mono text-xs text-slate-600">Secret: {mfaSecret}</p>
              </div>
              <div className="flex flex-col justify-center space-y-3">
                <p className="text-sm font-semibold text-slate-800">Scan with Authenticator App & Verify</p>
                {mfaErr && <p className="text-xs text-rose-600">{mfaErr}</p>}
                <input
                  type="text"
                  required
                  placeholder="Enter 6-digit code"
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2 font-mono text-sm"
                />
                <button type="submit" className="rounded-xl bg-emerald-600 py-2.5 text-sm font-semibold text-white">
                  Verify & Activate MFA
                </button>
              </div>
            </form>
          )}

          {backupCodes.length > 0 && (
            <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4">
              <p className="text-xs font-bold text-amber-900">Save these single-use backup codes securely:</p>
              <div className="mt-2 grid grid-cols-4 gap-2 font-mono text-xs text-amber-950">
                {backupCodes.map((c) => (
                  <span key={c} className="rounded bg-white px-2 py-1 text-center shadow-sm">
                    {c}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Active Sessions */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm md:col-span-2">
          <div className="flex items-center gap-2">
            <Laptop className="h-5 w-5 text-slate-700" />
            <h2 className="text-lg font-bold text-slate-900">Active Sessions (30-min Idle Timeout)</h2>
          </div>
          <div className="mt-4 divide-y divide-slate-100">
            {sessions.map((s) => (
              <div key={s.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs">
                <div>
                  <p className="font-semibold text-slate-800">{s.user_agent?.slice(0, 75) || 'Browser Session'}</p>
                  <p className="text-slate-500">
                    IP: {s.ip_address || '127.0.0.1'} • Last active: {new Date(s.last_activity_at).toLocaleString()}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge label={s.is_active ? 'Active' : 'Expired/Revoked'} tone={s.is_active ? 'emerald' : 'slate'} />
                  {s.is_active && (
                    <button
                      type="button"
                      onClick={() => revokeSession(s.id)}
                      className="rounded-lg p-1.5 text-rose-600 hover:bg-rose-50"
                      title="Revoke session"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
