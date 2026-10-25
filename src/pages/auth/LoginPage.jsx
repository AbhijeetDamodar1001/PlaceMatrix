import { useEffect, useRef, useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { GraduationCap, ShieldCheck, Briefcase, Landmark, Info, LogIn } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { ROLE_HOME } from '../../constants/permissions';
import { Logo } from '../../components/layout/Sidebar';

const ICONS = [GraduationCap, ShieldCheck, Briefcase, Landmark];
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

export default function LoginPage() {
  const { session, loginWithGoogle } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const buttonRef = useRef(null);
  const [authError, setAuthError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return;
    let cancelled = false;
    const render = () => {
      if (cancelled || !window.google?.accounts?.id || !buttonRef.current) return;
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: async (response) => {
          setBusy(true); setAuthError('');
          const result = await loginWithGoogle(response.credential, true);
          setBusy(false);
          if (!result.ok) { setAuthError(result.error); return; }
          toast.success('Signed in', `Welcome to PlaceMatrix, ${result.session.name}.`);
          const from = location.state?.from;
          const home = ROLE_HOME[result.session.role] || '/student/dashboard';
          const isStudentPath = from?.startsWith('/student/');
          const isAdminPath = from?.startsWith('/admin/');
          navigate((result.session.role === 'STUDENT' ? isStudentPath : isAdminPath) ? from : home, { replace: true });
        },
        auto_select: false,
        itp_support: true,
      });
      buttonRef.current.innerHTML = '';
      window.google.accounts.id.renderButton(buttonRef.current, { theme: 'outline', size: 'large', shape: 'rect', text: 'continue_with', width: 320, logo_alignment: 'left' });
    };
    if (window.google?.accounts?.id) { render(); return () => { cancelled = true; }; }
    const existing = document.querySelector('script[data-google-identity]');
    if (existing) { existing.addEventListener('load', render); return () => { cancelled = true; existing.removeEventListener('load', render); }; }
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client'; script.async = true; script.defer = true; script.dataset.googleIdentity = 'true';
    script.onload = render; script.onerror = () => setAuthError('Google sign-in could not load. Check your internet connection and OAuth setup.');
    document.head.appendChild(script);
    return () => { cancelled = true; script.onload = null; };
  }, [loginWithGoogle, location.state, navigate, toast]);

  if (session) return <Navigate to={ROLE_HOME[session.role] || '/student/dashboard'} replace />;

  return (
    <div className="flex min-h-screen flex-col bg-canvas lg:flex-row">
      <section className="relative hidden w-[44%] flex-col justify-between overflow-hidden bg-navy p-10 text-white lg:flex">
        <Logo />
        <div className="relative z-10 max-w-md">
          <p className="eyebrow !text-white/50">Campus Placement Management</p>
          <h1 className="mt-3 text-3xl font-bold leading-tight">One verified record. Every drive. Full audit trail.</h1>
          <p className="mt-4 text-sm leading-relaxed text-white/65">Students apply with a faculty-verified profile, SPOCs run their drives, and CCPC governs deadlines, verification and policy locks from a single desk.</p>
          <ul className="mt-8 grid grid-cols-2 gap-3 text-[13px]">
            {[[ICONS[0], 'Student Portal', 'Opportunities and applications'], [ICONS[1], 'Verification', 'Faculty review workflow'], [ICONS[2], 'SPOC Desk', 'Company drives and roster'], [ICONS[3], 'Governance', 'CCPC administration']].map(([Icon, title, desc]) => <li key={title} className="rounded-lg border border-white/10 bg-white/[0.04] p-3"><Icon className="mb-2 h-4 w-4"/><p className="font-semibold">{title}</p><p className="mt-0.5 text-[11.5px] text-white/55">{desc}</p></li>)}
          </ul>
        </div>
        <p className="relative z-10 text-[11px] text-white/40">PlaceMatrix · IIT Ropar Google sign-in</p>
        <div className="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full bg-brand/25 blur-3xl" aria-hidden />
      </section>
      <section className="flex flex-1 items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <div className="mb-8 lg:hidden"><Logo dark={false} /></div>
          <div className="mb-5 inline-flex h-12 w-12 items-center justify-center rounded-xl bg-brand-50 text-brand"><LogIn className="h-6 w-6"/></div>
          <h2 className="text-2xl font-bold text-ink">Sign in to PlaceMatrix</h2>
          <p className="mt-2 text-sm text-ink-muted">Use your official IIT Ropar Google account to continue.</p>
          <div className="mt-7 flex min-h-[48px] items-center justify-center">
            {GOOGLE_CLIENT_ID ? <div ref={buttonRef} className="min-h-[42px]" /> : <div className="w-full rounded-lg border border-line bg-white p-4 text-sm text-ink-muted">Google OAuth is not configured yet. Add <code>VITE_GOOGLE_CLIENT_ID</code> to the frontend <code>.env</code> file.</div>}
          </div>
          {busy && <p className="mt-3 text-center text-sm text-ink-muted">Verifying your IIT Ropar account…</p>}
          {authError && <p className="mt-4 rounded-lg border border-danger/20 bg-danger-50 px-3 py-2 text-sm text-danger" role="alert">{authError}</p>}
          <div className="mt-7 flex items-start gap-2 rounded-lg bg-white p-4 text-xs leading-relaxed text-ink-muted ring-1 ring-line">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden />
            <p><strong className="text-ink">Restricted access.</strong> Only verified Google accounts ending in <code className="mono">@iitrpr.ac.in</code> are accepted. Access roles are assigned by the backend; admin roles must be configured by the project administrator.</p>
          </div>
          <p className="mt-5 text-center text-xs text-ink-muted">Having trouble? Confirm the Google OAuth client ID and authorized JavaScript origin in Google Cloud Console.</p>
        </div>
      </section>
    </div>
  );
}
