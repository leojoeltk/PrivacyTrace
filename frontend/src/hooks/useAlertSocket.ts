import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { getAccessToken } from '../api/client';

export type SocketStatus = 'disconnected' | 'connected';

export function useAlertSocket(enabled: boolean): SocketStatus {
  const [status, setStatus] = useState<SocketStatus>('disconnected');
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!enabled) {
      setStatus('disconnected');
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    const customWsBase = import.meta.env.VITE_WS_BASE_URL as string | undefined;
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const base = customWsBase || `${wsProtocol}//${window.location.host}`;
    const url = `${base}/ws/alerts?token=${encodeURIComponent(token)}`;

    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      try {
        socket = new WebSocket(url);
        socket.onopen = () => {
          if (!disposed) setStatus('connected');
        };
        socket.onmessage = (event) => {
          try {
            const payload = JSON.parse(event.data) as { type?: string };
            if (payload.type === 'alert.created') {
              void queryClient.invalidateQueries({ queryKey: ['alerts'] });
              void queryClient.invalidateQueries({ queryKey: ['summary'] });
              void queryClient.invalidateQueries({ queryKey: ['websites'] });
            }
          } catch {
            // Ignore non-JSON keepalives
          }
        };
        socket.onclose = () => {
          if (!disposed) {
            setStatus('disconnected');
            reconnectTimer = setTimeout(connect, 5000);
          }
        };
        socket.onerror = () => {
          socket?.close();
        };
      } catch {
        setStatus('disconnected');
      }
    };

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [enabled, queryClient]);

  return status;
}
