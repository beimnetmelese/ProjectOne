import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { CheckCircle2, Fingerprint, KeyRound, Mail, RefreshCw, ShieldAlert, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { createPasskeyCredential, getPasskeyAssertion, isWebAuthnSupported } from '../utils/webauthn';

const DEMO_ACCOUNTS = [
  { label: 'Super Admin', email: 'superadmin@aureliastay.com', pass: 'SuperAdmin!2026#' },
  { label: 'Hotel Admin (Grand Aurelia)', email: 'admin.aurelia@aureliastay.com', pass: 'HotelAdmin!2026#' },
  { label: 'Hotel Manager', email: 'manager.aurelia@aureliastay.com', pass: 'Manager!2026#' },
  { label: 'Receptionist', email: 'desk.aurelia@aureliastay.com', pass: 'Reception!2026#' },
  { label: 'Housekeeping Staff', email: 'staff.aurelia@aureliastay.com', pass: 'StaffMember!2026#' },
  { label: 'Customer / Guest', email: 'guest@aureliastay.com', pass: 'CustomerGuest!2026#' },
];

export const LoginPage: React.FC = () => {
  const { refreshUser } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [captcha, setCaptcha] = useState<{ challenge_token: string; image_data_url: string } | null>(null);
  const [captchaAnswer, setCaptchaAnswer] = useState('');
  const [mfaToken, setMfaToken] = useState('');
  const [mfaCode, setMfaCode] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const loadCaptcha = async () => {
    const res = await apiRequest<{ challenge_token: string; image_data_url: string }>('/api/auth/captcha/');
    setCaptcha(res);
    setCaptchaAnswer('');
  };

  useEffect(() => {
    loadCaptcha();
  }, []);

  const redirectAfterAuth = (userObj?: { is_platform_super_admin: boolean; memberships: { hotel: string | null }[] }) => {
    const isStaff =
      userObj?.is_platform_super_admin ||
      userObj?.memberships?.some((m) => m.hotel !== null);
    navigate(isStaff ? '/dashboard' : '/');
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await apiRequest<{
        mfa_required?: boolean;
        mfa_token?: string;
        user?: { is_platform_super_admin: boolean; memberships: { hotel: string | null }[] };
      }>('/api/auth/login/', {
        method: 'POST',
        body: JSON.stringify({
          email,
          password,
          captcha_token: captcha?.challenge_token || '',
          captcha_answer: captchaAnswer,
        }),
      });

      if (res.mfa_required && res.mfa_token) {
        setMfaToken(res.mfa_token);
        setLoading(false);
        return;
      }

      await refreshUser();
      redirectAfterAuth(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed.');
      loadCaptcha();
    } finally {
      setLoading(false);
    }
  };

  const handleBiometricLogin = async () => {
    if (!email.trim()) {
      setError('Enter your email address first to sign in with your passkey.');
      return;
    }
    if (!isWebAuthnSupported()) {
      setError('Biometric / WebAuthn passkeys are not supported in this browser.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      const optionsRes = await apiRequest<{
        challenge_token: string;
        publicKey: Parameters<typeof getPasskeyAssertion>[0];
      }>('/api/auth/biometric/login-options/', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });

      const assertion = await getPasskeyAssertion(optionsRes.publicKey);
      const verifyRes = await apiRequest<{
        user?: { is_platform_super_admin: boolean; memberships: { hotel: string | null }[] };
      }>('/api/auth/biometric/login-verify/', {
        method: 'POST',
        body: JSON.stringify({
          email,
          challenge_token: optionsRes.challenge_token,
          ...assertion,
        }),
      });
      await refreshUser();
      redirectAfterAuth(verifyRes.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Biometric sign-in failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleMfaVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await apiRequest('/api/auth/mfa/verify-login/', {
        method: 'POST',
        body: JSON.stringify({ mfa_token: mfaToken, code: mfaCode }),
      });
      await refreshUser();
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid MFA code.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-[calc(100vh-4rem)] items-center justify-center bg-slate-50 px-4 py-12">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-xl md:grid-cols-5">
        <div className="flex flex-col justify-between bg-slate-900 p-8 text-white md:col-span-2">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-amber-400/15 px-3 py-1 text-xs font-semibold text-amber-300">
              <ShieldCheck className="h-4 w-4" />
              Zero-Trust Auth
            </div>
            <h1 className="font-display mt-5 text-2xl font-bold">Welcome back to AureliaStay</h1>
            <p className="mt-2 text-xs leading-relaxed text-slate-300">
              Protected by Argon2id hashing, HttpOnly JWT cookies, CSRF tokens, brute-force lockout, WebAuthn
              passkeys, and TOTP MFA.
            </p>
          </div>

          <div className="mt-8">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Quick Demo Role Sign-In
            </p>
            <div className="mt-2 space-y-1.5">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(acc.pass);
                    setMfaToken('');
                  }}
                  className="block w-full rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-left text-xs text-slate-200 transition hover:bg-white/15"
                >
                  <span className="font-semibold text-amber-300">{acc.label}</span>
                  <span className="block truncate text-[10px] text-slate-400">{acc.email}</span>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="p-8 md:col-span-3">
          {!mfaToken ? (
            <form onSubmit={handleLogin} className="space-y-5">
              <div>
                <h2 className="text-2xl font-bold text-slate-900">Sign in to your account</h2>
                <p className="mt-1 text-sm text-slate-500">
                  New here?{' '}
                  <Link to="/register" className="font-semibold text-amber-700 hover:underline">
                    Create a guest account
                  </Link>
                </p>
              </div>

              {error && (
                <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <div>
                <label htmlFor="loginEmail" className="block text-sm font-medium text-slate-700">
                  Email address
                </label>
                <input
                  id="loginEmail"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <label htmlFor="loginPass" className="block text-sm font-medium text-slate-700">
                    Password
                  </label>
                  <Link to="/forgot-password" className="text-xs font-semibold text-amber-700 hover:underline">
                    Forgot password?
                  </Link>
                </div>
                <input
                  id="loginPass"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>

              {captcha && (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <div className="flex items-center justify-between">
                    <label htmlFor="loginCaptchaAns" className="text-xs font-bold text-slate-800">
                      Security Verification
                    </label>
                    <button
                      type="button"
                      onClick={loadCaptcha}
                      className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800"
                    >
                      <RefreshCw className="h-3 w-3" /> New Image
                    </button>
                  </div>
                  <div className="mt-2 flex items-center gap-3">
                    <img
                      src={captcha.image_data_url}
                      alt="Login CAPTCHA challenge"
                      className="h-12 rounded-lg border border-slate-200 bg-white"
                    />
                    <input
                      id="loginCaptchaAns"
                      type="text"
                      required
                      maxLength={6}
                      value={captchaAnswer}
                      onChange={(e) => setCaptchaAnswer(e.target.value.toUpperCase())}
                      placeholder="6 chars"
                      className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-sm uppercase tracking-widest"
                    />
                  </div>
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-xl bg-slate-900 py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50"
              >
                {loading ? 'Authenticating...' : 'Sign In'}
              </button>

              <div className="relative flex items-center py-1">
                <div className="flex-grow border-t border-slate-200" />
                <span className="mx-3 text-xs font-medium text-slate-400">or</span>
                <div className="flex-grow border-t border-slate-200" />
              </div>

              <button
                type="button"
                onClick={handleBiometricLogin}
                disabled={loading}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white py-2.5 text-sm font-semibold text-slate-800 transition hover:bg-slate-50"
              >
                <Fingerprint className="h-4 w-4 text-amber-600" />
                Sign in with Biometrics / Passkey
              </button>
            </form>
          ) : (
            <form onSubmit={handleMfaVerify} className="space-y-5">
              <div className="flex items-center gap-2 text-amber-700">
                <KeyRound className="h-6 w-6" />
                <h2 className="text-xl font-bold text-slate-900">Two-Factor Authentication</h2>
              </div>
              <p className="text-sm text-slate-600">
                Enter the 6-digit code from your authenticator app or an 8-character single-use backup code.
              </p>
              {error && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
                  {error}
                </div>
              )}
              <div>
                <label htmlFor="mfaCode" className="block text-sm font-medium text-slate-700">
                  Verification Code
                </label>
                <input
                  id="mfaCode"
                  type="text"
                  required
                  autoComplete="one-time-code"
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                  placeholder="123456"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-center text-lg font-mono tracking-widest"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-xl bg-slate-900 py-3 text-sm font-semibold text-white"
              >
                {loading ? 'Verifying...' : 'Verify & Sign In'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};

export const RegisterPage: React.FC = () => {
  const { refreshUser } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [captcha, setCaptcha] = useState<{ challenge_token: string; image_data_url: string } | null>(null);
  const [captchaAnswer, setCaptchaAnswer] = useState('');
  const [error, setError] = useState('');
  const [awaitingOtp, setAwaitingOtp] = useState(false);
  const [otp, setOtp] = useState('');
  const [resendMsg, setResendMsg] = useState('');
  const [verified, setVerified] = useState(false);
  const [loading, setLoading] = useState(false);

  // Optional post-registration TOTP & Biometric setup state
  const [qrUrl, setQrUrl] = useState('');
  const [mfaSecret, setMfaSecret] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [mfaDone, setMfaDone] = useState(false);
  const [backupCodes, setBackupCodes] = useState<string[]>([]);
  const [bioDone, setBioDone] = useState(false);
  const [setupErr, setSetupErr] = useState('');

  const loadCaptcha = async () => {
    const res = await apiRequest<{ challenge_token: string; image_data_url: string }>('/api/auth/captcha/');
    setCaptcha(res);
    setCaptchaAnswer('');
  };

  useEffect(() => {
    loadCaptcha();
  }, []);

  const checks = [
    { label: '12+ characters', ok: password.length >= 12 },
    { label: 'Uppercase & lowercase', ok: /[A-Z]/.test(password) && /[a-z]/.test(password) },
    { label: 'Digit & special char', ok: /\d/.test(password) && /[^A-Za-z0-9]/.test(password) },
  ];

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await apiRequest('/api/auth/register/', {
        method: 'POST',
        body: JSON.stringify({
          full_name: fullName,
          email,
          phone,
          password,
          captcha_token: captcha?.challenge_token || '',
          captcha_answer: captchaAnswer,
        }),
      });
      setAwaitingOtp(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed.');
      loadCaptcha();
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await apiRequest('/api/auth/verify-email/', {
        method: 'POST',
        body: JSON.stringify({ email, otp }),
      });
      await refreshUser();
      setVerified(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Verification failed.');
    } finally {
      setLoading(false);
    }
  };

  const startTotpSetup = async () => {
    setSetupErr('');
    try {
      const res = await apiRequest<{ qr_code_data_url: string; secret: string }>('/api/auth/mfa/enroll/', {
        method: 'POST',
      });
      setQrUrl(res.qr_code_data_url);
      setMfaSecret(res.secret);
    } catch (err) {
      setSetupErr(err instanceof Error ? err.message : 'Could not start TOTP enrollment.');
    }
  };

  const confirmTotpSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setSetupErr('');
    try {
      const res = await apiRequest<{ backup_codes: string[] }>('/api/auth/mfa/confirm/', {
        method: 'POST',
        body: JSON.stringify({ code: totpCode }),
      });
      setBackupCodes(res.backup_codes);
      setMfaDone(true);
      setQrUrl('');
      await refreshUser();
    } catch (err) {
      setSetupErr(err instanceof Error ? err.message : 'Invalid TOTP code.');
    }
  };

  const enrollPasskeySetup = async () => {
    setSetupErr('');
    if (!isWebAuthnSupported()) {
      setSetupErr('Biometric / WebAuthn passkeys are not supported in this browser.');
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
        body: JSON.stringify({ challenge_token: optionsRes.challenge_token, ...cred }),
      });
      setBioDone(true);
      await refreshUser();
    } catch (err) {
      setSetupErr(err instanceof Error ? err.message : 'Biometric enrollment failed.');
    }
  };

  const handleResendOtp = async () => {
    setResendMsg('');
    await apiRequest('/api/auth/resend-verification/', {
      method: 'POST',
      body: JSON.stringify({ email }),
    });
    setResendMsg('A new 6-digit verification code has been sent to your email.');
  };

  return (
    <div className="flex min-h-[calc(100vh-4rem)] items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-lg rounded-3xl border border-slate-200 bg-white p-8 shadow-xl">
        {verified ? (
          <div className="space-y-5">
            <div className="text-center">
              <CheckCircle2 className="mx-auto h-11 w-11 text-emerald-600" />
              <h2 className="mt-3 text-2xl font-bold text-slate-900">Account Verified!</h2>
              <p className="mt-1 text-sm text-slate-600">
                Optionally strengthen your account with TOTP MFA and/or Biometric Passkey login before continuing.
              </p>
            </div>

            {setupErr && <div className="rounded-xl bg-rose-50 p-3 text-xs text-rose-700">{setupErr}</div>}

            {/* Optional TOTP Setup */}
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <KeyRound className="h-5 w-5 text-amber-600" />
                  <div>
                    <p className="text-sm font-bold text-slate-900">TOTP Authenticator (Optional)</p>
                    <p className="text-xs text-slate-500">Use Google Authenticator or Authy for 2-step sign-in.</p>
                  </div>
                </div>
                {mfaDone ? (
                  <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-bold text-emerald-700">Enabled</span>
                ) : !qrUrl ? (
                  <button
                    type="button"
                    onClick={startTotpSetup}
                    className="rounded-xl bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white"
                  >
                    Configure
                  </button>
                ) : null}
              </div>

              {qrUrl && (
                <form onSubmit={confirmTotpSetup} className="mt-4 space-y-3 border-t border-slate-200 pt-4">
                  <div className="flex flex-col items-center">
                    <img src={qrUrl} alt="TOTP QR Code" className="h-36 w-36 rounded-lg border bg-white p-1.5" />
                    <p className="mt-1 font-mono text-[11px] text-slate-500">Secret: {mfaSecret}</p>
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      required
                      placeholder="6-digit code"
                      value={totpCode}
                      onChange={(e) => setTotpCode(e.target.value)}
                      className="flex-1 rounded-xl border border-slate-300 bg-white px-3 py-2 font-mono text-sm"
                    />
                    <button type="submit" className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white">
                      Verify
                    </button>
                  </div>
                </form>
              )}

              {backupCodes.length > 0 && (
                <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3">
                  <p className="text-[11px] font-bold text-amber-900">Save your backup codes:</p>
                  <div className="mt-1.5 grid grid-cols-4 gap-1.5 font-mono text-[11px] text-amber-950">
                    {backupCodes.map((c) => (
                      <span key={c} className="rounded bg-white px-1.5 py-0.5 text-center">{c}</span>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Optional Biometric Passkey Setup */}
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <Fingerprint className="h-5 w-5 text-amber-600" />
                  <div>
                    <p className="text-sm font-bold text-slate-900">Biometric / Passkey (Optional)</p>
                    <p className="text-xs text-slate-500">Sign in with Windows Hello, Touch ID, or Security Key.</p>
                  </div>
                </div>
                {bioDone ? (
                  <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-bold text-emerald-700">Enrolled</span>
                ) : (
                  <button
                    type="button"
                    onClick={enrollPasskeySetup}
                    className="rounded-xl border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
                  >
                    Configure
                  </button>
                )}
              </div>
            </div>

            <button
              type="button"
              onClick={() => navigate('/')}
              className="w-full rounded-xl bg-slate-900 py-3 text-sm font-semibold text-white hover:bg-slate-800"
            >
              {mfaDone || bioDone ? 'Continue to AureliaStay' : 'Skip for now & Continue'}
            </button>
          </div>
        ) : awaitingOtp ? (
          <form onSubmit={handleVerifyEmail} className="space-y-4">
            <div className="flex items-center gap-2 text-amber-700">
              <Mail className="h-6 w-6" />
              <h2 className="text-xl font-bold text-slate-900">Enter 6-Digit Email OTP</h2>
            </div>
            <p className="text-sm text-slate-600">
              We sent a 6-digit verification code to <strong>{email}</strong>. Enter the code below (expires in 10
              minutes):
            </p>
            {error && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
            {resendMsg && <div className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-700">{resendMsg}</div>}
            <input
              type="text"
              required
              inputMode="numeric"
              maxLength={6}
              placeholder="000000"
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
              className="w-full rounded-xl border border-slate-300 px-3 py-3 text-center font-mono text-2xl tracking-[0.5em]"
            />
            <button
              type="submit"
              disabled={loading || otp.length !== 6}
              className="w-full rounded-xl bg-emerald-600 py-3 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {loading ? 'Verifying...' : 'Verify & Activate Account'}
            </button>
            <button
              type="button"
              onClick={handleResendOtp}
              className="w-full text-center text-xs font-semibold text-slate-600 hover:text-slate-900"
            >
              Didn&apos;t receive the code? Resend OTP
            </button>
          </form>
        ) : (
          <form onSubmit={handleRegister} className="space-y-4">
            <div>
              <h2 className="text-2xl font-bold text-slate-900">Create your guest account</h2>
              <p className="mt-1 text-sm text-slate-500">Protected by strong password policy and anti-bot image CAPTCHA.</p>
            </div>
            {error && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}

            <div>
              <label htmlFor="regName" className="block text-xs font-semibold text-slate-700">
                Full Name
              </label>
              <input
                id="regName"
                type="text"
                required
                autoComplete="name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="regEmail" className="block text-xs font-semibold text-slate-700">
                  Email
                </label>
                <input
                  id="regEmail"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label htmlFor="regPhone" className="block text-xs font-semibold text-slate-700">
                  Phone (Optional)
                </label>
                <input
                  id="regPhone"
                  type="tel"
                  autoComplete="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>

            <div>
              <label htmlFor="regPass" className="block text-xs font-semibold text-slate-700">
                Password
              </label>
              <input
                id="regPass"
                type="password"
                required
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
              <div className="mt-2 flex flex-wrap gap-2">
                {checks.map((c) => (
                  <span
                    key={c.label}
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      c.ok ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'
                    }`}
                  >
                    {c.ok ? '✓ ' : ''}
                    {c.label}
                  </span>
                ))}
              </div>
            </div>

            {captcha && (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                <div className="flex items-center justify-between">
                  <label htmlFor="captchaAns" className="text-xs font-bold text-slate-800">
                    Security Verification (Enter the 6 characters)
                  </label>
                  <button
                    type="button"
                    onClick={loadCaptcha}
                    className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800"
                  >
                    <RefreshCw className="h-3 w-3" /> New Image
                  </button>
                </div>
                <div className="mt-2 flex items-center gap-3">
                  <img
                    src={captcha.image_data_url}
                    alt="CAPTCHA security challenge"
                    className="h-14 rounded-lg border border-slate-200 bg-white"
                  />
                  <input
                    id="captchaAns"
                    type="text"
                    required
                    maxLength={6}
                    value={captchaAnswer}
                    onChange={(e) => setCaptchaAnswer(e.target.value.toUpperCase())}
                    placeholder="Type characters"
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-sm uppercase tracking-widest"
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-slate-900 py-3 text-sm font-semibold text-white transition hover:bg-slate-800"
            >
              {loading ? 'Creating Account...' : 'Create Account'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [otp, setOtp] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [step, setStep] = useState<'request' | 'confirm' | 'done'>('request');
  const [error, setError] = useState('');

  const handleRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/api/auth/password-reset/request/', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });
      setStep('confirm');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed.');
    }
  };

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/api/auth/password-reset/confirm/', {
        method: 'POST',
        body: JSON.stringify({ email, otp, new_password: newPassword }),
      });
      setStep('done');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed.');
    }
  };

  return (
    <div className="flex min-h-[calc(100vh-4rem)] items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md rounded-3xl border border-slate-200 bg-white p-8 shadow-xl">
        {step === 'done' ? (
          <div className="text-center">
            <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
            <h2 className="mt-3 text-xl font-bold">Password Reset Complete</h2>
            <Link to="/login" className="mt-5 inline-block rounded-xl bg-slate-900 px-6 py-2.5 text-sm font-semibold text-white">
              Sign In
            </Link>
          </div>
        ) : step === 'confirm' ? (
          <form onSubmit={handleConfirm} className="space-y-4">
            <h2 className="text-xl font-bold">Enter 6-Digit Reset OTP</h2>
            <p className="text-xs text-slate-600">Check your email ({email}) for the 6-digit reset code.</p>
            {error && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
            <input
              type="text"
              required
              inputMode="numeric"
              maxLength={6}
              placeholder="6-digit OTP"
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-center font-mono text-lg tracking-widest"
            />
            <input
              type="password"
              required
              placeholder="New password (12+ chars, strong)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">
              Confirm Password Reset
            </button>
          </form>
        ) : (
          <form onSubmit={handleRequest} className="space-y-4">
            <h2 className="text-xl font-bold">Account Recovery</h2>
            <p className="text-sm text-slate-600">Enter your email to receive a 6-digit verification code.</p>
            {error && <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
            />
            <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white">
              Send 6-Digit Reset Code
            </button>
          </form>
        )}
      </div>
    </div>
  );
};
