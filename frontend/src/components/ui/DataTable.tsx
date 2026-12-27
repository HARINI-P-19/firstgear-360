"use client";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Search } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { Empty, LoadingSkeleton } from "@/components/ui";

export type Column<T> = {
  key: string; header: ReactNode; render?: (row: T) => ReactNode; sort?: (row: T) => string | number | null;
  className?: string; align?: "left" | "right";
};
export type Filter<T> = { key: string; label: string; options: { value: string; label: string }[]; match: (row: T, value: string) => boolean };

export function SearchBar({ value, onChange, placeholder = "Search…" }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  return (
    <div className="relative w-full max-w-xs">
      <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" aria-hidden />
      <input className="input pl-8" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder} />
    </div>
  );
}

export function FilterPanel<T>({ filters, values, onChange }: { filters: Filter<T>[]; values: Record<string, string>; onChange: (k: string, v: string) => void }) {
  return (
    <div className="flex flex-wrap gap-2">
      {filters.map((f) => (
        <select key={f.key} className="input w-auto py-1.5 text-sm" value={values[f.key] ?? ""} onChange={(e) => onChange(f.key, e.target.value)} aria-label={f.label}>
          <option value="">{f.label}: all</option>
          {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      ))}
    </div>
  );
}

/** Sortable, searchable, filterable, paginated table over rows already loaded from the API. */
export function DataTable<T>({ rows, columns, search, filters = [], pageSize = 15, empty = "Nothing to show yet.", loading, rowKey, toolbar, onRowClick }: {
  rows: T[] | null; columns: Column<T>[]; search?: (row: T) => string; filters?: Filter<T>[]; pageSize?: number; empty?: ReactNode;
  loading?: boolean; rowKey: (row: T) => string | number; toolbar?: ReactNode; onRowClick?: (row: T) => void;
}) {
  const [q, setQ] = useState("");
  const [fv, setFv] = useState<Record<string, string>>({});
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [page, setPage] = useState(0);
  const view = useMemo(() => {
    let r = rows ?? [];
    if (q && search) { const s = q.toLowerCase(); r = r.filter((x) => search(x).toLowerCase().includes(s)); }
    for (const f of filters) if (fv[f.key]) r = r.filter((x) => f.match(x, fv[f.key]));
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      if (col?.sort) r = [...r].sort((a, b) => { const x = col.sort!(a), y = col.sort!(b); return (x === y ? 0 : x === null ? 1 : y === null ? -1 : x < y ? -1 : 1) * sort.dir; });
    }
    return r;
  }, [rows, q, fv, sort, search, filters, columns]);
  const pages = Math.max(1, Math.ceil(view.length / pageSize));
  const cur = Math.min(page, pages - 1);
  const shown = view.slice(cur * pageSize, cur * pageSize + pageSize);
  if (loading && rows === null) return <LoadingSkeleton rows={6} />;
  return (
    <div>
      {(search || filters.length > 0 || toolbar) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
          <div className="flex flex-1 flex-wrap items-center gap-2">
            {search && <SearchBar value={q} onChange={(v) => { setQ(v); setPage(0); }} />}
            {filters.length > 0 && <FilterPanel filters={filters} values={fv} onChange={(k, v) => { setFv({ ...fv, [k]: v }); setPage(0); }} />}
          </div>
          {toolbar}
        </div>
      )}
      {shown.length === 0 ? <Empty text={(rows?.length ?? 0) > 0 ? "No rows match these filters." : empty} /> : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100">
            <thead className="bg-slate-50/70">
              <tr>{columns.map((c) => (
                <th key={c.key} className={`th ${c.align === "right" ? "text-right" : ""}`} aria-sort={sort?.key === c.key ? (sort.dir === 1 ? "ascending" : "descending") : undefined}>
                  {c.sort ? (
                    <button className="inline-flex items-center gap-1 uppercase hover:text-slate-700" onClick={() => setSort(sort?.key === c.key ? { key: c.key, dir: sort.dir === 1 ? -1 : 1 } : { key: c.key, dir: 1 })}>
                      {c.header}{sort?.key === c.key ? (sort.dir === 1 ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />) : null}
                    </button>
                  ) : c.header}
                </th>
              ))}</tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shown.map((r) => (
                <tr key={rowKey(r)} className={onRowClick ? "cursor-pointer hover:bg-slate-50" : "hover:bg-slate-50/50"} onClick={onRowClick ? () => onRowClick(r) : undefined}>
                  {columns.map((c) => <td key={c.key} className={`td ${c.align === "right" ? "text-right" : ""} ${c.className ?? ""}`}>{c.render ? c.render(r) : (r as any)[c.key] ?? "—"}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {pages > 1 && (
        <div className="flex items-center justify-between border-t border-slate-100 px-4 py-2 text-xs text-slate-500">
          <span>{view.length} rows · page {cur + 1} of {pages}</span>
          <div className="flex gap-1">
            <button className="btn-ghost btn-sm" disabled={cur === 0} onClick={() => setPage(cur - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
            <button className="btn-ghost btn-sm" disabled={cur >= pages - 1} onClick={() => setPage(cur + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
          </div>
        </div>
      )}
    </div>
  );
}
