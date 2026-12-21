import React, { useEffect, useState } from "react";

const num = x => x == null ? "—" : x.toLocaleString("ru-RU");
const names = {STABLE:"Стабильна", PREPARING_REBALANCING:"Перераспределение",
  COMPLETING_REBALANCING:"Назначение разделов", EMPTY:"Нет обработчиков",
  UNKNOWN:"Нет данных", DEAD:"Неактивна"};

function usePoll(url, delay) {
  const [data, set] = useState(null);
  const [failed, fail] = useState(false);
  useEffect(() => {
    let closed = false, timer;
    set(null);
    async function refresh() {
      try {
        const res = await fetch(url);
        if (!res.ok) throw Error();
        const value = await res.json();
        if (!closed) { set(value); fail(false); }
      } catch {
        if (!closed) fail(true);
      }
      if (!closed) timer = setTimeout(refresh, delay);
    }
    refresh();
    return () => { closed = true; clearTimeout(timer); };
  }, [url, delay]);
  return [data, failed];
}

function WorkerControl({cluster, fresh}) {
  const target = cluster?.target;
  const [draft, choose] = useState(null);
  const [saving, save] = useState(false);
  const [error, warn] = useState("");
  useEffect(() => { choose(null); warn(""); }, [target]);
  const count = draft ?? target;
  const disabled = !fresh || saving || !target;
  async function apply() {
    save(true);
    warn("");
    try {
      const result = await fetch("/api/scale", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({count}),
      });
      if (!result.ok) throw Error();
    } catch {
      warn("Не удалось изменить число обработчиков. Повторите попытку.");
    } finally {
      save(false);
    }
  }
  return <>
    <div className="workerControl" role="group" aria-label="Количество обработчиков">
      <span>Обработчики</span>
      <button aria-label="Уменьшить число обработчиков" disabled={disabled || count <= 1}
        onClick={() => choose(count - 1)}>−</button>
      <output>{count ?? "—"}</output>
      <button aria-label="Увеличить число обработчиков" disabled={disabled || count >= 8}
        onClick={() => choose(count + 1)}>+</button>
      <button className="apply" disabled={disabled || count === target}
        onClick={apply}>{saving ? "Сохраняем…" : "Применить"}</button>
    </div>
    {error && <small role="alert">{error}</small>}
    {fresh && target && cluster.members.length !== target &&
      <small role="status">Сейчас активно {cluster.members.length}, выбрано {target}. </small>}
  </>;
}

export function Cluster({s, online}) {
  const c=s.cluster;
  const fresh=online && c?.time && s.now-c.time<=5 && c.state!=="UNKNOWN";
  const rate=s.rates.filter(r=>r.t>=s.now-5 && r.t<s.now)
    .reduce((acc,r)=>acc+Number(r.n),0)/5;
  return <>
    <h2>Обработка событий</h2>
    <dl className="streamStats">
      <dt>За последние 5 секунд</dt><dd>{num(rate)} соб./с</dd>
      <dt>Средняя задержка</dt><dd>{s.total?num(s.latency)+" мс":"—"}</dd>
      <dt>Задержка для 95% событий</dt><dd>{s.total?num(s.p95)+" мс":"—"}</dd>
      <dt>Активных обработчиков</dt><dd>{fresh?c.members.length:"—"}</dd>
      <dt>Очередь Kafka</dt><dd>{fresh?num(c.lag):"—"}</dd>
    </dl>
    <WorkerControl cluster={c} fresh={fresh}/>
    <small>{fresh?"Группа Kafka · "+(names[c.state]||"Обновление"):"Нет свежих данных от Kafka"}</small>
  </>;
}

