"use client";

import { Fragment, useEffect, useState } from "react";
import { ChevronDown, ChevronRight, ClipboardList, PackagePlus, PackageX, RefreshCw, Search } from "lucide-react";
import { RequireRole } from "@/components/RequireRole";
import { PageShell } from "@/components/PageShell";
import { ProgressTabs } from "@/components/ProgressTabs";
import { Badge, Button, Card, Input, Select, StatCard } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { TrimAssignJo, TrimAssignRow, TrimAssignView } from "@/lib/types";

const VIEWS: Record<string, [string, (j: TrimAssignJo) => boolean]> = {
  het: ["Mọi JO đang chạy", () => true],
  dang: ["JO đang may", (j) => j.trang_thai === "Đang may"],
  chua: ["JO chưa vào may", (j) => j.trang_thai === "Chưa may"],
  trong: ["JO chưa gán phụ liệu nào", (j) => j.so_ma === 0],
  moi: ["JO có phụ liệu mới add", (j) => j.moi > 0],
};
const num = (v: number | null | undefined) => (v == null ? "–" : v.toLocaleString("vi-VN", { maximumFractionDigits: 2 }));
const ddmm = (iso: string | null | undefined) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "–");
const message = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);
const lineNo = (s: string) => (/^\d+/.test(s) ? parseInt(s, 10) : 999);

const TD = "px-2 py-2 align-top";
const NUM = "text-right tabular-nums";
const TH = "whitespace-nowrap px-2 py-2 text-xs font-medium text-muted";

