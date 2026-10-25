import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronDown, LogOut } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import Avatar from '../common/Avatar';

/** Authenticated account menu. Role switching is intentionally disabled. */
export default function AccountMenu({ user, statusLine, openSignal }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const { logout, session } = useAuth();
  const navigate = useNavigate();

  useEffect(() => { if (openSignal) setOpen(true); }, [openSignal]);
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const esc = (e) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc); };
  }, [open]);

  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-haspopup="menu" className="flex items-center gap-2 rounded-lg py-1 pl-2 pr-1 hover:bg-canvas">
        <div className="hidden text-right leading-tight md:block">
          <p className="text-[9px] font-semibold uppercase tracking-[0.12em] text-ink-muted">Signed in ▾</p>
          <p className="text-xs font-semibold text-ink">{user.name}</p>
          <p className="text-[10px] font-medium text-brand">{statusLine}</p>
        </div>
        <Avatar name={user.name} />
        <ChevronDown className="h-3.5 w-3.5 text-ink-muted md:hidden" aria-hidden />
      </button>
      {open && <div role="menu" className="pop-in absolute right-0 top-full z-50 mt-2 w-72 rounded-xl border border-line bg-white p-1.5 shadow-pop">
        <div className="px-2.5 pb-2 pt-1.5"><p className="text-sm font-semibold text-ink">{user.name}</p><p className="text-xs text-ink-muted">{session?.email || user.subtitle}</p></div>
        <button type="button" role="menuitem" onClick={() => { logout(); navigate('/login'); }} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] text-danger hover:bg-danger-50"><LogOut className="h-4 w-4" aria-hidden /> Log out</button>
      </div>}
    </div>
  );
}