export function Windows({run}) {
  const [seconds,choose] = useState(60);
  const [data,failed] = usePoll("/api/window?"+new URLSearchParams({run,seconds}),3000);
  const cur=data?.current, prev=data?.previous;
  const delta=n=>n>0?"+"+num(n):num(n);
  return <section>
    <div className="row">
      <h2>ИТ-вакансии за интервал</h2>
      <div className="filters">{[[60,"1 мин"],[300,"5 мин"],[900,"15 мин"],[0,"Весь запуск"]].map(([n,label])=>
        <button key={n} className={seconds===n?"selected":""} onClick={()=>choose(n)}>{label}</button>)}</div>
    </div>
    <p>По времени записи в ClickHouse. В каждом интервале учитывается последняя версия вакансии.</p>
    {failed && <p role="alert">Не удалось обновить интервал</p>}
    {cur && <>
      <h3>{num(cur.count)} вакансий · Медиана зарплаты «от» {cur.paid?num(cur.median)+" ₽":"—"}</h3>
      {prev && <p>За предыдущие {seconds/60} мин · {num(prev.count)} вакансий · {prev.paid?num(prev.median)+" ₽":"—"}</p>}
      {cur.top.slice(0,7).map(([skill,count])=>{
        const prior=prev?.top.find(([name])=>name===skill)?.[1];
        return <div className="pair" key={skill}>
          <b>{skill}</b><progress value={count} max={cur.count}/>
          <span>{count} {prev?.count>0 && <small> · {prior?delta(count-prior):"новый"}</small>}</span>
        </div>;
      })}
      {!cur.count && <p>В этом интервале записей нет. Выберите более длинный интервал или запустите поток.</p>}
      {prev?.count>0 && <small>Справа показано изменение числа вакансий с навыком. «Новый» означает отсутствие в предыдущем интервале.</small>}
    </>}
  </section>;
}

function Results({rows}) {
  const [metric,select]=useState("speed");
  const fields={speed:"Событий/с",seconds:"Время, с",delay:"Средняя, мс",p95:"P95, мс"};
  const peak=Math.max(1,...rows.map(r=>r[metric]));
  return <>
    <div className="filters">{Object.entries(fields).map(([k,label])=>
      <button className={metric===k?"selected":""} key={k} onClick={()=>select(k)}>{label}</button>)}</div>
    <div className="wide"><table>
      <thead><tr><th>Событий</th><th>Обр.</th><th>{fields[metric]}</th><th>Ускорение</th><th>Эффективность</th></tr></thead>
      <tbody>{rows.map(r=>{
        const base=rows.find(x=>x.total===r.total && x.workers===1);
        const ratio=base?r.speed/base.speed:null;
        return <tr key={r.run}>
          <td>{num(r.total)}</td><td>{r.workers}</td>
          <td><div className="measure"><progress value={r[metric]} max={peak}/><b>{num(r[metric])}</b></div></td>
          <td>{ratio?num(+ratio.toFixed(2))+"×":"—"}</td>
          <td>{ratio?Math.round(100*ratio/r.workers)+"%":"—"}</td>
        </tr>;
      })}</tbody>
    </table></div>
    <small>Ускорение относительно одного обработчика при том же объёме. Эффективность равна ускорению, делённому на число обработчиков.</small>
  </>;
}

export function Lab() {
  const [data,failed]=usePoll("/api/lab",2000);
  const [id,pick]=useState("");
  const reports=data?.reports||[];
  const active=reports.find(r=>r.id===id)||reports[0];
  const title=r=>r.mode==="scale"?"Масштабирование":"Отключение";
  const done=active?.rows[0];
  return <>
    <section id="scaling">
      <div className="row">
        <h2>Масштабирование и восстановление</h2>
        {!!reports.length && <select aria-label="Испытание" value={active.id} onChange={e=>pick(e.target.value)}>
          {reports.map(r=><option key={r.id} value={r.id}>{title(r)} · {new Date(r.updated*1000).toLocaleString("ru-RU")}</option>)}
        </select>}
      </div>
      {failed && <p role="alert">Не удалось обновить результаты</p>}
      {!active && <p>Результатов испытаний пока нет.</p>}
      {active && <>
        <p role={active.status==="error"?"alert":"status"}>{active.status==="error"?"Испытание прервано":active.phase}</p>
        {active.mode==="scale" ? <Results rows={active.rows}/> : <>
          {active.steps.map(step=><article className="phase" key={step.title}>
            <div className="row"><b>{step.title} {step.elapsed>0 && "· "+num(step.elapsed)+" с"}</b>
            <small>Записано {num(step.total)} · В очереди {num(step.lag)}</small></div>
            <small>Активных обработчиков · {step.members.length}</small>
          </article>)}
          {done && <h3>Проверены все номера от 1 до {num(done.total)} · Уникальных вакансий {num(done.vacancies)} · {num(done.seconds)} с</h3>}
        </>}
      </>}
      {data?.errors.length>0 && <details className="why">
        <summary>Отклонённые сообщения за неделю · последние {data.errors.length}</summary>
        {data.errors.map(e=><p key={e.partition_id+"-"+e.event_offset}>
          {new Date(e.timestamp*1000).toLocaleString("ru-RU")} · {e.reason}
        </p>)}
      </details>}
    </section>
  </>;
}
