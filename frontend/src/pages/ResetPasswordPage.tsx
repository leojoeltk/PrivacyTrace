import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowLeft, KeyRound, Shield } from 'lucide-react';
import { extractApiError } from '../api/client';
import { authApi } from '../api/endpoints';

export const ResetPasswordPage: React.FC = () => {
  const [params] = useSearchParams();
  const [token, setToken] = useState(params.get('token') || '');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await authApi.resetPassword({ token: token.trim(), new_password: newPassword });
      setMessage(res.message);
      setNewPassword('');
      setConfirmPassword('');
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas px-4 py-12">
      <div className="w-full max-w-md card-panel p-8 shadow-xl">
        <div className="flex items-center gap-3 mb-6">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-500/15 text-sky-400 border border-sky-500/30">
            <Shield className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-wider text-ink">Set New Password</h1>
            <p className="text-xs text-muted">Minimum 10 characters; revokes old sessions</p>
          </div>
        </div>

        {error && (
          <div role="alert" className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-400">
            {error}
          </div>
        )}
        {message && (
          <div className="mb-4 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
            {message}{' '}
            <Link to="/login" className="underline font-semibold">
              Sign in now
            </Link>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="reset-token" className="block text-xs font-medium text-muted mb-1">
              Reset token
            </label>
            <input
              id="reset-token"
              type="text"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-xs font-mono text-ink focus:border-accent focus:outline-none"
              placeholder="ptrst_..."
            />
          </div>

          <div>
            <label htmlFor="reset-password" className="block text-xs font-medium text-muted mb-1">
              New password
            </label>
            <input
              id="reset-password"
              type="password"
              required
              minLength={10}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              placeholder="At least 10 characters"
            />
          </div>

          <div>
            <label htmlFor="reset-confirm" className="block text-xs font-medium text-muted mb-1">
              Confirm new password
            </label>
            <input
              id="reset-confirm"
              type="password"
              required
              minLength={10}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full rounded-lg border border-line bg-elevated px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              placeholder="Re-enter password"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-60 text-slate-950 font-semibold text-sm py-2.5 transition-colors"
          >
            <KeyRound className="h-4 w-4" />
            {submitting ? 'Updating password…' : 'Update password'}
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-muted">
          <Link to="/login" className="inline-flex items-center gap-1 hover:text-ink">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to sign in
          </Link>
        </p>
      </div>
    </div>
  );
};
