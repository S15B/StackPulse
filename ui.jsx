import { Lab, Windows, Cluster } from "./lab.jsx";
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

function Chart({ data, now }) {
  const values = Array.from({ length: 60 }, (_, i) =>
    Number(data.find((r) => Number(r.t) === now - 60 + i)?.n || 0),
  );
  const peak = Math.max(1, ...values);
  return (
    <svg
      viewBox="0 0 600 245"
      aria-label="Обработано вакансий за каждую из последних 60 секунд"
    >
      {[0, 0.5, 1].map((f) => (
        <g key={f}>
          <text x="0" y={211 - 190 * f} fill="#77829c" fontSize="12">
            {+(peak * f).toFixed(1)}
          </text>
          <path d={"M36 " + (207 - 190 * f) + "h560"} stroke="#e5e9f2" />
        </g>
      ))}
      {values.map((v, i) => (
        <rect
          key={i}
          x={36 + i * 9.36}
          y={207 - (190 * v) / peak}
          height={(190 * v) / peak}
          width="7"
          fill="#4359e7"
          rx="2"
        >
          <title>{v} вак./с</title>
        </rect>
      ))}
      <g fill="#75809c" fontSize="12">
        <text x="36" y="233">
          −60 с
        </text>
        <text x="300" y="233">
          −30 с
        </text>
        <text x="548" y="233">
          Сейчас
        </text>
      </g>
    </svg>
  );
}
const num = (x) => Number(x).toLocaleString("ru-RU");
const clock = (x) => new Date(x * 1000).toLocaleTimeString("ru-RU");
function money(r) {
  if (r.low && r.low === r.high) return num(r.low) + " ₽";
  if (r.low && r.high) return num(r.low) + " – " + num(r.high) + " ₽";
  return r.low
    ? "от " + num(r.low) + " ₽"
    : r.high
      ? "до " + num(r.high) + " ₽"
      : "Не указана";
}
function salaryRange({ low, high }) {
  if (low && high && low !== high) return "от " + num(low) + " до " + num(high) + " ₽";
  return money({ low, high });
}
function salaryMedian(group) {
  return group.paid ? "Медиана нижних границ · " + num(group.median) + " ₽" : "Нет данных для медианы";
}
function Tags({ items }) {
  return items.length ? (
    items.map((t) => (
      <span className="chip" key={t}>
        {t}
      </span>
    ))
  ) : (
    <small>Нет явных упоминаний</small>
  );
}
function SourceLink({ r, mode, run }) {
  const [result, set] = useState(null);
  async function check() {
    set({ status: "loading" });
    try {
      const res = await fetch(
        "/api/link?" + new URLSearchParams({ run, uid: r.uid }),
      );
      if (!res.ok) throw Error();
      set(await res.json());
    } catch {
      set({ status: "unknown" });
    }
  }
  const messages = {
    loading: "Проверяем страницу…",
    available:
      "Страница доступна, заголовок совпал. Набор может быть уже закрыт.",
    missing: "Карточка недоступна. Вакансию могли скрыть или удалить.",
    unknown: "Не удалось подтвердить доступность. Попробуйте позже.",
    absent: "Нет ссылки на карточку.",
  };
  return (
    <div className="poll">
      <b>{mode === "unknown" ? "Источник не сохранён" : mode === "live" ? "Из API Роструда" : "Из архива"}</b>
      <p>
        {mode === "live"
          ? "После получения данных работодатель мог снять объявление."
          : "Сохранённое описание. Вакансия на сайте могла закрыться."}
      </p>
      {!r.url ? (
        <small>Источник не указал ссылку на карточку.</small>
      ) : (
        <>
          <div className="row">
            {result?.status !== "missing" && (
              <a href={r.url} target="_blank" rel="noreferrer">
                Карточка на «Работе России» ↗
              </a>
            )}
            <button
              disabled={result?.status === "loading"}
              className="clear"
              onClick={check}
            >
              Проверить ссылку
            </button>
          </div>
          {result && (
            <p role="status">
              {result.checked ? clock(result.checked) + " · " : ""}
              {messages[result.status]}
            </p>
          )}
        </>
      )}
    </div>
  );
}
function Detail({ r, close, mode, run }) {
  const ref = React.useRef(null);
  useEffect(() => {
    ref.current.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onClose={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="inside">
        <div className="row">
          <b className="accent">{r.role}</b>
          <button className="clear" onClick={close}>
            Закрыть ×
          </button>
        </div>
        <h2>{r.title}</h2>
        <p>
          {r.region} · {r.date}
        </p>
        <h3>{money(r)}</h3>
        <h3>Навыки</h3>
        {r.skills.length > 0 && <Tags items={r.skills} />}
        {!r.skills.length ? (
          <p>
            Не удалось распознать конкретные навыки. Проверьте описание вручную.
          </p>
        ) : (
          <details open className="why">
            <summary>По каким словам найдены навыки?</summary>
            {r.skills.map((k) => (
              <div className="proof" key={k}>
                <b>{k}</b>
                <span>
                  {r.evidence?.[k]?.source} · «{r.evidence?.[k]?.phrase}»
                </span>
              </div>
            ))}
          </details>
        )}
        <h3>Текст вакансии</h3>
        <div className="source">{r.text || "Нет описания"}</div>
        <SourceLink r={r} mode={mode} run={run} />
      </div>
    </dialog>
  );
}


function Workers({loads}) {
  const total = loads.reduce((sum,w)=>sum+Number(w.n),0);
  if (!total) return null;
  const ordered = [...loads].sort((a,b)=>a.worker.localeCompare(b.worker));
  return <section>
    <div className="row"><h2>Нагрузка по обработчикам</h2><small>За весь запуск</small></div>
    {ordered.map((w,i)=><div className="pair" key={w.worker}>
      <b>Обработчик {i+1}</b>
      <progress value={w.n} max={total}/>
      <span>{num(w.n)} · {num(+(100*w.n/total).toFixed(1))}%</span>
    </div>)}
  </section>;
}

function History({current}) {
  const [runs,set]=useState([]), [id,select]=useState(""), [loads,update]=useState([]), [failed,fail]=useState(false);
  useEffect(()=>{
    let active=true,timer;
    async function read(url){
      const res=await fetch(url);
      if(!res.ok) throw Error();
      return res.json();
    }
    async function refresh(){
      try {
        const [data,workers]=await Promise.all([read("/api/history"),id?read("/api/workers?"+new URLSearchParams({run:id})):[]]);
        if(active){set(data);update(workers);fail(false)}
      }catch{if(active)fail(true)}
      if(active)timer=setTimeout(refresh,5000);
    }
    refresh();
    return ()=>{active=false;clearTimeout(timer)};
  },[id,current]);
  const chosen=runs.find(r=>r.run===id);
  const label=r=>r.mode==="live"?"Роструд · "+(r.search||"10 тем"):r.mode==="replay"?"Архив · "+num(r.rate)+" соб./с × "+r.cycles:"Источник неизвестен";
  const date=r=>new Date(r.started_at*1000).toLocaleString("ru-RU");
  const statuses={running:"Идёт отправка",finished:"Отправлено",stopping:"Остановка",stopped:"Остановлен",interrupted:"Прерван",error:"Ошибка",unknown:"Старый запуск"};
  return <>
    {failed && <p role="alert">Не удалось обновить историю.</p>}
    <section>
      {chosen ? <div className="row">
        <b>{date(chosen)} · {label(chosen)} · {num(chosen.total)} соб.</b>
        <button className="selected" onClick={()=>select("")}>← Все запуски</button>
      </div> : <>
        <div className="row"><h2>Запуски · {runs.length}</h2><small>Срок хранения событий — 7 дней</small></div>
        {!runs.length && <p>Запуски пока не найдены.</p>}
        {runs.map(r=><button className="history" key={r.run} onClick={()=>{update([]);select(r.run)}}>
          <span>{date(r)}</span>
          <b>{label(r)}</b>
          <span>{num(r.total)} соб.<small>{num(r.vacancies)} вакансий</small></span>
          <span>{statuses[r.status]} {r.status==="finished" && num(r.sent)} ›</span>
        </button>)}
      </>}
    </section>
    {chosen && <><Workers loads={loads}/>{chosen.total?<Market key={id} s={chosen}/>:<section>В этом запуске ещё нет событий.</section>}</>}
  </>
}

function Comparison({m,role}) {
  const other=m.comparison;
  if(!other || !other.count || !m.count) return null;
  const groups=[m,other];
  const skills=[...new Set(groups.flatMap(g=>g.top.slice(0,5).map(([k])=>k)))];
  return <div className="compare">
    <div className="duo"><small>Зарплаты</small>{groups.map((g,i)=><div key={i}>
      <b>{i?other.role:role}</b>
      <strong>{salaryRange(g)}</strong>
      <small>{salaryMedian(g)}</small>
      <small>С нижней границей · {g.paid} из {g.count}</small>
    </div>)}</div>
    {skills.map(k=><div className="duo" key={k}>
      <span>{k}</span>{groups.map((g,i)=>{
        const n=g.top.find(([t])=>t===k)?.[1]||0;
        return <span key={i}>{n} · {+(100*n/g.count).toFixed(1)}%<progress value={n} max={g.count}/></span>
      })}
    </div>)}
    <p>Пять самых частых навыков каждой группы. Доли рассчитаны от всех вакансий соответствующей профессии.</p>
  </div>
}

function SalaryHistogram({market}) {
  if (!market.paid) return null;
  const labels = ["< 50", "50–100", "100–150", "150–200", "≥ 200"];
  const peak = Math.max(...market.histogram, 1);
  return <div className="distribution">
    <div className="row"><h3>Распределение зарплат</h3><small>Вакансий · {num(market.paid)}</small></div>
    <div className="bins" role="list" aria-label="Число вакансий по нижней границе зарплаты">
      {market.histogram.map((n,i) => <div key={i} role="listitem">
        <b>{num(n)}</b>
        <i style={{height: n ? Math.max(3, 74*n/peak) : 0}} />
        <small>{labels[i]}</small>
      </div>)}
    </div>
    <small>Нижняя граница, тыс. ₽ · верхний порог интервала не включён</small>
  </div>;
}

function Market({ s }) {
  const [role, pick] = useState(""),
    [region, chooseRegion] = useState(""),
    [compare,against]=useState(""),
    [skill, filter] = useState(""),
    [query, find] = useState(""),
    [page, go] = useState(1),
    [m, show] = useState(null),
    [detail, view] = useState(null),
    [failed, fail] = useState(false),
    [kind, category] = useState("Все"),
    [roleSearch, searchRole] = useState(""),
    [expand, more] = useState(false);
  const params = new URLSearchParams({
    run: s.run,
    total: s.total,
    role,
    region,
    compare,
    skill,
    query,
    page,
  }).toString();
  useEffect(() => {
    let active = true;
    const load = () =>
      fetch("/api/market?" + params)
        .then((res) => {
          if (!res.ok) throw Error();
          return res.json();
        })
        .then((data) => {
          if (active) {
            go(data.page);
            show(data);
            fail(false);
          }
        })
        .catch(() => {
          if (active) fail(true);
        });
    load();
    return () => {
      active = false;
    };
  }, [params]);
  async function open(uid) {
    try {
      let res = await fetch(
        "/api/detail?" + new URLSearchParams({ uid, run: s.run }),
      );
      if (!res.ok) throw Error();
      view({ ...(await res.json()), uid });
    } catch {
      fail(true);
    }
  }
  function select(r) {
    category("Все");
    pick(r);
    against("");
    filter("");
    find("");
    go(1);
    more(false);
  }
  if (!m)
    return (
      <section className="empty">
        {failed ? "Не удалось получить аналитику" : "Загружаем данные…"}
      </section>
    );
  if (!m.total && !region && s.total) return <section className="empty"><h2>Пока нет распознанных ИТ-вакансий</h2></section>;
  if (!m.total && !region)
    return (
      <section className="empty">
        <h2>
          {s.status === "running"
            ? "Ждём первую вакансию"
            : "Здесь появятся профессии и навыки"}
        </h2>
        <p>
          Запустите архив для демонстрации или выберите API для запроса на
          портал.
        </p>
      </section>
    );
  const top = m.top.filter(
    ([k]) =>
      kind === "Все" ||
      (kind === "Задачи и навыки") === m.practices.includes(k),
  );
  return (
    <>
      {failed && <p role="alert">Не удалось обновить данные</p>}
      <div className="columns">
        <section className="roles">
          <div className="row">
            <h2>Профессии</h2>
            <small>{m.roles.length} групп</small>
          </div>
          <select className="region" aria-label="Регион" value={region}
            onChange={e => {chooseRegion(e.target.value); select(""); searchRole("");}}>
            <option value="">Все регионы</option>
            {m.regions.map(([name,count]) => <option key={name} value={name}>
              {name === "—" ? "Регион не указан" : name} · {num(count)}
            </option>)}
          </select>
          <input
            className="roleSearch"
            aria-label="Поиск профессии"
            value={roleSearch}
            onChange={(e) => searchRole(e.target.value)}
            placeholder="Найти профессию"
          />
          <div className="scroll">
            {[
              ["", m.total],
              ...m.roles.filter(([r]) =>
                r.toLowerCase().includes(roleSearch.toLowerCase().trim()),
              ),
            ].map(([r, n]) => (
              <button
                key={r}
                className={r === role ? "active" : ""}
                aria-pressed={r === role}
                onClick={() => select(r)}
              >
                <span>{r || "Все ИТ-профессии"}</span>
                <b>{num(n)}</b>
              </button>
            ))}
          </div>
        </section>
        <section className="analysis">
          <div className="row">
            <h2>{role || "Все ИТ-профессии"}</h2>
            <small>{region || "Все регионы"}</small>
          </div>
          {role === "ИТ-специалист общего профиля" && (
            <p>ИТ-роль указана, но узкая специализация не определена.</p>
          )}
          <div className="metrics summaryCards">
            {[
              ["Вакансии", m.count, "без повторов"],
              [
                "С навыками",
                m.known,
                "из " + num(m.count) + " вакансий",
              ],
            ].map(([label, n, sub]) => (
              <div key={label}>
                <small>{label}</small>
                <strong>{num(n)}</strong>
                {sub && <small>{sub}</small>}
              </div>
            ))}
            <div className="salary">
              <small>Зарплата</small>
              <strong>{m.low && m.high && m.low !== m.high ? num(m.low) + "–" + num(m.high) + " ₽" : money(m)}</strong>
              <small>{m.paid ? "Медиана нижних границ · " + num(m.median) + " ₽" : "Нет медианы"}</small>
            </div>
          </div>
          <SalaryHistogram market={m} />
          {role && <div className="compare">
            <label>Сравнить с профессией{" "}
              <select value={compare} onChange={e=>against(e.target.value)}>
                <option value="">Выберите профессию</option>
                {m.roles.filter(([k])=>k!==role).map(([k])=><option key={k}>{k}</option>)}
              </select>
            </label>
            {compare && m.comparison?.role===compare && <Comparison m={m} role={role}/>}
          </div>}
          <div className="row">
            <h3>Навыки в вакансиях</h3>
            <small>Число и доля вакансий</small>
          </div>
          <div className="kinds">
            {["Все", "Технологии", "Задачи и навыки"].map((k) => (
              <button
                key={k}
                className={k === kind ? "selected" : ""}
                aria-pressed={kind === k}
                onClick={() => {
                  category(k);
                  more(false);
                  filter("");
                  go(1);
                }}
              >
                {k}
              </button>
            ))}
          </div>
          {m.skill_summary?.name === skill && <div className="skillStats">
            <div className="row">
              <b>{skill} · вакансий {num(m.skill_summary.count)}</b>
              <a href="#list">К вакансиям ↓</a>
            </div>
            {m.skill_summary.median && <small>Медиана нижних границ · {num(m.skill_summary.median)} ₽</small>}
            {!role && <div className="filters">{m.skill_summary.roles.map(([name,n]) =>
              <button key={name} className="chip" onClick={()=>{select(name);filter(skill);}}>
                {name} · {num(n)}
              </button>)}</div>}
          </div>}
          {top.slice(0, expand ? undefined : 7).map(([k, n]) => (
            <button
              key={k}
              className={"bar " + (skill === k ? "picked" : "")}
              aria-pressed={skill === k}
              onClick={() => {
                filter(k === skill ? "" : k);
                go(1);
              }}
            >
              <b>{k}</b>
              <span>
                <i style={{ width: (100 * n) / m.count + "%" }} />
              </span>
              <strong>{num(n)}</strong>
              <small>{+((100 * n) / m.count).toFixed(1)}%</small>
            </button>
          ))}
          {!top.length && <p>В этой категории совпадений нет.</p>}
          <div className="row hint">
            <small>Нажмите навык, чтобы отобрать вакансии ниже</small>
            {top.length > 7 && (
              <button className="clear" onClick={() => more(!expand)}>
                {expand ? "Свернуть" : "Все навыки (" + top.length + ")"}
              </button>
            )}
          </div>
          {m.known < m.count && (
            <div className="missing">
              <small>
                В {num(m.count - m.known)} из {num(m.count)} текстов навыки не
                распознаны. Описание может быть кратким или содержать незнакомые
                формулировки.
              </small>
              <button
                className="clear"
                onClick={() => {
                  filter("__empty__");
                  go(1);
                  find("");
                  document.getElementById("list").scrollIntoView();
                }}
              >
                Посмотреть без совпадений ↓
              </button>
            </div>
          )}
        </section>
      </div>
      <section>
        <div className="row"><h2>Технологии, которые встречаются вместе</h2><small>{role||"Все ИТ-профессии"}</small></div>
        <p>Число и доля вакансий группы, в которых упоминаются обе технологии. Показаны до восьми самых частых пар.</p>
        {!m.pairs.length && <p>Совместных упоминаний нет.</p>}
        {m.pairs.map(([a,b,n])=><div className="pair" key={a+"|"+b}>
          <b>{a} <small>↔</small> {b}</b><progress value={n} max={m.pairs[0][2]}/>
          <span>{num(n)} · {+(100*n/m.count).toFixed(1)}%</span>
        </div>)}
      </section>
      <section className="feed" id="list">
        <div className="row">
          <h2>Вакансии · {num(m.matches)}</h2>
          <a href={"/api/export?"+params}>Скачать CSV · все страницы</a>
          <input
            aria-label="Поиск по названию или региону"
            placeholder="Название или регион"
            value={query}
            onChange={(e) => {
              find(e.target.value);
              go(1);
            }}
          />
        </div>
        <div className="filters">
          <small>{role || "Все ИТ-профессии"}</small>
          {skill && (
            <button
              className="clear"
              onClick={() => {
                filter("");
                go(1);
              }}
            >
              {skill === "__empty__" ? "Без совпадений" : skill} ×
            </button>
          )}
          {region && <small>{region}</small>}
          {(role || query || skill || region) && (
            <button className="clear" onClick={() => {select(""); chooseRegion(""); searchRole("");}}>
              Сбросить фильтры
            </button>
          )}
        </div>
        <div className="entry labels">
          <span>Вакансия и регион</span>
          <span>Прогноз NLP</span>
          <span>Навыки</span>
          <span>Зарплата</span>
        </div>
        {m.feed.map((r) => (
          <button className="entry" key={r.id} onClick={() => open(r.id)}>
            <span>
              <strong>{r.title}</strong>
              <small>
                {r.region} · {r.date}
              </small>
            </span>
            <span>{r.role}</span>
            <span>
              <Tags items={r.skills.slice(0, 4)} />
              {r.skills.length > 4 && " +" + (r.skills.length - 4)}
            </span>
            <b>{money(r)} ›</b>
          </button>
        ))}
        {!m.matches && (
          <p>Совпадений нет. Измените поиск или сбросьте фильтры.</p>
        )}
        {m.matches > 12 && (
          <div className="row pager">
            <button disabled={page <= 1} onClick={() => go(page - 1)}>
              ← Назад
            </button>
            <small>
              {page} / {Math.ceil(m.matches / 12)}
            </small>
            <button
              disabled={page * 12 >= m.matches}
              onClick={() => go(page + 1)}
            >
              Дальше →
            </button>
          </div>
        )}
      </section>
      {detail && (
        <Detail mode={s.mode} run={s.run} r={detail} close={() => view(null)} />
      )}
    </>
  );
}
function App() {
  const [tab, page] = useState("market"),
    [search, type] = useState(""),
    [s, set] = useState(null),
    [online, connect] = useState(false),
    [mode, choose] = useState("replay"),
    [rate, speed] = useState(10),
    [cycles, repeat] = useState(1),
    [error, warn] = useState("");
  useEffect(() => {
    let closed = false,
      timer,
      ws;
    function open() {
      ws = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/ws",
      );
      ws.onmessage = (e) => {
        connect(true);
        set(JSON.parse(e.data));
      };
      ws.onclose = () => {
        connect(false);
        if (!closed) timer = setTimeout(open, 2000);
      };
    }
    open();
    return () => {
      closed = true;
      clearTimeout(timer);
      ws.close();
    };
  }, []);
  if (!s) return <div className="empty">Подключаемся к StackPulse…</div>;
  const busy = ["running", "stopping"].includes(s.status);
  async function toggle() {
    try {
      const r = await fetch("/api/" + (busy ? "stop" : "start"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode, rate, cycles, search }),
      });
      warn(r.ok ? "" : "Не удалось изменить состояние потока");
    } catch {
      warn("Связь с сервером потеряна");
    }
  }
  const live = busy ? s.mode === "live" : mode === "live";
  const status = {
    ready: "Готов к запуску",
    running: s.mode === "live" ? "Мониторинг включён" : "Идёт обработка",
    stopping: "Останавливаем",
    stopped: "Источник остановлен",
    finished: s.pending ? "Обработка очереди" : "Обработка завершена",
    error: "Ошибка",
  }[s.status];
  return (
    <>
      <header>
        <span className="logo">∿</span>
        <strong>StackPulse</strong>
        <nav>
          <button
            className={tab === "market" ? "selected" : ""}
            onClick={() => page("market")}
          >
            Рынок вакансий
          </button>
          <button
            className={tab === "stream" ? "selected" : ""}
            onClick={() => page("stream")}
          >
            Поток и нагрузка
          </button>
          <button className={tab==="history"?"selected":""} onClick={()=>page("history")}>История запусков</button>
        </nav>
        <small className={online ? "online" : ""}>
          {online ? "● На связи" : "Переподключение…"}
        </small>
      </header>
      <div className="hero">
        <h1>{tab==="history"?"История запусков":tab === "market" ? "Профессии и навыки" : "Обработка событий"}</h1>
        <p>
          {tab==="history"?"Откройте запуск, чтобы изучить распределение нагрузки, профессии и навыки.":tab === "market"
            ? "Выберите профессию, чтобы увидеть требования работодателей и зарплаты."
            : "Следите за скоростью обработки и очередью. Ниже можно сравнить результаты испытаний."}
        </p>
      </div>
      {tab==="history"?<History current={s.run}/>:<>
      <section className="controls">
        <div className="filters">
          <select
            aria-label="Источник"
            value={busy ? s.mode : mode}
            disabled={busy}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="replay">Архив вакансий</option>
            <option value="live">API Роструда</option>
          </select>
          {live ? (
            <>
              <input
                list="terms"
                maxLength={60}
                aria-label="Запрос к Роструду"
                value={busy ? s.search : search}
                placeholder="Все 10 IT-запросов"
                disabled={busy}
                onChange={(e) => type(e.target.value)}
              />
              <datalist id="terms">
                {s.terms.map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </datalist>
            </>
          ) : (
            <>
              <select
                aria-label="Скорость"
                disabled={busy}
                value={busy ? s.rate : rate}
                onChange={(e) => speed(+e.target.value)}
              >
                {[1, 10, 50, 100, 500, 1000, 5000].map((n) => (
                  <option key={n} value={n}>
                    {num(n)} соб./с
                  </option>
                ))}
              </select>
              <select
                aria-label="Повторы архива"
                disabled={busy}
                value={busy ? s.cycles : cycles}
                onChange={(e) => repeat(+e.target.value)}
              >
                {[1, 5, 10, 20].map((n) => (
                  <option key={n} value={n}>
                    {n} × {num(s.size)}
                  </option>
                ))}
              </select>
            </>
          )}
          <button
            className={busy ? "run stop" : "run"}
            disabled={!online || s.status === "stopping"}
            onClick={toggle}
          >
            {busy ? "■ Остановить" : "▶ Запустить"}
          </button>
          <span className="status">{status}</span>
        </div>
        {live && !busy && (
          <p>
            Пустое поле запускает обход десяти тем по две одновременно. Можно ввести
            свой запрос.
          </p>
        )}
        {s.run && (
          <div className="summary">
            <b>{s.mode === "live" ? "API Роструда" : "Архив 2026"}</b> ·
            Обработано {num(s.total)} из {num(s.sent)} отправленных событий ·
            Обработчиков за запуск {s.workers.length}
          </div>
        )}
        {s.mode === "live" && s.run && (
          <div className="poll">
            <b>
              {s.active_pages?.length ? s.active_pages.join(" / ") : s.term + " · стр. " + s.page}
            </b>{" "}
            ·{" "}
            {s.requesting
              ? "Ждём ответ Роструда · прошло " + Math.max(0, s.now - s.requested) + " с"
              : s.info}{" "}
            {busy &&
              !s.requesting &&
              s.next_poll > 0 &&
              " · Следующий запрос через " +
                Math.max(0, s.next_poll - s.now) +
                " с"}
            <p>
              Пройдено тем {s.completed} из {s.topics} · Полных обходов {s.passes} ·{" "}
              {s.last_ok
                ? "Последний успешный ответ в " + clock(s.last_ok)
                : "Успешных ответов пока нет"}
            </p>
            {!!s.failed_pages?.length && <p role="alert">До следующего обхода отложены {s.failed_pages.map(p=>p.term+" (стр. "+p.page+")").join(", ")}</p>}
            {!!s.history.length && (
              <details>
                <summary>Журнал запросов</summary>
                {s.history.map((r) => (
                  <p key={r.term + "-" + r.page + "-" + r.time}>
                    {clock(r.time)} · {r.term} · стр. {r.page} · {r.info}
                  </p>
                ))}
              </details>
            )}
          </div>
        )}
        {(error || s.status === "error") && (
          <p role="alert">{error || s.info}</p>
        )}
      </section>
      {tab === "market" ? (
        <Market key={s.run} s={s} />
      ) : (
        <>
          <section>
            <div className="metrics">
              <div>
                Отправлено<strong>{num(s.sent)}</strong>
              </div>
              <div>
                Обработано<strong>{num(s.total)}</strong>
              </div>
              <div>
                Ожидают записи<strong>{num(s.pending)}</strong>
              </div>
              <div>
                За минуту<strong>{num(s.minute)}</strong>
              </div>
            </div>
          </section>
          <div className="columns stream">
            <section>
              <div className="row">
                <h2>Скорость обработки</h2>
                <small>событий / с</small>
              </div>
              <Chart data={s.rates} now={s.now} />
            </section>
            <section>
              <Cluster s={s} online={online}/>
            </section>
          </div>
          <Workers loads={s.loads}/>
          <Lab />
          {s.run && <Windows key={s.run} run={s.run}/>}
        </>
      )}
      </>}
      <footer>
        Источник · <a href="https://trudvsem.ru">Портал «Работа в России»</a>,
        открытые данные Роструда ·{" "}
        <a href="https://huggingface.co/datasets/alekseevpavel04/ru-it-vacancies">
          Архив и разметка
        </a>{" "}
        · Прогнозы модели могут содержать ошибки.
      </footer>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
