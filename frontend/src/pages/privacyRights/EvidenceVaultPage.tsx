import React from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Trash2 } from 'lucide-react';
import { privacyRightsApi } from '../../api/privacyRights';
import { PrivacyRightsNavTabs } from '../../components/PrivacyRightsNavTabs';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export const EvidenceVaultPage: React.FC = () => {
  const qc = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pr-vault'],
    queryFn: ({ signal }) => privacyRightsApi.vaultList(signal),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => privacyRightsApi.vaultDelete(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['pr-vault'] });
      qc.invalidateQueries({ queryKey: ['privacy-rights-overview'] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink">Encrypted Evidence Vault</h1>
        <p className="text-sm text-muted mt-1">
          Files are encrypted at rest with AES-256-GCM, automatically redacted for text formats, SHA-256 hashed, and strictly isolated to your account.
        </p>
      </div>

      <PrivacyRightsNavTabs />

      {isLoading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message="Could not load evidence vault." onRetry={() => refetch()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          title="Evidence vault is empty"
          description="Attach receipts, confirmations, or organisation responses from any Privacy Request detail page."
        />
      )}

      {data && data.items.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line text-[11px] uppercase text-muted">
              <tr>
                <th className="px-4 py-3">Title & File</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Security</th>
                <th className="px-4 py-3">Retention Until</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.items.map((ev) => (
                <tr key={ev.id} className="hover:bg-elevated/40">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-ink">{ev.title}</div>
                    <div className="text-[11px] text-muted">
                      {ev.original_filename} · {Math.max(1, Math.ceil(ev.size_bytes / 1024))} KB
                    </div>
                  </td>
                  <td className="px-4 py-3 capitalize text-muted">
                    {ev.evidence_type.replace(/_/g, ' ')}
                  </td>
                  <td className="px-4 py-3 text-[11px]">
                    <span className="rounded bg-emerald-500/15 border border-emerald-500/30 px-2 py-0.5 text-emerald-300">
                      AES-256-GCM
                    </span>
                    {ev.redaction_count > 0 && (
                      <div className="text-amber-300 mt-1">{ev.redaction_count} token(s) redacted</div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-muted">
                    {ev.retention_until ? new Date(ev.retention_until).toLocaleDateString() : 'Manual'}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                    {ev.privacy_request_id && (
                      <Link
                        to={`/privacy-rights/requests/${ev.privacy_request_id}`}
                        className="text-accent hover:underline mr-1"
                      >
                        Request
                      </Link>
                    )}
                    <button
                      onClick={() => privacyRightsApi.vaultDownload(ev.id, ev.original_filename)}
                      className="inline-flex items-center gap-1 rounded border border-line px-2 py-1 text-ink hover:bg-elevated"
                    >
                      <Download className="h-3 w-3" /> Download
                    </button>
                    <button
                      onClick={() => {
                        if (window.confirm('Permanently delete this encrypted evidence item from PRIVACYTRACE?')) {
                          delMut.mutate(ev.id);
                        }
                      }}
                      className="inline-flex items-center gap-1 rounded border border-red-500/30 bg-red-500/10 px-2 py-1 text-red-300 hover:bg-red-500/20"
                    >
                      <Trash2 className="h-3 w-3" /> Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
