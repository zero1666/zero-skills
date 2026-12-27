// Each panel uses the same sample-day domain. A path ends at the last observed
// day before a gap, even when the next available observation is close in value.
function drawMetricComparison(container, curves, axis, onSelect) {
  const ns = "http://www.w3.org/2000/svg";
  const size = {width: 460, height: 210, left: 56, right: 442, top: 16, bottom: 170};
  const sources = curves.map(curve => ({
    ...curve, points: curve.points.filter(p => Number.isInteger(p.x)).slice().sort((a, b) => a.x - b.x)
  }));
  const days = [...new Set(sources.flatMap(curve => curve.points.map(point => point.x)))].sort((a, b) => a-b);
  const first = days[0], last = days[days.length-1];
  const panels = [];
  let selected = null;

  function svgNode(name, attrs, content) {
    const node = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value != null) node.setAttribute(key, String(value));
    }
    if (content != null) node.textContent = content;
    return node;
  }

  function dayLabel(x, full = false) {
    if (axis === "window") return x === 0 ? "截止日" : "前 " + (-x) + " 天";
    const iso = new Date(x * 86400000).toISOString().slice(0, 10);
    return full || last-first > 180 ? iso : iso.slice(5);
  }

  function hasMetric(point, key) {
    return Number.isFinite(point[key]) && point[key] >= 0 && point[key] <= 1 &&
      (point[key + "_n"] == null || point[key + "_n"] > 0);
  }

  function yDomain(values) {
    let lo = values[0], hi = values[0];
    for (const value of values) {
      lo = Math.min(lo, value);
      hi = Math.max(hi, value);
    }
    const pad = Math.max((hi-lo)*.08, .0001);
    lo = Math.max(0, lo-pad);
    hi = Math.min(1, hi+pad);
    const rough = (hi-lo)/4, unit = 10 ** Math.floor(Math.log10(rough));
    const scale = [1, 2, 2.5, 5, 10].find(n => n*unit >= rough) || 10;
    const step = unit*scale;
    const min = Math.max(0, Math.floor(lo/step)*step);
    const max = Math.min(1, Math.ceil(hi/step)*step);
    const digits = Math.min(6, Math.max(0, Math.ceil(-Math.log10(step)) + (scale === 2.5 ? 1 : 0)));
    return {min, max, step, digits};
  }

  function xPos(x) {
    return first === last ? (size.left+size.right)/2 :
      size.left+(x-first)/(last-first)*(size.right-size.left);
  }

  function mark(curve, x, y, large = false) {
    const r = large ? 5.2 : 3.7;
    const attrs = {stroke: curve.color, "stroke-width": large ? 2.5 : 1.7, fill: "#101b2b"};
    switch (curve.symbol) {
      case "diamond":
        return svgNode("path", {...attrs, d: `M${x} ${y-r-1}l${r+1} ${r+1} ${-r-1} ${r+1} ${-r-1} ${-r-1}Z`});
      case "triangle":
        return svgNode("path", {...attrs, d:`M${x} ${y-r-1}l${r+1} ${2*r+1}h${-2*r-2}Z`});
      case "square":
        return svgNode("rect", {...attrs, x:x-r, y:y-r, width:r*2, height:r*2});
      default:
        return svgNode("circle", {...attrs, cx:x, cy:y, r});
    }
  }

  function nearest(x) {
    // Sparse observation dates can be months apart. Snap to an observation, never to a filled-in sample day.
    let a = 0, b = days.length-1;
    while (a < b) {
      const mid = (a+b) >> 1;
      if (days[mid] < x) a = mid+1;
      else b = mid;
    }
    return a && x-days[a-1] <= days[a]-x ? days[a-1] : days[a];
  }

  function select(x) {
    if (!days.length || !Number.isFinite(x)) return;
    selected = nearest(x);
    for (const panel of panels) {
      panel.svg.setAttribute("aria-valuenow", selected);
      panel.svg.setAttribute("aria-valuetext", dayLabel(selected, true));
      if (!panel.cursor) continue;
      const px = xPos(selected);
      panel.cursor.setAttribute("x1", px);
      panel.cursor.setAttribute("x2", px);
      panel.cursor.removeAttribute("visibility");
      const onDay = panel.marks.get(selected) || [];
      panel.highlight.replaceChildren(...onDay.map(([curve, py]) => mark(curve, px, py, true)));
    }
  }

  function activate(x) {
    if (x === undefined || x === selected) return;
    select(x);
    if (onSelect) onSelect(selected);
  }

  function bindSelection(panel, key) {
    if (!days.length) return;
    const svg = panel.svg;
    svg.setAttribute("tabindex","0");
    svg.setAttribute("role","slider");
    svg.setAttribute("aria-label", key.toUpperCase()+" 观测日");
    svg.setAttribute("aria-valuemin", first);
    svg.setAttribute("aria-valuemax", last);
    svg.style.touchAction = "pan-y";
    function pick(event) {
      const matrix = svg.getScreenCTM();
      if (!matrix) return;
      const point = svg.createSVGPoint();
      point.x = event.clientX;
      point.y = event.clientY;
      const px = point.matrixTransform(matrix.inverse()).x;
      const x = first + (px-size.left)/(size.right-size.left)*(last-first);
      activate(nearest(x));
    }
    svg.addEventListener("pointerdown", pick);
    svg.addEventListener("pointermove", event => {
      if (event.pointerType === "mouse" || event.buttons === 1) pick(event);
    });
    svg.addEventListener("keydown", event => {
      const index = Math.max(0, days.indexOf(selected));
      const target = {ArrowLeft:index-1, ArrowDown:index-1, ArrowRight:index+1, ArrowUp:index+1,
                      Home:0, End:days.length-1}[event.key];
      if (target === undefined) return;
      event.preventDefault();
      activate(days[Math.max(0, Math.min(days.length-1, target))]);
    });
  }

  function drawPanel(key) {
    const figure = document.createElement("figure");
    figure.className = "metric-panel";
    figure.dataset.metric = key;
    figure.style.cssText = "margin:0;min-width:0";
    const header = document.createElement("figcaption");
    header.className = "metric-panel-title";
    header.textContent = key.toUpperCase();
    const svg = svgNode("svg", {
      viewBox: `0 0 ${size.width} ${size.height}`, class: "metric-plot", "data-metric":key,
      style:"display:block;width:100%;height:auto;font:12px system-ui,sans-serif"
    });
    const panel = {svg, marks:new Map()};
    const values = [];
    const missing = [];
    for (const curve of sources) {
      const observations = curve.points.filter(p => hasMetric(p,key));
      for (const p of observations) values.push(p[key]);
      if (!observations.length) missing.push(curve.label);
    }
    if (missing.length) {
      const hint = document.createElement("small");
      hint.className = "metric-panel-missing";
      hint.textContent = " · "+missing.length+" 条曲线缺数";
      hint.title = missing.join("、");
      header.append(hint);
    }
    figure.append(header, svg);
    panels.push(panel);
    bindSelection(panel, key);
    if (!values.length) {
      svg.append(svgNode("text",{x:size.width/2,y:96,"text-anchor":"middle",class:"metric-empty",
                                style:"fill:#a9bbd2"},"暂无 "+key.toUpperCase()+" 观测值"));
      return figure;
    }
    const dom = yDomain(values);
    const yPos = v => size.bottom-(v-dom.min)/(dom.max-dom.min)*(size.bottom-size.top);
    for (let i=0; dom.min+i*dom.step <= dom.max+dom.step*1e-6; i++) {
      const value = dom.min+i*dom.step;
      const py = yPos(value);
      svg.append(svgNode("line",{x1:size.left,x2:size.right,y1:py,y2:py,stroke:"#34445a","stroke-opacity":.8}),
                 svgNode("text",{x:size.left-7,y:py+4,"text-anchor":"end",style:"fill:#b7c8db"},
                         value.toFixed(dom.digits)));
    }
    // Linear calendar scale with both endpoints, including periods without observations.
    const span = last-first+1;
    const ticks = span <= 5 ? span : 4;
    for (let i=0; i<ticks; i++) {
      const x = ticks === 1 ? first : first+Math.round((last-first)*i/(ticks-1));
      const px = xPos(x);
      svg.append(svgNode("line",{x1:px,x2:px,y1:size.bottom,y2:size.bottom+4,stroke:"#8a9bb0"}),
                 svgNode("text",{x:px,y:size.bottom+20,style:"fill:#b7c8db",
                   "text-anchor":ticks>1 && i===ticks-1 ? "end" : "middle"},dayLabel(x)));
    }
    panel.cursor = svgNode("line",{class:"metric-cursor", y1:size.top,y2:size.bottom,
                                  stroke:"#bed3e6","stroke-dasharray":"2 3",visibility:"hidden"});
    svg.append(panel.cursor);
    for (const [index,curve] of sources.entries()) {
      const group = svgNode("g", {class:"metric-series","data-curve":index});
      const symbols = [];
      const segments = [];
      let previous = null;
      for (const point of curve.points) {
        if (!hasMetric(point,key)) { previous = null; continue; }
        const x = xPos(point.x), y = yPos(point[key]);
        if (previous && point.x === previous.x+1) {
          segments.push(`M${xPos(previous.x)} ${yPos(previous[key])}L${x} ${y}`);
        }
        const symbol = mark(curve,x,y);
        symbol.dataset.pointX = point.x;
        symbol.append(svgNode("title",{},curve.label+" · "+point.day+" · "+key.toUpperCase()+" "+point[key]));
        symbols.push(symbol);
        if (!panel.marks.has(point.x)) panel.marks.set(point.x,[]);
        panel.marks.get(point.x).push([curve,y]);
        previous = point;
      }
      if (segments.length) {
        group.append(svgNode("path",{d:segments.join(" "),stroke:curve.color,fill:"none","stroke-width":2.3,
                                    "stroke-dasharray":curve.dash || null,"stroke-linecap":"round"}));
      }
      group.append(...symbols);
      svg.append(group);
    }
    panel.highlight = svgNode("g",{class:"metric-highlight","pointer-events":"none","aria-hidden":"true"});
    svg.append(panel.highlight);
    return figure;
  }

  container.replaceChildren(drawPanel("auc"),drawPanel("gauc"));
  if (days.length) select(last);
  return {select};
}
