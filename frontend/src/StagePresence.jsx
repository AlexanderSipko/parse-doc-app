import { useEffect, useState } from 'react';
import { Users } from 'lucide-react';
import { updatePresence } from './accessApi.js';
import { PRESENCE_POLL_MS } from './config.js';

export function useStagePresence(profile, onProfileChanged, onSessionEnded) {
  const [counts, setCounts] = useState(null);

  useEffect(() => {
    let live = true;
    let busy = false;
    async function refresh() {
      if (!live || busy || document.visibilityState !== 'visible') return;
      busy = true;
      try {
        const result = await updatePresence();
        if (!live) return;
        if (result.profile.id !== profile.id) {
          onSessionEnded();
          return;
        }
        if (JSON.stringify(result.profile) !== JSON.stringify(profile)) onProfileChanged(result.profile);
        setCounts(result);
      } catch {
        if (live) setCounts(null);
      } finally {
        busy = false;
      }
    }

    refresh();
    const timer = window.setInterval(refresh, PRESENCE_POLL_MS);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      live = false;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [profile]);

  return counts;
}

export default function StagePresence({ counts, viewing = false }) {
  const label = viewing ? 'С просмотром' : 'С правом';
  return <div className="stage-presence" title="Онлайн: приложение было открыто на видимой вкладке в последнюю минуту">
    <Users size={14} aria-hidden="true" />
    <span>{label}: <strong>{counts?.allowed ?? '—'}</strong></span>
    <span>Онлайн: <strong>{counts?.online ?? '—'}</strong></span>
  </div>;
}
