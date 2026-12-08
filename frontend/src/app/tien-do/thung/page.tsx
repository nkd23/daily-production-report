"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { Boxes, CalendarClock, Download, PackageCheck, Search, TriangleAlert } from "lucide-react";
import { RequireRole } from "@/components/RequireRole";
import { PageShell } from "@/components/PageShell";
import { ProgressTabs } from "@/components/ProgressTabs";
import { ReportShortage } from "@/components/ShortageForms";
import { Badge, Button, Card, Input, Select, StatCard } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import type { CartonDemand, CartonOrder, CartonView } from "@/lib/types";

const STATUS = { chua_may: "Chưa may", dang_may: "Đang may", may_xong: "May xong, đang đóng gói" };
const LEVEL = { do: "Thiếu, gấp", vang: "Thiếu, sắp vào may", theo_doi: "Thiếu, còn thời gian", du: "Đủ thùng", chua_co_so: "Chưa có số thùng về" };
const TONE = { do: "danger", vang: "warning", theo_doi: "warning", du: "success", chua_co_so: "default" } as const;
const CHIP = {
  do: "border-danger bg-danger-soft text-danger",
  vang: "border-warning bg-warning-soft text-warning",
  theo_doi: "border-warning bg-warning-soft text-warning",
  du: "border-success bg-success-soft text-success",
  chua_co_so: "border-border bg-surface-muted text-foreground",
};
const SHORT = ["do", "vang", "theo_doi"];
const VIEWS = [
  ["lich", "Kịp vào may không"],
  ["ct", "Thùng CT dư"],
  ["dm", "So với định mức"],
] as const;
type View = (typeof VIEWS)[number][0];

const num = (v: number | null | undefined) => (v == null ? "–" : v.toLocaleString("vi-VN"));
const ddmm = (iso: string | null) => (iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "–");
const dateTime = (iso: string) => `${iso.slice(11, 16)} ${ddmm(iso)}`;
const addDays = (iso: string, n: number) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * 86400000).toISOString().slice(0, 10);
const weekday = (iso: string) => new Date(`${iso}T00:00:00Z`).getUTCDay();
const matches = (q: string, ...parts: (string | null)[]) => {
  const text = parts.join(" ").toLowerCase();
  return q.toLowerCase().split(/\s+/).every((w) => text.includes(w));
};

const TH = "whitespace-nowrap px-3 py-2 text-left text-xs font-medium text-muted";
const TD = "px-3 py-2 align-top";
const NUM = "text-right tabular-nums";

