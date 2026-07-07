import React, { useState } from 'react';
import { ArrowRight } from 'lucide-react';
import { useChat } from '../context/ChatContext';

export const AuthCard: React.FC = () => {
  const { authMode, setAuthMode, authError, setAuthError, handleAuth } = useChat();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) {
      setAuthError('Please fill out all fields.');
      return;
    }
    handleAuth(email, password);
  };

  return (
    <div className="auth-container">
      <div className="auth-card animate-fade">
        {/* Wordmark */}
        <h1 className="auth-wordmark">NyayaBot</h1>
        <p className="auth-subtitle">Indian Educational Law &mdash; Research Suite</p>

        <hr className="auth-divider" />

        {/* Error message */}
        {authError && (
          <div className="auth-error">
            <span>{authError}</span>
          </div>
        )}

        <form onSubmit={onSubmit}>
          <div className="form-group">
            <label className="form-label" htmlFor="auth-email">Email Address</label>
            <input
              id="auth-email"
              type="email"
              className="form-input"
              placeholder="you@lawfirm.in"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              className="form-input"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: '100%', marginTop: '24px', height: '48px' }}
          >
            {authMode === 'login' ? 'Access Research Suite' : 'Create Practitioner Account'}
            <ArrowRight size={16} strokeWidth={1.5} />
          </button>
        </form>

        <p className="auth-switch">
          {authMode === 'login' ? "No account?" : "Have an account?"}
          {' '}
          <button
            className="auth-switch-btn"
            onClick={() => {
              setAuthMode(authMode === 'login' ? 'register' : 'login');
              setAuthError('');
            }}
          >
            {authMode === 'login' ? 'Sign up' : 'Sign in'}
          </button>
        </p>
      </div>
    </div>
  );
};
