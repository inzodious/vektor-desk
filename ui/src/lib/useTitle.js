import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { AREAS, SETTINGS, WORKSHOP, frontOf, movedPath } from './areas.js';

export function titleFor(pathname) {
  const at = movedPath(pathname) || pathname;
  const area = frontOf(at) || [...AREAS, SETTINGS, WORKSHOP].find((a) => at === a.path || at.startsWith(`${a.path}/`));
  return area ? `${area.title} · Vektor Desk` : 'Vektor Desk';
}

export function useTitle() {
  const { pathname } = useLocation();
  useEffect(() => {
    document.title = titleFor(pathname);
    window.scrollTo(0, 0);
  }, [pathname]);
}
