"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, ClipboardList, Download, PackageCheck, Plus, Search, TriangleAlert, Upload } from "lucide-react";
import { RequireRole } from "@/components/RequireRole";
import { PageShell } from "@/components/PageShell";
import { ProgressTabs } from "@/components/ProgressTabs";
import { ReportShortage, ShortageDetail } from "@/components/ShortageForms";
import { Badge, Button, Card, Input, Select, StatCard } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { ShortageStockHint, ShortageView, TrimShortage } from "@/lib/types";

const VIEWS: Record<string, [string, (r: TrimShortage) => boolean]> = {
  mo: ["Chưa đủ", (r) => r.trang_thai !== "Đủ" && !r.don_xong],
  gap: ["Cần xử lý", (r) => !!r.muc && !r.don_xong],
  xong: ["Đơn đã End pack, chưa chốt", (r) => r.trang_thai !== "Đủ" && r.don_xong],
  du: ["Đã đủ", (r) => r.trang_thai === "Đủ"],
  het: ["Tất cả", () => true],
};
const ORDER = { do: 0, vang: 1, "": 2 };
const num = (v: number | null) => (v == null ? "–" : v.toLocaleString("vi-VN"));
const ddmm = (iso: string | null) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "–");
const message = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

const TD = "px-2 py-2 align-top";
const NUM = "text-right tabular-nums";

