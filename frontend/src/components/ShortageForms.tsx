"use client";

import { FormEvent, useEffect, useState } from "react";
import { Plus, X } from "lucide-react";
import { Badge, Button, Card, Input, Select } from "./ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import type { ShortageChange, ShortageOptions, TrimShortage } from "@/lib/types";

type Kind = "text" | "date" | "number" | "type" | "check" | "wide";
type Field = [key: keyof TrimShortage & string, label: string, kind?: Kind];
type Values = Record<string, string | boolean>;

// Same parts as the Excel file. The first one must be complete before the others open (Duy 07/12).
const GROUPS: [string, Field[]][] = [
  [
    "Fin báo thiếu",
    [
      ["ngay_bao", "Ngày báo", "date"],
      ["gio_bao", "Giờ báo PPC"],
      ["line", "Line"],
      ["jo", "JO"],
      ["mau", "Màu"],
      ["loai", "Loại PL", "type"],
      ["code", "Code PL"],
      ["sl_thieu", "SL thiếu", "number"],
      ["nguoi_bao", "Người báo"],
      ["ngay_can", "Ngày cần PL", "date"],
      ["can_luon", "Cần luôn", "check"],
    ],
  ],
  ["PPC phản hồi", [["ngay_ph", "Ngày phản hồi", "date"], ["gio_ph", "Giờ phản hồi"], ["ngay_ve", "Ngày dự kiến PL về", "date"], ["noi_dung_ph", "Nội dung phản hồi", "wide"]]],
  ["PPC add lần 1", [["ngay_add1", "Ngày add lần 1", "date"], ["gio_add1", "Giờ add lần 1"], ["sl_add1", "SL add lần 1", "number"]]],
  ["Fin kiểm lại", [["ngay_kiem", "Ngày phát hiện còn thiếu", "date"], ["sl_kiem", "SL còn thiếu", "number"]]],
  ["PPC add lần 2", [["ngay_add2", "Ngày add lần 2", "date"], ["gio_add2", "Giờ add lần 2"], ["sl_add2", "SL add lần 2", "number"]]],
  ["Kết quả", [["ngay_du", "Ngày nhận đủ PL", "date"], ["du_tay", "Đã đủ (không rõ ngày)", "check"], ["ghi_chu", "Ghi chú", "wide"]]],
];
const ALL = GROUPS.flatMap(([, fields]) => fields);
const LABEL: Record<string, string> = Object.fromEntries(ALL);
const KIND: Record<string, Kind> = Object.fromEntries(ALL.map(([k, , kind]) => [k, kind ?? "text"]));
const COMMON: Field[] = [["jo", "JO"], ["line", "Line"], ["ngay_can", "Ngày cần PL", "date"], ["can_luon", "Cần luôn", "check"], ["ngay_bao", "Ngày báo", "date"], ["gio_bao", "Giờ báo PPC"], ["nguoi_bao", "Người báo"]];
const PER_CODE: Field[] = [["mau", "Màu"], ["loai", "Loại PL", "type"], ["code", "Code PL"], ["sl_thieu", "SL thiếu", "number"], ["ghi_chu", "Ghi chú"]];
const FIRST: string[] = [...COMMON, ...PER_CODE].map(([k]) => k).filter((k) => k !== "can_luon" && k !== "ghi_chu");

const errorText = (e: unknown) => (e instanceof ApiError ? e.message : "Không lưu được, thử lại sau");
const toForm = (k: string, v: unknown): string | boolean => (KIND[k] === "check" ? !!v : v == null ? "" : String(v).replace(/\s*\r?\n\s*/g, " + "));
const toValue = (k: string, v: string | boolean) => (typeof v === "boolean" ? v : !v.trim() ? null : KIND[k] === "number" ? Number(v) : v.trim());
/** Empty cells of "Fin báo thiếu"; "Cần luôn" stands in for the date. */
const missing = (f: Values) => FIRST.filter((k) => (k === "sl_thieu" ? !(Number(f[k]) > 0) : k === "ngay_can" && f.can_luon ? false : !String(f[k] ?? "").trim()));
const names = (keys: string[]) => keys.map((k) => LABEL[k]).join(", ");
const ddmm = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

function Dialog({ label, children }: { label: string; children: React.ReactNode }) {
  // Clicking outside does not close it: half-typed data would be lost.
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-2 sm:p-4">
      <Card className="max-h-[92vh] w-full max-w-4xl overflow-auto p-4 sm:p-6">
        <div role="dialog" aria-modal="true" aria-label={label}>
          {children}
        </div>
      </Card>
    </div>
  );
}

