import { useEffect, useMemo } from 'react';
import { useAuth } from '../context/AuthContext';
import { useData } from '../context/DataContext';
import { ROLES, ROLE_LABELS } from '../constants';

/**
 * The signed-in actor, resolved against live data.
 * `actor` is the { id, name, role } object passed to repository calls for the audit log.
 */
export function useCurrentUser() {
  const { session } = useAuth();
  const { db, studentById, adminById, repo } = useData();

  // Google-authenticated users are not part of the fictional seed dataset.
  // Initialize their local demo record so repository mutations can find them.
  useEffect(() => {
    if (session?.role === ROLES.STUDENT && session.accessToken && session.userId && session.email) {
      repo.ensureGoogleStudent({
        id: `google-${session.userId}`,
        name: session.name || session.email.split('@')[0],
        email: session.email,
      });
    }
  }, [session, repo]);

  return useMemo(() => {
    if (!session) return { session: null };
    if (session.role === ROLES.STUDENT) {
      const googleStudentId = session.accessToken ? `google-${session.userId}` : session.userId;
      const storedStudent = googleStudentId ? studentById.get(googleStudentId) : null;
      const student = storedStudent || (session.accessToken ? {
        id: `google-${session.userId}`, name: session.name || 'Student', email: session.email,
        roll: (session.email || '').split('@')[0].toUpperCase(), degree: '', branch: '', cgpa: '',
        semCgpa: [], class10: '', class12: '', backlogs: 0, verification: 'NOT_SUBMITTED',
        locked: false, placement: 'UNPLACED', skills: [], phone: '', defaultResumeId: null,
      } : null);
      const invite = session.inviteId ? db.invitations.find((i) => i.id === session.inviteId) : null;
      const name = student?.name || invite?.name || 'Student';
      return {
        session,
        role: ROLES.STUDENT,
        student,
        invite,
        name,
        subtitle: student ? `${student.roll} · Student` : `${invite?.entryNo || ''} · Invited`,
        actor: { id: student?.id || invite?.id, name, role: ROLES.STUDENT },
      };
    }
    // API user IDs are numeric, while the demo repository uses string IDs.
    // Resolve the signed-in admin by email first, then provide the matching demo
    // role profile so role-specific screens (e.g. SPOC company filters) still work.
    const admin = adminById.get(session.userId)
      || db.adminUsers.find((u) => u.email.toLowerCase() === (session.email || '').toLowerCase())
      || db.adminUsers.find((u) => u.role === session.role);
    return {
      session,
      role: session.role,
      admin,
      name: admin?.name || ROLE_LABELS[session.role],
      subtitle: admin?.title || ROLE_LABELS[session.role],
      actor: { id: admin?.id, name: admin?.name || ROLE_LABELS[session.role], role: session.role },
    };
  }, [session, db, studentById, adminById]);
}