function Table({ head, children, empty }: { head: [string, boolean?][]; children: React.ReactNode[]; empty: string }) {
  if (!children.length) return <Card className="p-6 text-sm text-muted">{empty}</Card>;
  return (
    <Card className="max-h-[70vh] overflow-auto p-0">
      <table className="w-full text-sm">
        <thead className="sticky top-0 z-10 bg-surface-muted">
          <tr>
            {head.map(([label, right]) => (
              <th key={label} className={`${TH} ${right ? "text-right" : ""}`}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">{children}</tbody>
      </table>
    </Card>
  );
}

function Heading({ title, note }: { title: string; note?: string }) {
  return (
    <div className="mb-3 mt-7">
      <h2 className="text-base font-semibold">{title}</h2>
      {note ? <p className="mt-0.5 text-xs text-muted">{note}</p> : null}
    </div>
  );
}

/** What the carton file says about one JO (all its lines together). */
function OrderDetail({ order, demand, onClose, onReport }: { order: CartonOrder; demand: CartonDemand[]; onClose: () => void; onReport?: () => void }) {
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <Card className="max-h-[85vh] w-full max-w-xl overflow-auto p-5">
        <div role="dialog" aria-modal="true" aria-label={order.jo} onClick={(e) => e.stopPropagation()}>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-lg font-semibold">{order.jo}</h2>
            <Badge tone={TONE[order.muc]}>{LEVEL[order.muc]}</Badge>
          </div>
          <p className="mt-2 text-sm">
            Line {order.line}
            {order.pic ? ` (${order.pic})` : ""}, {order.buyer}. Vào may {ddmm(order.start)}, {num(order.qty)} áo. {STATUS[order.trang_thai]}
            {order.sew ? `, đã may ${num(order.sew)}` : ""}.
          </p>
          {order.mau.length ? <p className="mt-1 text-sm text-muted">Màu: {order.mau.join(", ")}</p> : null}
          {order.ghi_chu ? <p className="mt-1 text-sm">{order.ghi_chu}.</p> : null}
          {order.ly_do.map((l, i) => (
            <p key={i} className="mt-1 text-sm text-danger">
              {l}
            </p>
          ))}
          <p className="mb-2 mt-4 text-xs text-muted">Số trong file thùng, tính cho cả JO</p>
          <Table head={[["Loại"], ["Định mức", true], ["Đã cấp", true], ["Còn cần", true]]} empty="JO này không có trong file thùng.">
            {demand.map((t) => (
              <tr key={t.loai}>
                <td className={TD}>{t.loai}</td>
                <td className={`${TD} ${NUM}`}>{num(t.demand)}</td>
                <td className={`${TD} ${NUM}`}>{num(t.cap)}</td>
                <td className={`${TD} ${NUM}`}>{num(t.con_can)}</td>
              </tr>
            ))}
          </Table>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button type="button" variant="secondary" autoFocus onClick={onClose}>
              Đóng
            </Button>
            {onReport ? (
              <Button type="button" onClick={onReport}>
                Báo thiếu thùng cho đơn này
              </Button>
            ) : null}
          </div>
        </div>
      </Card>
    </div>
  );
}

function Schedule({ orders, today, days, onPick }: { orders: CartonOrder[]; today: string; days: number; onPick: (o: CartonOrder) => void }) {
  const cols = Array.from({ length: days }, (_, i) => addDays(today, i));
  const shown = orders.filter((o) => o.start <= cols[cols.length - 1]);
  if (!shown.length) return <Card className="p-6 text-sm text-muted">Không có đơn nào khớp bộ lọc.</Card>;
  const lines = [...new Set(shown.map((o) => o.line))].sort((a, b) => Number(a) - Number(b));
  const overdue = shown.some((o) => o.start < today);
  const chips = (list: CartonOrder[]) =>
    list.map((o) => (
      <button
        key={o.jo}
        type="button"
        onClick={() => onPick(o)}
        title={[LEVEL[o.muc], ...o.ly_do].join("\n")}
        className={`mb-1 flex w-full justify-between gap-2 rounded-md border px-2 py-1 text-xs font-medium hover:shadow-sm ${CHIP[o.muc]}`}
      >
        {o.jo.replace(/^26M/, "")}
        <span className="font-normal tabular-nums">{num(o.qty)}</span>
      </button>
    ));
  return (
    <Card className="max-h-[70vh] overflow-auto p-0">
      <table className="w-full border-separate border-spacing-0 text-sm">
        <thead className="sticky top-0 z-10 bg-surface-muted">
          <tr>
            <th className={`${TH} sticky left-0 bg-surface-muted`}>Line</th>
            {overdue ? <th className={TH}>Quá ngày, chưa may</th> : null}
            {cols.map((d) => (
              <th key={d} className={`${TH} ${d === today ? "text-primary" : ""}`}>
                {["CN", "T2", "T3", "T4", "T5", "T6", "T7"][weekday(d)]} {ddmm(d)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lines.map((line) => {
            const own = shown.filter((o) => o.line === line);
            return (
              <tr key={line}>
                <td className="sticky left-0 border-t border-border bg-surface px-3 py-2 align-top">
                  <b>{line}</b>
                  <div className="text-xs text-muted">{own[0].pic}</div>
                </td>
                {overdue ? <td className="min-w-[8.5rem] border-t border-border px-1.5 py-2 align-top">{chips(own.filter((o) => o.start < today))}</td> : null}
                {cols.map((d) => (
                  <td key={d} className={`min-w-[8.5rem] border-t border-border px-1.5 py-2 align-top ${weekday(d) === 0 ? "bg-surface-muted" : ""}`}>
                    {chips(own.filter((o) => o.start === d))}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </Card>
  );
}

function CartonContent() {
  const [data, setData] = useState<CartonView | null | undefined>(undefined);
  const [error, setError] = useState("");
  const [view, setView] = useState<View>("lich");
  const [q, setQ] = useState("");
  const [pic, setPic] = useState("");
  const [days, setDays] = useState(7);
  const [type, setType] = useState("Thùng");
  const [openRow, setOpenRow] = useState("");
  const [picked, setPicked] = useState<CartonOrder | null>(null);
  const [reporting, setReporting] = useState<CartonOrder | null>(null);
  const [exportError, setExportError] = useState("");
  const { user } = useAuth();
  const canReport = user?.role === "finishing" || user?.role === "sep";

  const load = useCallback(
    () =>
      api
        .getCartons()
        .then(setData)
        .catch((e) => setError(e instanceof ApiError ? e.message : "Không tải được dữ liệu thùng")),
    [],
  );
  useEffect(() => {
    load();
  }, [load]);

  const people = useMemo(() => [...new Set((data?.dinh_muc ?? []).flatMap((d) => d.pic).concat((data?.don ?? []).map((o) => o.pic)))].filter(Boolean).sort((a, b) => a.localeCompare(b, "vi")), [data]);

  if (error || !data)
    return (
      <PageShell title="Tình trạng thùng">
        <ProgressTabs />
        <Card className="p-6 text-sm text-muted">{error || (data === null ? "Chưa có dữ liệu thùng." : "Đang tải...")}</Card>
      </PageShell>
    );

  const { ct } = data;
  const soon = data.don.filter((o) => o.trang_thai === "chua_may" && o.start >= data.hom_nay && o.start < addDays(data.hom_nay, 14));
  const short = data.don.filter((o) => SHORT.includes(o.muc));
  const sure = ct.du.filter((d) => !d.kiem);
  const onOrder = (o: CartonOrder) => (!pic || o.pic === pic) && matches(q, o.jo, `line ${o.line}`, o.buyer, o.mau.join(" "));
  const onJo = (x: { jo: string; line: string[]; pic: string[] }, buyer = "") => (!pic || x.pic.includes(pic)) && matches(q, x.jo, x.line.map((l) => `line ${l}`).join(" "), buyer);
  const shortRows = short.filter(onOrder).sort((a, b) => SHORT.indexOf(a.muc) - SHORT.indexOf(b.muc) || a.start.localeCompare(b.start));
  const demandRows = data.dinh_muc.filter((d) => (!type || d.loai === type) && onJo(d, d.khach ?? "")).sort((a, b) => (b.chua_dung ?? 0) - (a.chua_dung ?? 0));

  return (
    <PageShell title="Tình trạng thùng" description={`${data.cap_nhat ? `Số thùng lúc ${dateTime(data.cap_nhat)}. ` : ""}Gửi lên web lúc ${dateTime(data.gui_luc)}.`}>
      <ProgressTabs />
      {data.loi.map((l) => (
        <p key={l} className="mb-3 text-xs text-muted">
          {l}.
        </p>
      ))}
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Đơn đang thiếu thùng" value={num(short.length)} sub={`${short.filter((o) => o.muc === "do").length} đơn cần xử lý ngay`} tone={short.length ? "danger" : "success"} icon={TriangleAlert} />
        <StatCard label="Vào may 14 ngày tới" value={num(soon.length)} sub="tính theo JO và line" tone="primary" icon={CalendarClock} />
        <StatCard label="Thùng CT còn dư" value={num(ct.tong.reduce((t, x) => t + x.du, 0))} sub={`từ ${sure.length} đơn đã pack xong`} tone="success" icon={PackageCheck} />
        <StatCard label="JO theo dõi định mức" value={num(new Set(data.dinh_muc.map((d) => d.jo)).size)} sub="trong file thùng" icon={Boxes} />
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <span className="inline-flex overflow-hidden rounded-lg border border-border text-sm" role="group" aria-label="Phần xem">
          {VIEWS.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={view === key} onClick={() => setView(key)} className={`px-3 py-2 font-medium transition-colors ${view === key ? "bg-primary-soft text-primary" : "bg-surface text-muted hover:bg-surface-muted"}`}>
              {label}
            </button>
          ))}
        </span>
        <span className="relative w-full sm:w-60">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm JO, line, khách" aria-label="Tìm JO, line, khách" className="pl-9" />
        </span>
        <span className="w-44">
          <Select value={pic} onChange={(e) => setPic(e.target.value)} aria-label="Phụ trách">
            <option value="">Mọi người phụ trách</option>
            {people.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </Select>
        </span>
        {view === "dm" ? (
          <span className="w-36">
            <Select value={type} onChange={(e) => setType(e.target.value)} aria-label="Loại">
              <option value="">Mọi loại</option>
              {[...new Set(data.dinh_muc.map((d) => d.loai))].map((t) => (
                <option key={t}>{t}</option>
              ))}
            </Select>
          </span>
        ) : null}
      </div>

      {view === "lich" ? (
        <>
          <Heading title="Đơn đang thiếu thùng" note={data.co_so_ve ? undefined : "File thùng chưa có số thùng đã về, nên danh sách này lấy từ các dòng thùng, vách lót mà Fin đã báo thiếu."} />
          <Table head={[["Line"], ["JO"], ["Khách"], ["Vào may"], ["Tình trạng đơn"], ["Thùng"], ["Phụ trách"]]} empty="Không có đơn nào đang báo thiếu thùng.">
            {shortRows.map((o) => (
              <tr key={`${o.jo}-${o.line}`} onClick={() => setPicked(o)} className="cursor-pointer hover:bg-primary-soft/40">
                <td className={`${TD} font-semibold`}>{o.line}</td>
                <td className={`${TD} whitespace-nowrap font-semibold`}>{o.jo}</td>
                <td className={TD}>{o.buyer}</td>
                <td className={TD}>{ddmm(o.start)}</td>
                <td className={TD}>{STATUS[o.trang_thai]}</td>
                <td className={`${TD} min-w-[16rem]`}>
                  <Badge tone={TONE[o.muc]}>{LEVEL[o.muc]}</Badge>
                  {o.ly_do.map((l, i) => (
                    <div key={i} className="mt-1">
                      {l}
                    </div>
                  ))}
                </td>
                <td className={TD}>{o.pic}</td>
              </tr>
            ))}
          </Table>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <Heading title="Lịch vào may" note="Đỏ: thiếu, gấp. Vàng: thiếu, còn thời gian. Xanh: đủ thùng. Xám: chưa có số thùng về. Bấm vào đơn để xem chi tiết." />
            <span className="mb-3 inline-flex overflow-hidden rounded-lg border border-border text-xs" role="group" aria-label="Số ngày">
              {[7, 14].map((n) => (
                <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays(n)} className={`px-3 py-1.5 font-medium ${days === n ? "bg-primary-soft text-primary" : "bg-surface text-muted hover:bg-surface-muted"}`}>
                  {n} ngày
                </button>
              ))}
            </span>
          </div>
          <Schedule orders={data.don.filter((o) => o.trang_thai === "chua_may" && onOrder(o))} today={data.hom_nay} days={days} onPick={setPicked} />
        </>
      ) : null}

      {view === "ct" ? (
        <>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <Heading title="Tổng theo kích thùng" note="Charles Tyrwhitt dùng chung 3 kích thùng. Số dư = định mức trừ số chuyền đã lấy, kho cần đếm lại trước khi dồn." />
            <span className="mb-3 flex items-center gap-3">
              {exportError ? <span className="text-sm text-danger">{exportError}</span> : null}
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setExportError("");
                  api.downloadCtCartonsExcel().catch(() => setExportError("Không xuất được file Excel"));
                }}
              >
                <Download size={14} /> Xuất Excel cho người stock thùng
              </Button>
            </span>
          </div>
          <Table head={[["Kích thùng"], ["Mã chính"], ["Dư từ đơn đã pack", true], ["Số đơn còn dư", true], ["Đơn khác đang thiếu", true]]} empty="Chưa có số.">
            {ct.tong.map((t) => (
              <tr key={t.kich}>
                <td className={`${TD} font-semibold`}>{t.kich}</td>
                <td className={TD}>{t.ma}</td>
                <td className={`${TD} ${NUM} font-semibold`}>{num(t.du)}</td>
                <td className={`${TD} ${NUM}`}>{num(t.so_don)}</td>
                <td className={`${TD} ${NUM}`}>{num(t.thieu)}</td>
              </tr>
            ))}
          </Table>
          <Heading title="Đơn đang thiếu, lấy từ đâu" />
          <Table head={[["JO thiếu"], ["Line"], ["Ngày báo"], ["Kích thùng"], ["Còn thiếu", true], ["Lấy từ đơn đã pack"], ["Ghi chú"]]} empty="Không có đơn CT nào đang báo thiếu thùng.">
            {ct.thieu.map((x) => (
              <tr key={x.id}>
                <td className={`${TD} font-semibold`}>{x.jo || "(chưa ghi JO)"}</td>
                <td className={TD}>{x.line || "–"}</td>
                <td className={TD}>{ddmm(x.ngay_bao)}</td>
                <td className={TD}>{x.kich || "–"}</td>
                <td className={`${TD} ${NUM} font-semibold`}>{num(x.sl)}</td>
                <td className={`${TD} min-w-[15rem]`}>
                  {x.lay.map((y) => (
                    <div key={y.jo + y.ma}>
                      <b>{y.jo}</b> (line {y.line.join(", ")}): {num(y.sl)}
                      {y.khac_ma ? `, mã ${y.ma.split(".")[1]} cùng kích` : ""}
                    </div>
                  ))}
                  {x.chua_co > 0 ? <div className="text-danger">{x.kich ? `Còn ${num(x.chua_co)} chưa có chỗ lấy` : "Chưa ghi mã thùng, cần biết kích mới gợi ý được"}</div> : null}
                </td>
                <td className={TD}>
                  {x.ghi_chu ? <div>{x.ghi_chu}</div> : null}
                  {x.cua_minh > 0 ? <div>Chính đơn này còn {num(x.cua_minh)} thùng chưa lấy</div> : null}
                </td>
              </tr>
            ))}
          </Table>
          <Heading title="Đơn đã pack còn dư thùng" />
          <Table head={[["JO đã pack xong"], ["Line"], ["Phụ trách"], ["BPO date"], ...ct.tong.map((t): [string, boolean] => [t.kich, true]), ["Tổng dư", true], ["Kiểm lại trước khi lấy"]]} empty="Không có đơn nào khớp bộ lọc.">
            {ct.du
              .filter((x) => onJo(x))
              .map((x) => (
                <tr key={x.jo} className={x.kiem ? "bg-warning-soft/50" : ""}>
                  <td className={`${TD} whitespace-nowrap font-semibold`}>{x.jo}</td>
                  <td className={TD}>{x.line.join(", ") || "–"}</td>
                  <td className={TD}>{x.pic.join(", ")}</td>
                  <td className={TD}>{ddmm(x.bpod)}</td>
                  {ct.tong.map((t) => (
                    <td key={t.kich} className={`${TD} ${NUM}`}>
                      {x.kich[t.kich] ? num(x.kich[t.kich]) : "–"}
                    </td>
                  ))}
                  <td className={`${TD} ${NUM} font-semibold`}>{num(x.tong)}</td>
                  <td className={TD}>{x.kiem}</td>
                </tr>
              ))}
          </Table>
          {ct.kiem_lai.length ? <p className="mt-3 text-sm text-muted">{ct.kiem_lai.length} đơn đã pack khác có số chênh lớn bất thường, kho cần đếm lại nên chưa cộng vào số dư.</p> : null}
        </>
      ) : null}

      {view === "dm" ? (
        <>
          <Heading
            title={`${new Set(demandRows.map((d) => d.jo)).size} JO, chưa dùng ${num(demandRows.reduce((t, d) => t + (d.chua_dung ?? 0), 0))}`}
            note={`JO dùng ít thùng hơn định mức đặt.${data.cach_tinh ? ` Cách tính: ${data.cach_tinh}.` : ""} Bấm vào dòng để xem từng mã.`}
          />
          <Table head={[["JO"], ["Khách"], ["Line"], ["Phụ trách"], ["BPO date"], ["Tình trạng"], ["Loại"], ["Định mức", true], ["Đã cấp", true], ["Còn cần", true], ["Chưa dùng", true]]} empty="Không có JO nào khớp bộ lọc.">
            {demandRows.map((d) => {
              const key = `${d.jo}|${d.loai}`;
              return (
                <Fragment key={key}>
                  <tr onClick={() => setOpenRow(openRow === key ? "" : key)} className="cursor-pointer hover:bg-primary-soft/40">
                    <td className={`${TD} whitespace-nowrap font-semibold`}>{d.jo}</td>
                    <td className={TD}>{d.khach}</td>
                    <td className={TD}>{d.line.join(", ") || "–"}</td>
                    <td className={TD}>{d.pic.join(", ")}</td>
                    <td className={TD}>{ddmm(d.bpod)}</td>
                    <td className={TD}>{d.tinh_trang}</td>
                    <td className={TD}>{d.loai}</td>
                    <td className={`${TD} ${NUM}`}>{num(d.demand)}</td>
                    <td className={`${TD} ${NUM}`}>{num(d.cap)}</td>
                    <td className={`${TD} ${NUM}`}>{num(d.con_can)}</td>
                    <td className={`${TD} ${NUM} font-semibold`}>{num(d.chua_dung)}</td>
                  </tr>
                  {openRow === key
                    ? d.chi_tiet.map((m) => (
                        <tr key={m.ma} className="bg-surface-muted text-xs">
                          <td colSpan={7} className="px-3 py-1.5">
                            {m.ma} {m.quy_cach ? `· ${m.quy_cach}` : ""}
                          </td>
                          <td className={`px-3 py-1.5 ${NUM}`}>{num(m.demand)}</td>
                          <td className={`px-3 py-1.5 ${NUM}`}>{num(m.cap)}</td>
                          <td className={`px-3 py-1.5 ${NUM}`}>{num(m.con_can)}</td>
                          <td />
                        </tr>
                      ))
                    : null}
                </Fragment>
              );
            })}
          </Table>
        </>
      ) : null}

      {picked ? (
        <OrderDetail
          order={picked}
          demand={data.dinh_muc.filter((d) => d.jo === picked.jo)}
          onClose={() => setPicked(null)}
          onReport={
            canReport
              ? () => {
                  setReporting(picked);
                  setPicked(null);
                }
              : undefined
          }
        />
      ) : null}
      {reporting ? (
        <ReportShortage
          jo={reporting.jo}
          line={reporting.line}
          mau="Chung"
          loai="Thùng"
          onClose={() => setReporting(null)}
          onSaved={() => {
            setReporting(null);
            load();
          }}
        />
      ) : null}
    </PageShell>
  );
}

export default function CartonPage() {
  return (
    <RequireRole roles={["thu_ky", "sep", "executive", "finishing"]}>
      <CartonContent />
    </RequireRole>
  );
}
