import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Building2, LogOut, Menu, ShieldCheck, User as UserIcon, X } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export const Navbar: React.FC = () => {
  const { user, logout, primaryRoleCode } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  const isStaffOrAdmin =
    user &&
    (user.is_platform_super_admin ||
      ['HOTEL_ADMIN', 'HOTEL_MANAGER', 'RECEPTIONIST', 'HOTEL_STAFF'].includes(primaryRoleCode || ''));

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const navLinkClass = (path: string) =>
    `rounded-lg px-3 py-2 text-sm font-medium transition ${
      location.pathname === path
        ? 'bg-slate-900 text-white'
        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
    }`;

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-amber-400 shadow-sm">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <span className="font-display text-xl font-bold tracking-tight text-slate-900">
              Aurelia<span className="text-amber-600">Stay</span>
            </span>
          </div>
        </Link>

        <nav className="hidden items-center gap-2 md:flex">
          <Link to="/" className={navLinkClass('/')}>
            Discover Hotels
          </Link>
          {user && (
            <Link to="/my-bookings" className={navLinkClass('/my-bookings')}>
              My Bookings
            </Link>
          )}
          {isStaffOrAdmin && (
            <Link to="/dashboard" className={navLinkClass('/dashboard')}>
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-4 w-4 text-amber-500" />
                {user?.is_platform_super_admin ? 'Platform & Security' : 'Hotel Portal'}
              </span>
            </Link>
          )}
          {user && (
            <Link to="/account" className={navLinkClass('/account')}>
              Account & MFA
            </Link>
          )}
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          {user ? (
            <>
              <div className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5">
                <UserIcon className="h-4 w-4 text-slate-500" />
                <span className="text-xs font-semibold text-slate-800">{user.full_name}</span>
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-800">
                  {primaryRoleCode?.replace('_', ' ')}
                </span>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:bg-rose-50 hover:text-rose-700"
              >
                <LogOut className="h-4 w-4" />
                Sign out
              </button>
            </>
          ) : (
            <>
              <Link
                to="/login"
                className="rounded-lg px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
              >
                Sign in
              </Link>
              <Link
                to="/register"
                className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800"
              >
                Create Account
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen(!mobileOpen)}
          className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden"
          aria-label="Toggle menu"
        >
          {mobileOpen ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="border-t border-slate-200 bg-white px-4 py-4 md:hidden">
          <div className="flex flex-col gap-2">
            <Link to="/" onClick={() => setMobileOpen(false)} className={navLinkClass('/')}>
              Discover Hotels
            </Link>
            {user && (
              <Link to="/my-bookings" onClick={() => setMobileOpen(false)} className={navLinkClass('/my-bookings')}>
                My Bookings
              </Link>
            )}
            {isStaffOrAdmin && (
              <Link to="/dashboard" onClick={() => setMobileOpen(false)} className={navLinkClass('/dashboard')}>
                Management Portal
              </Link>
            )}
            {user && (
              <Link to="/account" onClick={() => setMobileOpen(false)} className={navLinkClass('/account')}>
                Account & Security
              </Link>
            )}
            {user ? (
              <button
                type="button"
                onClick={handleLogout}
                className="mt-2 flex items-center justify-center gap-2 rounded-xl bg-rose-50 px-4 py-2.5 text-sm font-semibold text-rose-700"
              >
                <LogOut className="h-4 w-4" /> Sign out
              </button>
            ) : (
              <div className="mt-2 flex gap-2">
                <Link
                  to="/login"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 rounded-xl border border-slate-200 py-2 text-center text-sm font-semibold text-slate-700"
                >
                  Sign in
                </Link>
                <Link
                  to="/register"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 rounded-xl bg-slate-900 py-2 text-center text-sm font-semibold text-white"
                >
                  Register
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