function Cell({ field: [key, label, kind = "text"], values, types, bad, disabled, onChange }: { field: Field; values: Values; types: string[]; bad?: boolean; disabled?: boolean; onChange: (k: string, v: string | boolean) => void }) {
  const v = values[key] ?? "";
  if (kind === "check")
    return (
      <label className="flex items-center gap-2 self-end pb-2.5 text-sm">
        <input type="checkbox" checked={!!v} disabled={disabled} onChange={(e) => onChange(key, e.target.checked)} className="h-4 w-4 accent-primary" />
        {label}
      </label>
    );
  const border = bad ? "border-danger" : "";
  return (
    <label className={`block text-xs font-medium text-muted ${kind === "wide" ? "col-span-2 sm:col-span-3 lg:col-span-4" : ""}`}>
      <span className="mb-1 block">{label}</span>
      {kind === "type" ? (
        <Select value={String(v)} disabled={disabled} aria-invalid={bad} onChange={(e) => onChange(key, e.target.value)} className={`text-foreground disabled:bg-surface-muted ${border}`}>
          <option value="">Chọn</option>
          {types.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </Select>
      ) : (
        <Input
          type={kind === "date" || kind === "number" ? kind : "text"}
          min={kind === "number" ? 0 : undefined}
          step={kind === "number" ? "any" : undefined}
          list={key === "jo" ? "shortage-jos" : undefined}
          autoComplete="off"
          value={String(v)}
          disabled={disabled}
          aria-invalid={bad}
          onChange={(e) => onChange(key, e.target.value)}
          className={`text-foreground ${border}`}
        />
      )}
    </label>
  );
}

const GRID = "grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4";

/** Report one or more missing trims of one order. */
export function ReportShortage({ jo = "", line = "", mau = "", loai = "", onClose, onSaved }: { jo?: string; line?: string; mau?: string; loai?: string; onClose: () => void; onSaved: () => void }) {
  const { user } = useAuth();
  const [options, setOptions] = useState<ShortageOptions | null>(null);
  const [common, setCommon] = useState<Values>(() => ({
    jo, line, ngay_can: "", can_luon: false, ngay_bao: new Date().toLocaleDateString("sv-SE"), gio_bao: new Date().toTimeString().slice(0, 5), nguoi_bao: user?.full_name ?? "",
  }));
  const [codes, setCodes] = useState<Values[]>([{ id: "0", mau, loai, code: "", sl_thieu: "", ghi_chu: "" }]);
  const [checked, setChecked] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getShortageOptions().then(setOptions).catch((e) => setError(errorText(e)));
  }, []);

  const found = (value: string) => options?.don.filter((o) => o.jo === value.trim().toUpperCase()) ?? [];
  const hits = found(String(common.jo));
  const bad = [...new Set(codes.flatMap((c) => missing({ ...common, ...c })))];

  function change(k: string, v: string | boolean) {
    const match = k === "jo" ? found(String(v)) : [];
    setCommon({ ...common, [k]: v, ...(match.length === 1 && !common.line ? { line: match[0].line } : {}) });
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    setChecked(true);
    if (bad.length) return setError(`Chưa điền ${names(bad)}.`);
    setSaving(true);
    setError("");
    try {
      await api.createShortages(codes.map((c) => Object.fromEntries([...COMMON, ...PER_CODE].map(([k]) => [k, toValue(k, { ...common, ...c }[k])]))));
      onSaved();
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  }

  return (
    <Dialog label="Báo thiếu phụ liệu">
      <form onSubmit={save} noValidate>
        <h2 className="text-lg font-semibold">Báo thiếu phụ liệu</h2>
        <p className="mb-4 mt-1 text-sm text-muted">Điền đủ mọi ô, trừ Ghi chú. Một JO thiếu nhiều mã thì thêm dòng rồi lưu một lần. Mã không theo màu thì ghi màu là Chung.</p>
        <div className={GRID}>
          {COMMON.map((f) => (
            <Cell key={f[0]} field={f} values={common} types={[]} bad={checked && bad.includes(f[0])} onChange={change} />
          ))}
        </div>
        <datalist id="shortage-jos">
          {[...new Set(options?.don.map((o) => o.jo))].map((x) => (
            <option key={x} value={x} />
          ))}
        </datalist>
        {hits.length ? (
          <p className="mt-2 text-sm text-muted">
            {hits.map((o) => `Line ${o.line} vào may ${ddmm(o.start)}`).join("; ")}. Màu: {[...new Set(hits.flatMap((o) => o.mau))].join(", ")}
          </p>
        ) : null}
        <h3 className="mb-2 mt-5 text-sm font-semibold">Mã thiếu</h3>
        {codes.map((c, i) => (
          <div key={String(c.id)} className="mb-3 flex items-end gap-2 border-b border-border pb-3">
            <div className="grid flex-1 grid-cols-2 gap-3 sm:grid-cols-5">
              {PER_CODE.map((f) => (
                <Cell key={f[0]} field={f} values={c} types={options?.loai ?? []} bad={checked && missing({ ...common, ...c }).includes(f[0])} onChange={(k, v) => setCodes(codes.map((x, j) => (j === i ? { ...x, [k]: v } : x)))} />
              ))}
            </div>
            <Button type="button" size="sm" variant="ghost" disabled={codes.length === 1} aria-label={`Bỏ mã thứ ${i + 1}`} onClick={() => setCodes(codes.filter((_, j) => j !== i))}>
              <X size={16} />
            </Button>
          </div>
        ))}
        <Button
          type="button"
          size="sm"
          variant="secondary"
          onClick={() => {
            const last = codes[codes.length - 1];
            setCodes([...codes, { id: String(Number(last.id) + 1), mau: last.mau, loai: last.loai, code: "", sl_thieu: "", ghi_chu: "" }]);
          }}
        >
          <Plus size={14} /> Thêm mã
        </Button>
        {error ? (
          <p role="alert" className="mt-3 text-sm text-danger">
            {error}
          </p>
        ) : null}
        <div className="mt-5 flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Huỷ
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? "Đang lưu..." : "Lưu"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** One reported line: every part of the Excel row, plus who changed what. */
export function ShortageDetail({ row, types, canEdit, onClose, onSaved }: { row: TrimShortage; types: string[]; canEdit: boolean; onClose: () => void; onSaved: () => void }) {
  const [start] = useState<Values>(() => Object.fromEntries(ALL.map(([k]) => [k, toForm(k, row[k])])));
  const [values, setValues] = useState(start);
  const [history, setHistory] = useState<ShortageChange[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getShortageHistory(row.id).then(setHistory).catch(() => {});
  }, [row.id]);

  const bad = missing(values);
  // Only what was changed here is sent, so a colleague's edit of another cell is never overwritten.
  const changes = Object.fromEntries(ALL.filter(([k]) => values[k] !== start[k]).map(([k]) => [k, toValue(k, values[k])]));

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
      onSaved();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  const shown = (k: string, v: string | null) => (v == null ? "trống" : KIND[k] === "check" ? (v === "1" ? "có" : "không") : v.replace(/^(\d+)\.0$/, "$1"));

  return (
    <Dialog label={row.jo || "Chưa có JO"}>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          if (Object.keys(changes).length) run(() => api.updateShortage(row.id, changes));
          else onClose();
        }}
      >
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold">{row.jo || "Chưa có JO"}</h2>
          <Badge tone={row.muc === "do" ? "danger" : row.muc === "vang" ? "warning" : row.trang_thai === "Đủ" ? "success" : "default"}>{row.canh_bao || row.trang_thai}</Badge>
          <span className="text-sm text-muted">
            Còn thiếu {row.con_thieu.toLocaleString("vi-VN")}
            {row.so_ngay == null ? "" : `, ${row.so_ngay} ngày kể từ khi báo`}
          </span>
        </div>
        {GROUPS.map(([title, fields], i) => {
          const locked = !canEdit || (i > 0 && bad.length > 0 && !(row.tu_excel && i === GROUPS.length - 1));
          return (
            <section key={title} className="mt-5">
              <h3 className="mb-2 text-sm font-semibold">{title}</h3>
              <div className={GRID}>
                {fields.map((f) => (
                  <Cell key={f[0]} field={f} values={values} types={types} bad={canEdit && i === 0 && bad.includes(f[0])} disabled={locked} onChange={(k, v) => setValues({ ...values, [k]: v })} />
                ))}
              </div>
              {i === 0 && canEdit && bad.length ? <p className="mt-2 text-sm text-danger">Điền đủ {names(bad)} thì mới sang được phần sau.</p> : null}
            </section>
          );
        })}
        {error ? (
          <p role="alert" className="mt-3 text-sm text-danger">
            {error}
          </p>
        ) : null}
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          {canEdit ? (
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              className="mr-auto text-danger"
              onClick={() => {
                if (window.confirm("Xoá dòng này khỏi danh sách?")) run(() => api.deleteShortage(row.id));
              }}
            >
              Xoá dòng
            </Button>
          ) : null}
          <Button type="button" variant="secondary" onClick={onClose}>
            Đóng
          </Button>
          {canEdit ? (
            <Button type="submit" disabled={busy}>
              {busy ? "Đang lưu..." : "Lưu"}
            </Button>
          ) : null}
        </div>
      </form>
      <h3 className="mb-1 mt-5 text-sm font-semibold">Lịch sử sửa</h3>
      <ul className="space-y-1 text-xs text-muted">
        {history.map((h, i) => (
          <li key={i}>
            {h.luc.slice(11, 16)} {ddmm(h.luc)}, {h.ai}: {LABEL[h.truong] ?? h.truong} {shown(h.truong, h.cu)} → {shown(h.truong, h.moi)}
          </li>
        ))}
        <li>
          {row.tao_luc.slice(11, 16)} {ddmm(row.tao_luc)}, {row.tao_boi}: tạo dòng
        </li>
      </ul>
    </Dialog>
  );
}
