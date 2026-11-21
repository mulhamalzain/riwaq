import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo } from 'react';
import { apiBlob } from './api';

/** The shop logo as an object URL (M7.7g), or null when the shop has none. */
export function useLogoUrl(): string | null {
  const logo = useQuery({ queryKey: ['logo'], queryFn: () => apiBlob('/branding/logo'), staleTime: 60_000 });
  const url = useMemo(() => (logo.data ? URL.createObjectURL(logo.data) : null), [logo.data]);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);
  return url;
}
