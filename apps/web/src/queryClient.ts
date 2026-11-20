import { QueryClient } from '@tanstack/react-query';

/** The one query client of the app; non-React code (e.g. the assistant store) uses it to refresh data. */
export const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });
