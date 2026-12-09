import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";

async function api(path, opts) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.summary || data.detail || res.statusText);
  return data;
}

const SampleCtx = createContext({ sampleId: "alpha", setSampleId: () => {} });

const NAV = [
  ["/", "样本目录"],
  ["/static", "静态扫读"],
  ["/dynamic", "动态调试迹"],
  ["/payload", "荷载还原"],
  ["/keypoints", "关键点对读"],
  ["/memslice", "内存切片"],
  ["/suite", "抽取合取"],
  ["/dial", "裁决选择"],
  ["/contrast", "失败对照"],
];

const ARM_LABEL = {
  midcut_keep_prefix: "保留前缀",
  midcut_rewind_full: "整段回卷",
};

function Board({ title, data, err, busy, onRefresh, extra }) {
  const visible = data?.visible_stages;
  return (
    <section className="board">
      <div className="toolbar">
        {onRefresh && (
          <button type="button" disabled={busy} onClick={onRefresh}>
            {busy ? "处理中…" : "刷新"}
          </button>
        )}
        {extra}
      </div>
      {err && <p className="err">{err}</p>}
      {data?.ok === true && <span className="badge ok">通过</span>}
      {data?.ok === false && <span className="badge bad">未通过</span>}
      {data?.state === "cut" && (
        <span className="badge bad" style={{ marginLeft: 8 }}>
          半截收口
        </span>
      )}
      {data?.static_failed === true && (
        <span className="badge ok" style={{ marginLeft: 8 }}>
          静态失败面成立
        </span>
      )}
      {data?.active_arm && (
        <span className="badge" style={{ marginLeft: 8 }}>
          裁决：{ARM_LABEL[data.active_arm] || data.active_arm}
        </span>
      )}
      {Array.isArray(visible) && (
        <span className="badge" style={{ marginLeft: 8 }}>
          可见阶段：{visible.length ? visible.join(" / ") : "（空）"}
        </span>
      )}
      <h2 style={{ fontFamily: "var(--font-display)", margin: "0.6rem 0 0.4rem" }}>{data?.title || title}</h2>
      <p className="summary">{data?.summary || (busy ? "读取中…" : "暂无数据")}</p>
      {!!data?.lines?.length && (
        <ul className="lines">
          {data.lines.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      )}
      {data?.report && <div className="report">{data.report}</div>}
      {data?.table?.headers && (
        <table>
          <thead>
            <tr>
              {data.table.headers.map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(data.table.rows || []).map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function useUi(path, deps = []) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      const d = await api(path);
      setData(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, [path]);
  useEffect(() => {
    load();
  }, [load, ...deps]);
  return { data, err, busy, load };
}

function SamplesPage() {
  const { data, err, busy, load } = useUi("/api/samples");
  return (
    <Board
      title="样本目录"
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={
        <button
          type="button"
          onClick={async () => {
            await api("/api/rebuild", { method: "POST", body: "{}" });
            load();
          }}
        >
          重新编译样本
        </button>
      }
    />
  );
}

function SamplePage({ endpoint, title }) {
  const { sampleId } = useContext(SampleCtx);
  const { data, err, busy, load } = useUi(`${endpoint}?sample_id=${sampleId}`, [sampleId]);
  return <Board title={title} data={data} err={err} busy={busy} onRefresh={load} />;
}

function DynamicPage() {
  const { sampleId } = useContext(SampleCtx);
  const { data, err, busy, load } = useUi(`/api/dynamic?sample_id=${sampleId}`, [sampleId]);
  const [injecting, setInjecting] = useState(false);
  return (
    <Board
      title="动态调试迹"
      data={data}
      err={err}
      busy={busy || injecting}
      onRefresh={load}
      extra={
        <button
          type="button"
          disabled={busy || injecting}
          onClick={async () => {
            setInjecting(true);
            try {
              await api(`/api/midcut?sample_id=${sampleId}`, { method: "POST", body: "{}" });
              await load();
            } finally {
              setInjecting(false);
            }
          }}
        >
          注入中断
        </button>
      }
    />
  );
}


function DialPage() {
  const { data, err, busy, load } = useUi("/api/dial");
  const arms = (data?.table?.rows || []).map((r) => r[0]);
  async function pick(arm) {
    await api("/api/dial", { method: "POST", body: JSON.stringify({ arm }) });
    load();
  }
  return (
    <Board
      title="裁决选择"
      data={data}
      err={err}
      busy={busy}
      onRefresh={load}
      extra={
        <>
          {arms.map((arm) => (
            <button key={arm} type="button" disabled={busy} onClick={() => pick(arm)}>
              选用 {arm}
            </button>
          ))}
          <button type="button" disabled={busy} onClick={() => pick(null)}>
            清空
          </button>
        </>
      }
    />
  );
}

function SuitePage() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  async function run() {
    setBusy(true);
    setErr("");
    try {
      const d = await api("/api/suite", { method: "POST", body: "{}" });
      setData(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Board
      title="抽取合取"
      data={data}
      err={err}
      busy={busy}
      onRefresh={run}
      extra={
        <button type="button" disabled={busy} onClick={run}>
          跑合取
        </button>
      }
    />
  );
}

function Shell({ children }) {
  const { sampleId, setSampleId } = useContext(SampleCtx);
  return (
    <div className="lab">
      <aside className="rail">
        <div className="mark">
          雾载
          <small>静态看不到的正文，放到动态迹里抠出来。还原要对，关键点要对，纯静态必须失败。</small>
        </div>
        <nav>
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="work">
        <div className="topbar">
          <div>
            <h1>动态取证工作台</h1>
            <p>页面只展示摘要、条目和表格，不展示原始结构包。</p>
          </div>
          <div className="sample-pick">
            <label htmlFor="sid">当前样本</label>
            <select id="sid" value={sampleId} onChange={(e) => setSampleId(e.target.value)}>
              <option value="alpha">晨雾样本</option>
              <option value="beta">夜雾样本</option>
            </select>
          </div>
        </div>
        {children}
      </main>
    </div>
  );
}

export default function App() {
  const [sampleId, setSampleId] = useState("alpha");
  return (
    <SampleCtx.Provider value={{ sampleId, setSampleId }}>
      <Shell>
        <Routes>
          <Route path="/" element={<SamplesPage />} />
          <Route path="/static" element={<SamplePage endpoint="/api/static" title="静态扫读" />} />
          <Route path="/dynamic" element={<DynamicPage />} />
          <Route path="/payload" element={<SamplePage endpoint="/api/payload" title="荷载还原" />} />
          <Route path="/keypoints" element={<SamplePage endpoint="/api/keypoints" title="关键点对读" />} />
          <Route path="/memslice" element={<SamplePage endpoint="/api/memslice" title="内存切片" />} />
          <Route path="/suite" element={<SuitePage />} />
          <Route path="/dial" element={<DialPage />} />
          <Route path="/contrast" element={<SamplePage endpoint="/api/contrast" title="失败对照" />} />
        </Routes>
      </Shell>
    </SampleCtx.Provider>
  );
}