function ItemTable({ rows, withJo }: { rows: TrimAssignRow[]; withJo?: boolean }) {
  const head = [...(withJo ? ["Line", "JO"] : []), "Nhóm", "Mã PL", "Mô tả", "ĐVT", "Đã gán", "allocated_qty", "Tồn của mã", "Mới add"];
  return (
    <table className="w-full text-sm">
      <thead className="bg-surface-muted">
        <tr>
          {head.map((t) => (
            <th key={t} className={`${TH} ${["Đã gán", "allocated_qty", "Tồn của mã", "Mới add"].includes(t) ? "text-right" : "text-left"}`}>
              {t}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {rows.map((r) => (
          <tr key={`${r.jo}|${r.ma}|${r.loai_gan}`}>
            {withJo ? (
              <>
                <td className={TD}>{r.line || "–"}</td>
                <td className={`${TD} whitespace-nowrap font-semibold`}>{r.jo}</td>
              </>
            ) : null}
            <td className={TD}>{r.nhom}</td>
            <td className={`${TD} whitespace-nowrap font-mono text-xs`} title="AH / AS: loại gán của ERP (một mã có thể gán theo cả 2 loại)">
              {r.ma} <span className="text-muted">{r.loai_gan}</span>
            </td>
            <td className={`${TD} min-w-[14rem] max-w-[28rem] break-words text-xs text-muted`}>{r.mo_ta}</td>
            <td className={TD}>{r.dvt}</td>
            <td className={`${TD} ${NUM} font-semibold`}>{num(r.gan)}</td>
            <td className={`${TD} ${NUM}`}>{num(r.cap)}</td>
            <td className={`${TD} ${NUM}`}>{num(r.ton_ma)}</td>
            <td className={`${TD} ${NUM} whitespace-nowrap`}>{r.ngay_tang ? `+${num(r.tang)} (${ddmm(r.ngay_tang)})` : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function TrimAssignContent() {
  const [data, setData] = useState<TrimAssignView | null | undefined>(undefined);
  const [error, setError] = useState("");
  const [view, setView] = useState("het");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [items, setItems] = useState<Record<string, TrimAssignRow[]>>({});
  const [code, setCode] = useState("");
  const [found, setFound] = useState<TrimAssignRow[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .getTrimAssign()
      .then(setData)
      .catch((e) => setError(message(e, "Không tải được phụ liệu gán JO")));
  }, []);

  async function toggle(jo: string) {
    if (open === jo) return setOpen(null);
    setOpen(jo);
    if (!items[jo])
      try {
        const rows = await api.getTrimAssignJo(jo);
        setItems((m) => ({ ...m, [jo]: rows }));
      } catch (e) {
        setError(message(e, "Không tải được phụ liệu của JO này"));
      }
  }

  async function findCode() {
    if (!code.trim()) return setFound(null);
    setBusy(true);
    setError("");
    try {
      setFound(await api.searchTrimAssign(code.trim()));
    } catch (e) {
      setError(message(e, "Không tìm được"));
    } finally {
      setBusy(false);
    }
  }

  if (data === undefined || data === null)
    return (
      <PageShell title="Phụ liệu gán JO">
        <ProgressTabs />
        <Card className="p-6 text-sm text-muted">{error || (data === null ? "Chưa có dữ liệu: n8n gửi lên 2 tiếng một lần (7h - 19h)." : "Đang tải...")}</Card>
      </PageShell>
    );

  const words = q.toLowerCase().split(/\s+/);
  const jos = data.jo
    .filter((j) => VIEWS[view][1](j) && words.every((w) => `${j.jo} line ${j.line} ${j.buyer} ${j.mau} ${j.trang_thai}`.toLowerCase().includes(w)))
    .sort((a, b) => lineNo(a.line) - lineNo(b.line) || a.start.localeCompare(b.start) || a.jo.localeCompare(b.jo));
  const count = (k: string) => data.jo.filter(VIEWS[k][1]).length;

  return (
    <PageShell
      title="Phụ liệu gán JO"
      description={`Phụ liệu ERP đang gán cho các JO chưa End pack có Start sew từ 45 ngày trước tới 21 ngày tới; line, Start sew, trạng thái theo bảng tiến độ (JO chưa có trong bảng thì theo plan). ERP gán theo JO, không theo màu: JO nhiều màu thì mã gán chung cả JO. Kho chỉ báo mã còn tồn: mã đã phát hết sẽ không hiện. Đọc kho lúc ${data.luc ?? "–"}, plan ${data.plan ?? "–"}.`}
    >
      <ProgressTabs />
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="JO đang chạy" value={num(data.jo.length)} sub="theo bảng tiến độ + plan" icon={ClipboardList} />
        <StatCard label="Chưa gán gì" value={num(count("trong"))} sub="JO không có mã nào đang gán" tone="warning" icon={PackageX} />
        <StatCard label="Mới add" value={num(data.moi_add.length)} sub={`mã tăng số gán trong ${data.so_ngay_moi} ngày qua`} tone="success" icon={PackagePlus} />
        <StatCard label="Cập nhật" value={data.luc ? `${data.luc.slice(11, 16)} ${ddmm(data.luc.slice(0, 10))}` : "–"} sub="n8n đọc kho 2 tiếng/lần" icon={RefreshCw} />
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-3">
        <span className="w-full sm:w-64">
          <Select value={view} onChange={(e) => setView(e.target.value)} aria-label="Xem">
            {Object.entries(VIEWS).map(([k, [label]]) => (
              <option key={k} value={k}>
                {label} ({count(k)})
              </option>
            ))}
          </Select>
        </span>
        <span className="relative w-full sm:w-56">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Lọc JO, line, buyer, màu" aria-label="Lọc JO, line, buyer, màu" className="pl-9" />
        </span>
        <form
          className="flex w-full gap-2 sm:ml-auto sm:w-auto"
          onSubmit={(e) => {
            e.preventDefault();
            findCode();
          }}
        >
          <Input value={code} onChange={(e) => setCode(e.target.value)} placeholder="Tìm mã / mô tả phụ liệu" aria-label="Tìm mã hoặc mô tả phụ liệu" className="sm:w-64" />
          <Button size="sm" type="submit" disabled={busy}>
            <Search size={14} /> Tìm
          </Button>
        </form>
      </div>
      {error ? (
        <p role="alert" className="mb-3 text-sm text-danger">
          {error}
        </p>
      ) : null}

      {found ? (
        <Card className="mb-5 max-h-[60vh] overflow-auto p-0">
          <div className="flex items-center justify-between border-b border-border px-3 py-2 text-sm">
            <span className="font-medium">
              {found.length ? `${found.length}${found.length >= 300 ? "+" : ""} dòng gán có "${code}"` : `Không JO nào đang được gán "${code}"`}
            </span>
            <Button size="sm" variant="secondary" onClick={() => setFound(null)}>
              Đóng
            </Button>
          </div>
          {found.length ? <ItemTable rows={found} withJo /> : null}
        </Card>
      ) : null}

      {view === "moi" && data.moi_add.length ? (
        <Card className="mb-5 max-h-[50vh] overflow-auto p-0">
          <p className="border-b border-border px-3 py-2 text-sm font-medium">Phụ liệu mới add trong {data.so_ngay_moi} ngày qua</p>
          <ItemTable rows={data.moi_add} withJo />
        </Card>
      ) : null}

      {jos.length ? (
        <Card className="max-h-[70vh] overflow-auto p-0">
          <table className="w-full text-sm">
            <thead className="sticky top-0 z-10 bg-surface-muted">
              <tr>
                {["", "Line", "JO", "Màu của JO", "Start sew", "Trạng thái", "Buyer", "Số mã đang gán", "Mới add"].map((t) => (
                  <th key={t} className={`${TH} ${t.startsWith("Số") || t === "Mới add" ? "text-right" : "text-left"}`}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {jos.map((j) => (
                <Fragment key={j.jo}>
                  <tr onClick={() => toggle(j.jo)} className={`cursor-pointer hover:bg-primary-soft/40 ${j.so_ma === 0 ? "bg-warning-soft/50" : ""}`}>
                    <td className={`${TD} w-6 text-muted`}>{open === j.jo ? <ChevronDown size={15} /> : <ChevronRight size={15} />}</td>
                    <td className={TD}>
                      {j.line || "–"}
                      {j.nguon === "plan" ? (
                        <span className="block text-xs text-muted" title="JO chưa có trong bảng tiến độ: line lấy theo plan tuần">
                          theo plan
                        </span>
                      ) : null}
                    </td>
                    <td className={TD}>
                      <button type="button" className="text-left font-semibold" aria-expanded={open === j.jo}>
                        {j.jo}
                      </button>
                    </td>
                    <td className={`${TD} max-w-[18rem] text-xs`}>{j.mau || "–"}</td>
                    <td className={`${TD} whitespace-nowrap`}>{ddmm(j.start)}</td>
                    <td className={`${TD} whitespace-nowrap`}>{j.trang_thai ? <Badge tone={j.trang_thai === "Đang may" ? "primary" : "default"}>{j.trang_thai}</Badge> : "–"}</td>
                    <td className={TD}>{j.buyer}</td>
                    <td className={`${TD} ${NUM}`}>{j.so_ma ? num(j.so_ma) : <Badge tone="warning">Chưa gán</Badge>}</td>
                    <td className={`${TD} ${NUM}`}>{j.moi ? <Badge tone="success">+{j.moi} mã</Badge> : ""}</td>
                  </tr>
                  {open === j.jo ? (
                    <tr>
                      <td colSpan={9} className="bg-surface-muted/40 p-0">
                        {!items[j.jo] ? (
                          <p className="px-4 py-3 text-sm text-muted">Đang tải...</p>
                        ) : items[j.jo].length ? (
                          <ItemTable rows={items[j.jo]} />
                        ) : (
                          <p className="px-4 py-3 text-sm text-muted">ERP không gán phụ liệu nào còn tồn cho JO này (chưa add, hoặc đã phát hết).</p>
                        )}
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              ))}
            </tbody>
          </table>
        </Card>
      ) : (
        <Card className="p-6 text-sm text-muted">Không có JO nào khớp bộ lọc.</Card>
      )}
    </PageShell>
  );
}

export default function TrimAssignPage() {
  return (
    <RequireRole roles={["thu_ky", "sep", "executive", "finishing"]}>
      <TrimAssignContent />
    </RequireRole>
  );
}
