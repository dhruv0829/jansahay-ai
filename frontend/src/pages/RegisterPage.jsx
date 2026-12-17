import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ShieldCheck, User, Mail, Lock, Smartphone, KeyRound, ArrowRight, AlertCircle, CheckCircle2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export const RegisterPage = () => {
  const { register, sendOtp, registerWithMobile, isLoading } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState('email'); // email, mobile
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [phone, setPhone] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [devOtpPreview, setDevOtpPreview] = useState(null);
  const [infoMsg, setInfoMsg] = useState(null);
  const [error, setError] = useState(null);

  const handleEmailRegister = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      await register(email, password, fullName, phone.trim() || null);
      navigate('/onboarding');
    } catch (err) {
      setError(err.message || 'Registration failed');
    }
  };

  const handleSendMobileOtp = async () => {
    setError(null);
    setInfoMsg(null);
    setDevOtpPreview(null);
    try {
      const res = await sendOtp(phone, 'register');
      setOtpSent(true);
      setInfoMsg(res.message || 'OTP sent to your mobile number.');
      if (res.dev_otp_preview) setDevOtpPreview(res.dev_otp_preview);
    } catch (err) {
      setError(err.message || 'Failed to send OTP');
    }
  };

  const handleMobileRegister = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      await registerWithMobile(fullName, phone, otpCode, email.trim() || null, password || null);
      navigate('/onboarding');
    } catch (err) {
      setError(err.message || 'Mobile registration failed');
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
            Create Citizen Account
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            Register to unlock personalized government scheme recommendations
          </p>
        </div>

        <div className="grid grid-cols-2 gap-1 p-1 bg-slate-100 rounded-xl mb-5 text-xs font-semibold">
          <button
            type="button"
            onClick={() => { setMode('email'); setError(null); setInfoMsg(null); }}
            className={`py-2 rounded-lg transition-colors ${mode === 'email' ? 'bg-white text-teal-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
          >
            Email & Password
          </button>
          <button
            type="button"
            onClick={() => { setMode('mobile'); setError(null); setInfoMsg(null); }}
            className={`py-2 rounded-lg transition-colors ${mode === 'mobile' ? 'bg-white text-teal-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
          >
            Mobile + OTP
          </button>
        </div>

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

        <form onSubmit={mode === 'email' ? handleEmailRegister : handleMobileRegister} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Full Legal Name</label>
            <div className="relative">
              <User className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Rameshwar Patil"
                className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
              />
            </div>
          </div>

          {mode === 'mobile' ? (
            <>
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
                    onClick={handleSendMobileOtp}
                    className="px-3 py-2 text-xs font-semibold rounded-lg bg-slate-800 hover:bg-slate-900 text-white"
                  >
                    {otpSent ? 'Resend' : 'Send OTP'}
                  </button>
                </div>
              </div>

              {otpSent && (
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">OTP Code</label>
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
              )}
            </>
          ) : (
            <>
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
                    minLength={12}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 12 characters"
                    className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-700"
                  />
                </div>
              </div>
            </>
          )}

          <button
            type="submit"
            disabled={isLoading || (mode === 'mobile' && !otpSent)}
            className="w-full py-2.5 px-4 rounded-lg bg-teal-800 hover:bg-teal-900 disabled:opacity-50 text-white font-semibold text-xs shadow transition-colors flex items-center justify-center gap-1.5"
          >
            <span>{isLoading ? 'Creating Account...' : 'Continue to Onboarding'}</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </form>

        <div className="mt-6 pt-4 border-t border-slate-100 text-center text-xs text-slate-500">
          <span>Already registered? </span>
          <Link to="/login" className="font-semibold text-teal-800 hover:underline">
            Sign in here
          </Link>
        </div>
      </div>
    </div>
  );
};
