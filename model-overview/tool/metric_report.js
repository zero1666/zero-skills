// Select a scene and prediction target once for all runs in the comparison.
function mountMetricReport(report) {
  const scene = byId("metric-scene"), task = byId("metric-task"), axis = byId("metric-axis");
  const period = byId("metric-period");
  const dayNumber = day => Date.parse(day + "T00:00:00Z") / 86400000;
  const scores = v => Number.isFinite(v) ? v.toFixed(5) : "—";
  const counts = v => Number.isFinite(v) ? v.toLocaleString("zh-CN") : "—";
  const palette = ["#83d9c4","#c4a4f1","#efbd81","#81b9ed","#ea9eac","#c4cf80"];
  const symbols = ["circle","diamond","square","triangle"];
  const dashes = ["","6 4","2 4","8 3 2 3"];
  const models = report.runs.map((run,index)=>{
    const first = Math.min(...run.series.map(s=>dayNumber(s.points[0].day)));
    const last = Math.max(...run.series.map(s=>dayNumber(s.points[s.points.length-1].day)));
    return {run,index,first,last,heads:[...new Set(run.series.map(s=>s.head || ""))]};
  });

  function options(select, values) {
    const previous = select.value;
    select.replaceChildren(...values.map(v=>new Option(v,v)));
    if (values.includes(previous)) select.value = previous;
  }
  function tableRow(cells) {
    const tr = element("tr");
    tr.append(...cells.map(value=>element("td",value)));
    return tr;
  }
  function measured(point, key) {
    return point && point[key+"_n"] !== 0 ? scores(point[key]) : "—";
  }
  function values(point) {
    return [point?.day || "—",measured(point,"auc"),measured(point,"gauc"),
      counts(point?.auc_n),counts(point?.gauc_n)];
  }
  function legend(curve) {
    const item = element("div"), key = element("div","","metric-key");
    const icon = document.createElementNS("http://www.w3.org/2000/svg","svg");
    icon.setAttribute("viewBox","0 0 36 16");
    icon.setAttribute("aria-hidden","true");
    const line = document.createElementNS(icon.namespaceURI,"path");
    line.setAttribute("d","M1 8H35");
    line.setAttribute("stroke",curve.color);
    line.setAttribute("stroke-width","2");
    line.setAttribute("stroke-dasharray",curve.dash || "none");
    const mark = document.createElementNS(icon.namespaceURI,"path");
    const shapes = {diamond:"M18 3l5 5-5 5-5-5z",square:"M14 4h8v8h-8z",
      triangle:"M18 3l5 9H13z",circle:"M22 8a4 4 0 1 0-8 0a4 4 0 1 0 8 0"};
    mark.setAttribute("d",shapes[curve.symbol]);
    mark.setAttribute("fill","#101b29");
    mark.setAttribute("stroke",curve.color);
    mark.setAttribute("stroke-width","2");
    icon.append(line,mark);
    key.append(icon,document.createTextNode(curve.label));
    const dates = curve.points.map(p=>p.day);
    let coverage = "所选周期暂无观测";
    if (dates.length) {
      const range = dates[0]+(dates.length>1 ? " — "+dates[dates.length-1] : "");
      coverage = range+" · "+dates.length+" 个样本日";
    }
    item.append(key,element("div",coverage,"metric-period"));
    return item;
  }
  function render() {
    const curves = [], measuredDays = [];
    for (const model of models) {
      const run = model.run;
      const start = period.value === "all" ? model.first : model.last-Number(period.value)+1;
      const matched = run.series.filter(s=>s.scene===scene.value && (s.target || s.task)===task.value);
      const runDates = new Set();
      for (const series of matched.length ? matched : [null]) {
        const head = Math.max(0,model.heads.indexOf(series?.head || ""));
        const label = [run.label || run.name,series?.head].filter(Boolean).join(" · ");
        const points = [];
        for (const p of series?.points || []) {
          const date = dayNumber(p.day);
          if (date < start || !((Number.isFinite(p.auc) && p.auc_n!==0) ||
                                (Number.isFinite(p.gauc) && p.gauc_n!==0))) continue;
          runDates.add(p.day);
          points.push({...p,x:axis.value==="date" ? date : date-model.last});
        }
        curves.push({label,points,task:series?.task,symbol:symbols[(model.index+head)%symbols.length],
          color:palette[model.index%palette.length],dash:dashes[head%dashes.length]});
      }
      if (runDates.size) measuredDays.push(runDates);
    }
    byId("metric-legend").replaceChildren(...curves.map(legend));
    const note = [];
    if (measuredDays.length>1 && ![...measuredDays[0]].some(day=>measuredDays.every(set=>set.has(day)))) {
      note.push("各模型没有共同样本日，可看窗口内趋势，绝对高低也受样本构成影响。");
    }
    note.push("周期以各模型在报告中的最后一个样本日为截止日。");
    byId("metric-note").textContent = note.join("");
    function readDay(x) {
      byId("metric-day").textContent = axis.value==="date"
        ? new Date(x*86400000).toISOString().slice(0,10)+" 的观测值"
        : (x===0 ? "各自截止日" : "各自截止日前 "+(-x)+" 天")+"的观测值";
      byId("metric-values").replaceChildren(...curves.map(curve=>
        tableRow([curve.label,...values(curve.points.find(p=>p.x===x))])));
    }
    drawMetricComparison(byId("metric-chart"),curves,axis.value,readDay);
    const last = Math.max(...curves.filter(c=>c.points.length).map(c=>c.points[c.points.length-1].x));
    if (Number.isFinite(last)) readDay(last);
    else {
      byId("metric-day").textContent = "所选周期暂无有效观测";
      byId("metric-values").replaceChildren();
    }
    byId("metric-observations").replaceChildren(...curves.flatMap(c=>c.points.map(p=>
      tableRow([c.label,c.task,...values(p),p.observed]))));
  }

  function updateTasks() {
    const coverage = new Map();
    for (const {run} of models) {
      const targets = new Set(run.series.filter(s=>s.scene===scene.value).map(s=>s.target || s.task));
      for (const name of targets) coverage.set(name,(coverage.get(name) || 0)+1);
    }
    options(task,[...coverage.keys()].sort((a,b)=>coverage.get(b)-coverage.get(a)));
    render();
  }
  options(scene,[...new Set(models.flatMap(({run})=>run.series.map(s=>s.scene)))]);
  if (!axis.dataset.chosen) {
    const overlap = Math.max(...models.map(m=>m.first)) <= Math.min(...models.map(m=>m.last));
    axis.value = overlap ? "date" : "window";
  }
  byId("metric-source").replaceChildren(...models.map(({run})=>{
    const section = element("div");
    section.append(element("strong",run.name),element("p",run.note),element("code",run.session),element("code",run.source));
    return section;
  }));
  scene.onchange = updateTasks;
  task.onchange = render;
  period.onchange = render;
  axis.onchange = ()=>{axis.dataset.chosen="true";render();};
  byId("metric-title").textContent = report.title;
  updateTasks();
}
