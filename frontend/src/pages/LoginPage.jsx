import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ShieldCheck, Lock, Mail, Smartphone, KeyRound, ArrowRight, AlertCircle, CheckCircle2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';

export const LoginPage = () => {
  const {
    login,
    sendOtp,
    loginWithOtp,
    requestPasswordReset,
    confirmPasswordReset,
    quickDemoLogin,
    isLoading,
  } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();

  const [mode, setMode] = useState('password'); // password, otp, reset
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [phone, setPhone] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [devOtpPreview, setDevOtpPreview] = useState(null);
  const [infoMsg, setInfoMsg] = useState(null);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    try {
      await login(email, password);
      navigate('/dashboard');
    } catch (err) {
      setError(err.message || 'Failed to login');
    }
  };

  const handleSendOtp = async (purpose) => {
    setError(null);
    setInfoMsg(null);
    setDevOtpPreview(null);
    try {
      const res = purpose === 'reset_password'
        ? await requestPasswordReset(phone)
        : await sendOtp(phone, 'login');
      setOtpSent(true);
      setInfoMsg(res.message || 'OTP sent to your mobile number.');
      if (res.dev_otp_preview) setDevOtpPreview(res.dev_otp_preview);
    } catch (err) {
      setError(err.message || 'Could not send OTP');
    }
  };

  const handleOtpLogin = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      await loginWithOtp(phone, otpCode);
      navigate('/dashboard');
    } catch (err) {
      setError(err.message || 'OTP login failed');
    }
  };

  const handlePasswordReset = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await confirmPasswordReset(phone, otpCode, newPassword);
      setInfoMsg(res.message || 'Password updated. Please sign in.');
      setMode('password');
      setOtpSent(false);
      setOtpCode('');
      setNewPassword('');
      setDevOtpPreview(null);
    } catch (err) {
      setError(err.message || 'Password reset failed');
    }
  };

  const handleDemoCitizen = async () => {
    setError(null);
    try {
      await quickDemoLogin('citizen');
      navigate('/dashboard');
    } catch (err) {
      setError(err.message || 'Demo login failed');
    }
  };

  const handleDemoAdmin = async () => {
    setError(null);
    try {
      await quickDemoLogin('admin');
      navigate('/admin');
    } catch (err) {
      setError(err.message || 'Demo admin login failed');
    }
  };

  return (
    <div className="min-h-[calc(100vh-14rem)] flex items-center justify-center p-4 py-12">
      <div className="max-w-md w-full bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8">
        <div className="text-center mb-6">
          <div className="w-10 h-10 rounded-xl bg-teal-800 text-white flex items-center justify-center mx-auto mb-3 shadow-sm">
            <ShieldCheck className="w-6 h-6 text-teal-200" />
          </div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">
            Sign In to {t.appName}
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Access your personalized schemes, applications, and AI assistant
          </p>
        </div>

        {/* Auth Mode Tabs */}
        <div className="grid grid-cols-3 gap-1 p-1 bg-slate-100 rounded-xl mb-5 text-[11px] font-semibold">
          <button
            type="button"
            onClick={() => { setMode('password'); setError(null); setInfoMsg(null); }}
            className={`py-2 rounded-lg transition-colors ${mode === 'password' ? 'bg-white text-teal-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
          >
            Password
          </button>
          <button
            type="button"
            onClick={() => { setMode('otp'); setOtpSent(false); setError(null); setInfoMsg(null); setDevOtpPreview(null); }}
            className={`py-2 rounded-lg transition-colors ${mode === 'otp' ? 'bg-white text-teal-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
          >
            Mobile OTP
          </button>
          <button
            type="button"
            onClick={() => { setMode('reset'); setOtpSent(false); setError(null); setInfoMsg(null); setDevOtpPreview(null); }}
            className={`py-2 rounded-lg transition-colors ${mode === 'reset' ? 'bg-white text-teal-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
          >
            Recover
          </button>
        </div>

        {import.meta.env.DEV && mode === 'password' && (
          <div className="mb-5 p-3.5 bg-teal-50/70 border border-teal-200 rounded-xl space-y-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-teal-900 block">
              Academic Demo One-Click Access:
            </span>
            <div className="grid grid-cols-1 gap-2">
              <button
                type="button"
                onClick={handleDemoCitizen}
                disabled={isLoading}
                className="w-full text-left px-3 py-2 bg-white rounded-lg border border-teal-200 hover:border-teal-400 hover:shadow-sm text-xs transition-all flex items-center justify-between"
              >
                <div>
                  <span className="font-bold text-slate-900 block">Rameshwar Patil (Citizen)</span>
                  <span className="text-[11px] text-slate-500">Farmer • Maharashtra • ₹1.8 Lakh</span>
                </div>
                <span className="text-[10px] font-bold text-teal-800 bg-teal-100 px-2 py-0.5 rounded">
                  1-Click Login
                </span>
              </button>

              <button
                type="button"
                onClick={handleDemoAdmin}
                disabled={isLoading}
                className="w-full text-left px-3 py-2 bg-white rounded-lg border border-slate-200 hover:border-slate-300 text-xs transition-all flex items-center justify-between"
              >
                <div>
                  <span className="font-bold text-slate-900 block">Portal Administrator</span>
                  <span className="text-[11px] text-slate-500">Government Officer • Verification Desk</span>
                </div>
                <span className="text-[10px] font-bold text-slate-700 bg-slate-100 px-2 py-0.5 rounded">
                  Admin
                </span>
              </button>
            </div>
          </div>
        )}

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2">
            <AlertCircle className="w-4 h-4 text-rose-600 flex-shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {infoMsg && (
          <div className="mb-4 p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 space-y-1">
            <div className="flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0 mt-0.5" />
              <span>{infoMsg}</span>
            </div>
            {devOtpPreview && (
              <p className="text-[11px] font-mono font-bold text-emerald-800 pl-6">
                Dev OTP Preview: {devOtpPreview}
              </p>
            )}
          </div>
        )}

        {mode === 'password' && (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                  className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={isLoading}
              className="w-full py-2.5 px-4 rounded-lg bg-teal-800 hover:bg-teal-900 text-white font-semibold text-xs shadow transition-colors flex items-center justify-center gap-1.5"
            >
              <span>{isLoading ? 'Signing In...' : 'Sign In'}</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </form>
        )}

        {mode === 'otp' && (
          <form onSubmit={handleOtpLogin} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Mobile Number</label>
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Smartphone className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="tel"
                    required
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="10-digit mobile (e.g. 9876543210)"
                    className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => handleSendOtp('login')}
                  className="px-3 py-2 text-xs font-semibold rounded-lg bg-slate-800 hover:bg-slate-900 text-white"
                >
                  {otpSent ? 'Resend' : 'Send OTP'}
                </button>
              </div>
            </div>

            {otpSent && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">6-Digit OTP</label>
                  <div className="relative">
                    <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="text"
                      required
                      maxLength={6}
                      value={otpCode}
                      onChange={(e) => setOtpCode(e.target.value)}
                      placeholder="Enter 6-digit OTP"
                      className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full py-2.5 px-4 rounded-lg bg-teal-800 hover:bg-teal-900 text-white font-semibold text-xs shadow transition-colors flex items-center justify-center gap-1.5"
                >
                  <span>{isLoading ? 'Verifying...' : 'Verify & Sign In'}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </>
            )}
          </form>
        )}

        {mode === 'reset' && (
          <form onSubmit={handlePasswordReset} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Registered Mobile Number</label>
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Smartphone className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="tel"
                    required
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="10-digit mobile number"
                    className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => handleSendOtp('reset_password')}
                  className="px-3 py-2 text-xs font-semibold rounded-lg bg-slate-800 hover:bg-slate-900 text-white"
                >
                  {otpSent ? 'Resend' : 'Send OTP'}
                </button>
              </div>
            </div>

            {otpSent && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">OTP Code</label>
                  <input
                    type="text"
                    required
                    maxLength={6}
                    value={otpCode}
                    onChange={(e) => setOtpCode(e.target.value)}
                    placeholder="6-digit OTP"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">New Password (12+ chars)</label>
                  <input
                    type="password"
                    required
                    minLength={12}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="At least 12 characters"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full py-2.5 px-4 rounded-lg bg-teal-800 hover:bg-teal-900 text-white font-semibold text-xs shadow transition-colors"
                >
                  Update Password
                </button>
              </>
            )}
          </form>
        )}

        <div className="mt-6 pt-4 border-t border-slate-100 text-center text-xs text-slate-500">
          <span>New here? </span>
          <Link to="/signup" className="font-semibold text-teal-800 hover:underline">
            Create an account
          </Link>
        </div>
      </div>
    </div>
  );
};