function ShortageContent() {
  const [data, setData] = useState<ShortageView | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [view, setView] = useState("mo");
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [who, setWho] = useState("");
  const [picked, setPicked] = useState<TrimShortage | null>(null);
  const [reporting, setReporting] = useState(false);
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);

  const load = useCallback(
    () =>
      api
        .getShortages()
        .then((d) => {
          setData(d);
          setError("");
        })
        .catch((e) => setError(message(e, "Không tải được danh sách phụ liệu thiếu"))),
    [],
  );
  useEffect(() => {
    load();
  }, [load]);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setError("");
    setNote("");
    try {
      setNote(await action());
    } catch (e) {
      setError(message(e, "Chưa làm được, thử lại sau"));
    } finally {
      setBusy(false);
    }
  }

  const saved = (text: string) => {
    setPicked(null);
    setReporting(false);
    setNote(text);
    load();
  };

  if (!data)
    return (
      <PageShell title="Theo dõi phụ liệu thiếu - báo PPC add / Trim shortage tracking - PPC replenishment">
        <ProgressTabs />
        <Card className="p-6 text-sm text-muted">{error || "Đang tải..."}</Card>
      </PageShell>
    );

  const count = (k: string) => data.rows.filter(VIEWS[k][1]).length;
  const words = q.toLowerCase().split(/\s+/);
  const rows = data.rows
    .filter((r) => {
      const text = [r.jo, `line ${r.line}`, r.mau, r.code, r.ghi_chu, r.noi_dung_ph].join(" ").toLowerCase();
      return VIEWS[view][1](r) && (!type || r.loai === type) && (!who || r.nguoi_bao === who) && words.every((w) => text.includes(w));
    })
    .sort((a, b) => ORDER[a.muc] - ORDER[b.muc] || (a.muc ? (a.ngay_can ?? "").localeCompare(b.ngay_can ?? "") : 0) || (b.ngay_bao ?? "").localeCompare(a.ngay_bao ?? "") || b.id - a.id);
  const people = [...new Set(data.rows.map((r) => r.nguoi_bao))].filter((x): x is string => !!x).sort((a, b) => a.localeCompare(b, "vi"));

  return (
    <PageShell
      title="Theo dõi phụ liệu thiếu - báo PPC add / Trim shortage tracking - PPC replenishment"
      description="Phụ liệu thiếu gấp, ảnh hưởng đến tiến độ của chuyền / Urgent trim shortages affecting line progress. Đỏ / Red: cần trong 1 ngày tới hoặc đã quá hạn. Vàng / Yellow: dự kiến về sát hoặc trễ ngày cần."
    >
      <ProgressTabs />
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Cần gấp" value={num(data.rows.filter((r) => r.muc === "do" && !r.don_xong).length)} sub="dòng đỏ, đơn chưa pack xong" tone="danger" icon={TriangleAlert} />
        <StatCard label="Chưa đủ" value={num(count("mo"))} sub="đơn chưa pack xong" tone="warning" icon={ClipboardList} />
        <StatCard label="Chờ chốt" value={num(count("xong"))} sub="đơn đã End pack, kiểm lại rồi bấm Nhận đủ" icon={PackageCheck} />
        <StatCard label="Đã đủ" value={num(count("du"))} sub={`trong ${num(data.rows.length)} dòng đã báo`} tone="success" icon={CheckCircle2} />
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
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm JO, line, code" aria-label="Tìm JO, line, code" className="pl-9" />
        </span>
        <span className="w-36">
          <Select value={type} onChange={(e) => setType(e.target.value)} aria-label="Loại phụ liệu">
            <option value="">Mọi loại</option>
            {data.loai.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </Select>
        </span>
        <span className="w-44">
          <Select value={who} onChange={(e) => setWho(e.target.value)} aria-label="Người báo">
            <option value="">Mọi người báo</option>
            {people.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </Select>
        </span>
        <span className="flex flex-wrap gap-2 sm:ml-auto">
          {data.can_edit ? (
            <>
              <input
                ref={file}
                type="file"
                accept=".xlsx"
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (f)
                    run(async () => {
                      const r = await api.importShortages(f);
                      await load();
                      return `Đọc ${r.doc} dòng: ${r.moi} dòng mới, ${r.da_co} dòng đã có từ trước.`;
                    });
                }}
              />
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => file.current?.click()}>
                <Upload size={14} /> Nhập từ Excel
              </Button>
            </>
          ) : null}
          <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(async () => (await api.downloadShortagesExcel(), ""))}>
            <Download size={14} /> Xuất Excel
          </Button>
          {data.can_edit ? (
            <Button size="sm" onClick={() => setReporting(true)}>
              <Plus size={14} /> Báo thiếu
            </Button>
          ) : null}
        </span>
      </div>
      {error ? (
        <p role="alert" className="mb-3 text-sm text-danger">
          {error}
        </p>
      ) : null}
      {note ? (
        <p role="status" className="mb-3 text-sm text-success">
          {note}
        </p>
      ) : null}

      {rows.length ? (
        <Card className="max-h-[70vh] overflow-auto p-0">
          <table className="w-full text-sm">
            <thead className="sticky top-0 z-10 bg-surface-muted">
              <tr>
                {["Ngày báo", "Line", "JO", "Màu", "Loại", "Code PL", "Thiếu", "Còn thiếu", "Người báo", "Ngày cần", "PPC phản hồi", "Dự kiến về", "Trạng thái"].map((t) => (
                  <th key={t} className={`whitespace-nowrap px-2 py-2 text-xs font-medium text-muted ${t === "Thiếu" || t === "Còn thiếu" ? "text-right" : "text-left"}`}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rows.map((r) => (
                <tr key={r.id} onClick={() => setPicked(r)} className={`cursor-pointer hover:bg-primary-soft/40 ${r.muc === "do" ? "bg-danger-soft/50" : r.muc === "vang" ? "bg-warning-soft/50" : ""}`}>
                  <td className={TD}>{ddmm(r.ngay_bao)}</td>
                  <td className={TD}>{r.line || "–"}</td>
                  <td className={TD}>
                    <button type="button" className="whitespace-pre-line text-left font-semibold">
                      {r.jo || "(chưa ghi JO)"}
                    </button>
                  </td>
                  <td className={`${TD} max-w-[6rem] break-words`}>{r.mau || "–"}</td>
                  <td className={`${TD} whitespace-nowrap`}>{r.loai}</td>
                  <td className={`${TD} max-w-[10rem] break-words`}>{r.code || "–"}</td>
                  <td className={`${TD} ${NUM}`}>{num(r.sl_thieu)}</td>
                  <td className={`${TD} ${NUM} font-semibold`}>{num(r.con_thieu)}</td>
                  <td className={TD}>{r.nguoi_bao || "–"}</td>
                  <td className={`${TD} whitespace-nowrap`}>{r.can_luon ? "Cần luôn" : ddmm(r.ngay_can)}</td>
                  <td className={`${TD} min-w-[8rem] max-w-[11rem]`}>{r.noi_dung_ph}</td>
                  <td className={TD}>{ddmm(r.ngay_ve)}</td>
                  <td className={TD}>
                    <span className="flex flex-col items-start gap-1.5 whitespace-nowrap">
                      <Badge tone={r.muc === "do" ? "danger" : r.muc === "vang" ? "warning" : r.trang_thai === "Đủ" ? "success" : "default"}>{r.canh_bao || r.trang_thai}</Badge>
                      {data.can_edit && r.trang_thai !== "Đủ" ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busy}
                          onClick={(e) => {
                            e.stopPropagation();
                            run(async () => {
                              await api.updateShortage(r.id, { ngay_du: data.hom_nay });
                              await load();
                              return `Đã ghi nhận đủ ${r.code ?? ""} của ${r.jo ?? "dòng này"} hôm nay.`;
                            });
                          }}
                        >
                          Nhận đủ
                        </Button>
                      ) : null}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ) : (
        <Card className="p-6 text-sm text-muted">Không có dòng nào khớp bộ lọc.</Card>
      )}

      <StockHints kho={data.kho} onPick={(id) => setPicked(data.rows.find((r) => r.id === id) ?? null)} />

      {picked ? <ShortageDetail row={picked} types={data.loai} canEdit={data.can_edit} onClose={() => setPicked(null)} onSaved={() => saved("Đã lưu.")} /> : null}
      {reporting ? <ReportShortage onClose={() => setReporting(false)} onSaved={() => saved("Đã lưu dòng báo thiếu.")} /> : null}
    </PageShell>
  );
}

// Warehouse data (API SM_ASSIGN via n8n) is not verified yet (Duy 10/12): shown on its own, never mixed into the rows above.
const HINT: Record<ShortageStockHint["ket_qua"], { nhan: string; tone: "warning" | "default" | "danger"; kho: (h: ShortageStockHint) => string; goi_y: string }> = {
  add_sau: {
    nhan: "Kho có add sau ngày báo",
    tone: "warning",
    kho: (h) => `Kho ghi add thêm ${num(h.tang)} ngày ${ddmm(h.ngay_tang)} (Fin báo ngày ${ddmm(h.ngay_bao)}). Tổng đang gán ${num(h.gan)}.`,
    goi_y: "Hỏi kho / line xem phụ liệu đã về chưa. Đúng thì ghi add vào dòng thiếu.",
  },
  khong_thay: {
    nhan: "Kho không có mã này",
    tone: "danger",
    kho: () => "Dữ liệu kho không có mã này gán cho JO.",
    goi_y: "Có thể PPC chưa add, hoặc kho đã phát hết. Hỏi PPC nếu chưa thấy phản hồi.",
  },
  co_gan: {
    nhan: "Chưa thấy add thêm",
    tone: "default",
    kho: (h) => `Kho đang gán ${num(h.gan)}, lần add gần nhất ${ddmm(h.ngay_tang)} - trước ngày Fin báo.`,
    goi_y: "Kho chưa ghi lần add nào sau khi báo thiếu.",
  },
  ngoai: {
    nhan: "JO ngoài dữ liệu kho",
    tone: "default",
    kho: () => "JO không có trong lượt đọc kho (chỉ đọc JO có Start sew từ 45 ngày trước tới 21 ngày tới).",
    goi_y: "Không đối chiếu được.",
  },
  khong_ma: { nhan: "Chưa có mã đủ", tone: "default", kho: () => "", goi_y: "" },
};
const HINT_ORDER = ["add_sau", "khong_thay", "co_gan", "ngoai"] as const;

function StockHints({ kho, onPick }: { kho: ShortageView["kho"]; onPick: (id: number) => void }) {
  if (!kho) return null;
  const shown = kho.dong.filter((h) => h.ket_qua !== "khong_ma");
  const noCode = kho.dong.filter((h) => h.ket_qua === "khong_ma");
  return (
    <section className="mt-8">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-semibold">Cảnh báo theo dữ liệu kho</h2>
        <Badge tone="warning">Chưa kiểm chứng</Badge>
      </div>
      <p className="mb-3 max-w-3xl text-sm text-muted">
        Lấy từ API kho (SM_ASSIGN), n8n đọc 2 tiếng/lần{kho.luc ? `, lần gần nhất ${kho.luc}` : ""}. Nguồn này chưa đối chiếu được đúng sai, chỉ để
        tham khảo: không đổi số, trạng thái hay màu của các dòng Fin nhập ở trên. Chỉ xét các dòng chưa đủ, đơn chưa pack xong. Bấm 1 dòng để mở dòng
        thiếu tương ứng.
      </p>
      <div className="mb-3 flex flex-wrap gap-2 text-xs">
        {HINT_ORDER.map((k) => (
          <Badge key={k} tone={HINT[k].tone}>
            {HINT[k].nhan}: {shown.filter((h) => h.ket_qua === k).length}
          </Badge>
        ))}
      </div>
      {shown.length ? (
        <Card className="max-h-[60vh] overflow-auto p-0">
          <table className="w-full text-sm">
            <thead className="sticky top-0 z-10 bg-surface-muted">
              <tr>
                {["Kết quả", "Line", "JO", "Loại", "Code PL", "Fin: còn thiếu", "Dữ liệu kho ghi", "Gợi ý kiểm tra"].map((t) => (
                  <th key={t} className={`whitespace-nowrap px-2 py-2 text-xs font-medium text-muted ${t === "Fin: còn thiếu" ? "text-right" : "text-left"}`}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {shown.map((h) => (
                <tr key={h.id} onClick={() => onPick(h.id)} className="cursor-pointer hover:bg-primary-soft/40">
                  <td className={`${TD} whitespace-nowrap`}>
                    <Badge tone={HINT[h.ket_qua].tone}>{HINT[h.ket_qua].nhan}</Badge>
                  </td>
                  <td className={TD}>{h.line || "–"}</td>
                  <td className={`${TD} whitespace-pre-line font-semibold`}>{h.jo || "–"}</td>
                  <td className={`${TD} whitespace-nowrap`}>{h.loai}</td>
                  <td className={`${TD} max-w-[12rem] break-words`}>
                    {h.code || "–"}
                    {h.mo_ta ? <span className="block text-xs text-muted">{h.mo_ta}</span> : null}
                  </td>
                  <td className={`${TD} ${NUM}`}>{num(h.con_thieu)}</td>
                  <td className={`${TD} min-w-[14rem] max-w-[20rem]`}>{HINT[h.ket_qua].kho(h)}</td>
                  <td className={`${TD} min-w-[12rem] max-w-[18rem] text-muted`}>{HINT[h.ket_qua].goi_y}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ) : (
        <Card className="p-6 text-sm text-muted">Không có dòng chưa đủ nào đối chiếu được với dữ liệu kho.</Card>
      )}
      {noCode.length ? (
        <p className="mt-2 text-xs text-muted">
          {noCode.length} dòng chưa ghi đủ mã PL (dạng 7200020070.A0001) nên không đối chiếu được: {noCode.map((h) => `${h.jo || "?"} ${h.code || "(trống)"}`).join(" · ")}
        </p>
      ) : null}
    </section>
  );
}

export default function ShortagePage() {
  return (
    <RequireRole roles={["thu_ky", "sep", "executive", "finishing"]}>
      <ShortageContent />
    </RequireRole>
  );
}
