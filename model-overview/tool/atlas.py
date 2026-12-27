"""Source-backed architectural sections, rendered from module anatomy and graph edges."""
from collections import defaultdict
from dataclasses import dataclass
from html import escape

from .layout import units, wrap


WIDTH, MARGIN, GAP = 540, 18, 20
# Top, front, side, outline. The same operation has the same material on both models.
MATERIAL = {
    "slots":    ("#8ed8de", "#326e7c", "#254f64", "#bde9ed"),
    "sequence": ("#a1bdeb", "#4a6794", "#334969", "#c2d8f8"),
    "pyramid":  ("#b2aedf", "#75689d", "#4e466f", "#ddd1f3"),
    "parallel": ("#8ccac3", "#3b766e", "#275551", "#bee8df"),
    "fusion":   ("#ecc78e", "#9c7648", "#674e38", "#f3dba9"),
    "experts":  ("#dfaeca", "#956785", "#674760", "#f4cbe2"),
}
TEXT = "#f1f5fb"
SOFT = "#c8d5e5"


def text(x, y, content, size=13, *, color=TEXT, anchor="start", bold=False):
    return (f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" '
            f'style="fill:{color};font-size:{size}px;font-weight:{650 if bold else 450}">'
            f'{escape(str(content))}</text>')


def path(d, fill, stroke="none", width=.65, extra=""):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width:g}" {extra}/>'


def block(x, y, width, height, depth, material, ticks=0):
    """A solid parallelepiped; y is the upper edge of its front face."""
    top, front, side, light = material
    dx, dy = depth, -depth*.48
    result = [
        path(f'M{x:g} {y:g}h{width:g}v{height:g}h{-width:g}Z', front, light),
        path(f'M{x+width:g} {y:g}l{dx:g} {dy:g}v{height:g}l{-dx:g} {-dy:g}Z', side, light),
        path(f'M{x:g} {y:g}l{dx:g} {dy:g}h{width:g}l{-dx:g} {-dy:g}Z', top, light),
    ]
    # Grid lines describe tensor axes. The caption carries their actual dimensionality.
    for i in range(1, ticks):
        tx = x + width*i/ticks
        result.append(path(f'M{tx:g} {y+height:g}v{-height:g}l{dx:g} {dy:g}', 'none', light,
                           extra='opacity=".43"'))
    if ticks:
        result.append(path(f'M{x+dx/2:g} {y+dy/2:g}h{width:g}', 'none', light,
                           extra='opacity=".6"'))
    return "".join(result)


def fit(value, width, size):
    return wrap(str(value), max(5, int(width / (size*.53))))


def centered_labels(x, y, lines, size=13, color=SOFT):
    return "".join(text(x, y+i*(size+3), line, size, color=color, anchor="middle")
                   for i, line in enumerate(lines))


def caption(node):
    dims = node.get("shape")
    if dims:
        return " × ".join(map(str, dims))
    if "tokens" in node:
        return f'{node["tokens"]} tokens'
    return f'{node["count"]} 个' if "count" in node else ""


def packed_parts(parts, width, kind, marker, output_shape):
    """Side-by-side slot tensors, chained transforms, or counted expert groups."""
    mat = MATERIAL[kind]
    per_row = max(1, int(width / 77))
    if len(parts) == 4 and per_row == 3:
        per_row = 2
    out, y = [], 0
    for base in range(0, len(parts), per_row):
        row = parts[base:base+per_row]
        cell = width / len(row)
        linear = kind == "sequence"
        # A serpentine route connects every step, including the end of a wrapped row.
        reversed_row = linear and (base // per_row) % 2 == 1
        if linear:
            cell = width / min(per_row, len(parts))
        xs = [(i+.5)*cell for i in range(len(row))]
        if reversed_row:
            xs = [width-x for x in xs]
        groups = []
        max_lines = 1
        for i, (part, x) in enumerate(zip(row, xs)):
            value = part.get("value")
            lines = fit(part["label"], cell-9, 13)
            max_lines = max(max_lines, len(lines))
            bw = min(cell-24, 108)
            if kind == "experts":
                n = max(1, min(value or 1, 6))
                bw = min(cell-18, n*23+10)
                step = (bw-8)/n
                for j in range(n):
                    groups.append(block(x-bw/2+j*step,y+14,step-2.5,19,8,mat))
            elif kind == "slots":
                groups.append(block(x-bw/2-3,y+14,bw-6,21,11,mat, ticks=4))
            else:
                # When the final width is explicitly the last axis of a token matrix,
                # draw its exact small token axis on the output face.
                slices = 0
                if (base+i == len(parts)-1 and len(output_shape) == 2 and value == output_shape[1]
                        and type(output_shape[0]) is int and 1 < output_shape[0] <= 16):
                    slices = output_shape[0]
                groups.append(block(x-bw/2-3,y+15,bw-5,20,9,mat,ticks=slices))
            if value is not None:
                if kind == "experts":
                    lines += [f'× {value}']
                    max_lines = max(max_lines, len(lines))
                else:
                    groups.append(text(x,y+29,value,13,anchor="middle",bold=True))
            groups.append(centered_labels(x,y+53,lines))
            if linear and i+1 < len(row):
                direction = -1 if reversed_row else 1
                x1 = x + direction*(bw/2+5)
                x2 = xs[i+1] - direction*(bw/2+6)
                out.append(path(f'M{x1:g} {y+23:g}H{x2:g}',"none",mat[3],1.2,
                                f'marker-end="url(#{marker})"'))
        out.extend(groups)
        row_h = 45 + max_lines*16
        if linear and base+per_row < len(parts):
            # The turn stays outside the labels and arrives at the top of the next block.
            last = xs[-1]
            track = 3 if reversed_row else width-3
            out.append(path(f'M{last:g} {y+10:g}V{y+3:g}H{track:g}V{y+row_h+7:g}H{last:g}v5',
                            "none",mat[3],1.1,f'marker-end="url(#{marker})"'))
        y += row_h + 7
    if kind == "experts":
        # Material groups are candidates of a gate. The gate consumes each represented group.
        # Large layouts can wrap groups; the enclosing bracket identifies membership.
        out.append(path(f'M4 8V{y+4:g}H{width-4:g}V8',"none",mat[2],1.3))
        out.append(path(f'M{width/2:g} {y+4:g}v6',"none",mat[3],1.3))
        gate_width = min(123,width*.52)
        out.append(block((width-gate_width)/2-3,y+14,gate_width,17,6,mat))
        out.append(text(width/2,y+27,"任务门控混合",13,anchor="middle",bold=True))
        y += 36
    return "".join(out), y


def parallel_parts(parts, width):
    mat = MATERIAL["parallel"]
    items, y = [], 0
    for part in parts:
        value = part.get("value")
        margin = 12
        label_width = width-2*margin-18
        if value is not None:
            label_width -= max(35,len(str(value))*8)
        lines = fit(part["label"],label_width,13)
        height = max(21, len(lines)*16+5)
        items.append(block(2,y+8,width-17,height,10,mat))
        for i,line in enumerate(lines):
            items.append(text(margin,y+23+i*16,line))
        if value is not None:
            items.append(text(width-23,y+23,value,13,anchor="end",bold=True))
        y += height+10
    return "".join(items), y+2


def pyramid(parts, width):
    mat = MATERIAL["pyramid"]
    layers, y = [], 0
    values = [p.get("value") for p in parts]
    scaled = all(v is not None for v in values) and max(values)>0
    max_w = width*.54
    for part in parts:
        value = part.get("value")
        bw = max_w*(.13+.87*value/max(values)) if scaled else max_w
        x = 2+(max_w-bw)/2
        label = part["label"] + (f" · {value}" if value is not None else "")
        lines = fit(label,width-max_w-27,13)
        layers.append(block(x,y+10,bw,15,11,mat))
        for i, line in enumerate(lines):
            layers.append(text(max_w+22,y+21+i*16,line))
        y += max(25,len(lines)*16+7)
    return "".join(layers), y+5


def tracked_pyramid(anatomy, width, marker):
    """One horizontal slice per depth; read edges always start in the preceding state."""
    parts, tracks = anatomy["parts"], anatomy["tracks"]
    label_width = min(86, width*.17)
    history_width = min(151, (width-label_width)/(len(tracks)+1))
    lane_width = (width-label_width-history_width)/len(tracks)
    centers = {"main": label_width+history_width/2}
    headers = []
    main_header = fit(anatomy.get("axis","主状态"),history_width-8,13)
    headers.append((centers["main"],main_header,"#ddd1f3"))
    for k, track in enumerate(tracks):
        cx = label_width+history_width+(k+.5)*lane_width
        centers[track["label"]] = cx
        title = fit(track["label"]+" · "+str(track["size"])+" 槽",lane_width-6,13)
        headers.append((cx,title,SOFT))
    out = [centered_labels(cx,14,lines,13,color) for cx,lines,color in headers]
    y = max(len(lines) for _,lines,_ in headers)*16+10
    positions = []
    objects = []
    maximum = max((p.get("value",0) for p in parts),default=0)
    for row, part in enumerate(parts):
        lines = fit(part["label"],label_width-7,13)
        positions.append(y)
        h = max(26, len(lines)*16+3)
        for j,line in enumerate(lines):
            objects.append(text(2,y+16+16*j,line,13,color=SOFT))
        value = part.get("value")
        ratio = value/maximum if maximum and value is not None else 1
        bw = 38+max(0,history_width-57)*ratio
        cx = centers["main"]
        objects.append(block(cx-bw/2-3,y+6,bw,17,7,MATERIAL["pyramid"]))
        if value is not None:
            objects.append(text(cx,y+19,value,13,anchor="middle",bold=True))
        for k,track in enumerate(tracks):
            cx = centers[track["label"]]
            n = max(1,min(12,track["size"]))
            span = min(lane_width-16,14*n)
            cell = span/n
            mat = MATERIAL["slots" if k%2==0 else "sequence"]
            for j in range(n):
                objects.append(block(cx-span/2+j*cell-2,y+7,max(1,cell-1.6),14,5,mat))
        y += h + (26 if row+1 < len(parts) else 0)
    for index, (top,bottom) in enumerate(zip(positions,positions[1:])):
        for cx in centers.values():
            out.append(path(f'M{cx:g} {top+24:g}V{bottom-1:g}',"none","#a8c2d6",1.15,
                            f'marker-end="url(#{marker})" opacity=".77"'))
        for track in tracks:
            target = centers[track["label"]]
            for read in track.get("reads",()):
                source = centers[read]
                if source == target:
                    continue
                direction = 1 if source < target else -1
                x1,x2 = source+direction*12, target-direction*12
                y1,y2 = top+24,bottom-1
                mid = (y1+y2)/2
                d = f'M{x1:g} {y1:g}C{x1:g} {mid:g} {x2:g} {mid:g} {x2:g} {y2:g}'
                title = escape((anatomy.get("axis","主状态") if read=="main" else read)+" → "+track["label"])
                opacity = ".82" if index == 0 else ".47"
                out.append(f'<path d="{d}" fill="none" stroke="#d2bedf" stroke-width="1.25" '
                           f'stroke-dasharray="3 2" opacity="{opacity}" marker-end="url(#{marker})">'
                           f'<title>{title}</title></path>')
    return "".join((*out,*objects)), y+4


def fusion(parts, width):
    mat = MATERIAL["fusion"]
    items = []
    source_width = width*.43
    values = [p.get("value") for p in parts]
    scaled = all(v is not None for v in values) and sum(values)>0
    weights = values if scaled else [1]*len(parts)
    rows = [fit(p["label"] + (f' · {p["value"]}' if "value" in p else ""), source_width-6,13) for p in parts]
    heights = [max(23, len(lines)*16+4) for lines in rows]
    height = sum(heights)
    sink_x = width*.79
    sink_h = min(60,max(22,height*.58))
    boundary = (height-sink_h)/2
    source_y = 0
    for i,(lines,rh,weight) in enumerate(zip(rows,heights,weights)):
        center = source_y+rh/2
        y0, y1 = boundary, boundary+sink_h*weight/sum(weights)
        # Width represents the stated input size. Equal strokes carry unknown magnitudes.
        half = min(rh*.32, max(1.4, (y1-y0)/2))
        sx, ex = source_width+2, sink_x
        mid = (sx+ex)/2
        d=(f'M{sx:g} {center-half:g}C{mid:g} {center-half:g} {mid:g} {y0:g} {ex:g} {y0:g}'
           f'V{y1:g}C{mid:g} {y1:g} {mid:g} {center+half:g} {sx:g} {center+half:g}Z')
        items.append(path(d,mat[1] if i%2 else mat[2],mat[3],.6))
        for j,line in enumerate(lines):
            items.append(text(2,source_y+15+j*16,line))
        source_y += rh
        boundary = y1
    items.append(block(sink_x,(height-sink_h)/2,width-sink_x-12,sink_h,8,mat))
    return "".join(items), height+4


def illustration(node, width, marker):
    anatomy = node.get("anatomy")
    if anatomy:
        parts, kind = anatomy["parts"], anatomy["kind"]
        if kind == "parallel":
            return parallel_parts(parts,width)
        if kind == "pyramid":
            if anatomy.get("tracks"):
                return tracked_pyramid(anatomy,width,marker)
            return pyramid(parts,width)
        if kind == "fusion":
            return fusion(parts,width)
        return packed_parts(parts,width,kind,marker,node.get("shape", ()))
    # Without an internal description render one artifact; no guessed slots, blocks or branches.
    role = {"tensor":"slots", "fusion":"fusion", "aggregate":"fusion","experts":"experts",
            "branch":"parallel","output":"parallel"}.get(node["kind"],"sequence")
    bw = min(width*.77,208)
    return block((width-bw)/2-4,12,bw,20,13,MATERIAL[role],4 if role=="slots" else 0),39


def ranks(nodes, edges):
    parents = defaultdict(list)
    for edge in edges:
        parents[edge["to"]].append(edge["from"])
    pending = list(nodes)
    depths = {}
    while pending:
        ready = [node for node in pending if all(k in depths for k in parents[node["id"]])]
        if not ready:
            raise ValueError("architecture section contains a cycle")
        for node in ready:
            depths[node["id"]] = 1 + max((depths[k] for k in parents[node["id"]]),default=-1)
        pending = [node for node in pending if node["id"] not in depths]
    levels = [[] for _ in range(max(depths.values())+1)]
    for node in nodes:
        levels[depths[node["id"]]].append(node)
    return levels


def module_content(node,width,marker):
    dim = caption(node)
    out = []
    start = 0
    if node.get("conditional"):
        out.append(path(f'M3 9H{width-74:g}', "none", "#d0b5d6", .9, 'stroke-dasharray="4 4"'))
        out.append(text(width-2,13,"条件支路",13,color="#e2c2e7",anchor="end"))
        start = 19
    display_label = node["label"]
    if node.get("conditional"):
        display_label = display_label.removesuffix(" · 条件分支")
    title = fit(display_label,width-4,16)
    for i,line in enumerate(title):
        out.append(text(2,start+18+i*19,line,16,bold=True))
    y = start+23+(len(title)-1)*19
    if dim:
        out.append(text(3,y+11,dim,13,color="#bfd0e4"))
        y += 15
    drawing, height = illustration(node,width-4,marker)
    out.append(f'<g transform="translate(2 {y:g})">{drawing}</g>')
    y += height
    note = node.get("anatomy",{}).get("note")
    if note:
        lines = fit(note,width-4,13)
        for i,line in enumerate(lines):
            out.append(text(3,y+15+i*16,line,13,color=SOFT))
        y += 16*len(lines)+6
    return "".join(out), y+3


@dataclass
class Box:
    node: dict
    row: int
    x: float
    y: float
    width: float
    height: float
    svg: str

    @property
    def port_x(self):
        return self.x+self.width/2


def stage_rows(nodes,edges):
    rows = []
    for level in ranks(nodes,edges):
        pending = []
        for node in level:
            anatomy = node.get("anatomy",{})
            parts = anatomy.get("parts",())
            # Give named slot arrays and multi-input merges the width to read their axes.
            wide = anatomy.get("tracks") or (
                len(parts) >= 5 and anatomy.get("kind") in ("slots","sequence","fusion","experts")
            )
            if pending and wide:
                rows.append(pending)
                pending = []
            pending.append(node)
            if wide or len(pending)==2:
                rows.append(pending)
                pending = []
        if pending:
            rows.append(pending)
    return rows


def render_atlas(nodes,edges,label,prefix,color):
    marker = prefix+"atlas-arrow"
    svg = [f'<defs><marker id="{marker}" viewBox="0 0 7 7" refX="6.7" refY="3.5" '
           f'markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L7 3.5L0 7Z" fill="{color}"/></marker></defs>']
    boxes = {}
    row_bottoms = {}
    y = 7
    for i,row in enumerate(stage_rows(nodes,edges)):
        width = (WIDTH-2*MARGIN-(len(row)-1)*GAP)/len(row)
        for j,node in enumerate(row):
            content,height = module_content(node,width,marker)
            x = MARGIN+j*(width+GAP)
            boxes[node["id"]] = Box(node,i,x,y,width,height,content)
        row_bottoms[i] = max(boxes[n["id"]].y+boxes[n["id"]].height for n in row)
        y = row_bottoms[i]+(34 if edges else 15)
    for index,edge in enumerate(edges):
        a,b = boxes[edge["from"]],boxes[edge["to"]]
        x1,x2=a.port_x,b.port_x
        out_y=row_bottoms[a.row]+7+index%4*3
        route=f'M{x1:g} {a.y+a.height:g}V{out_y:g}'
        if b.row>a.row+1:
            left = (a.port_x if a.width < WIDTH*.8 else b.port_x) < WIDTH/2
            rail = 4+index%3*4
            route+=f'H{rail if left else WIDTH-rail:g}V{b.y-12+index%3*2:g}'
        route+=f'H{x2:g}V{b.y-2:g}'
        role=edge.get("role","data")
        conditional = a.node.get("conditional") or b.node.get("conditional")
        dashed='stroke-dasharray="4 3"' if role!="data" or conditional else ''
        title=escape(a.node["label"]+" → "+b.node["label"]+" "+edge.get("label",""))
        svg.append(f'<path data-edge="{edge["from"]}/{edge["to"]}" data-role="{role}" d="{route}" '
                   f'fill="none" stroke="{color}" opacity=".82" stroke-width="1.4" marker-end="url(#{marker})" '
                   f'{dashed}><title>{title}</title></path>')
    for b in boxes.values():
        node = b.node
        tooltip = node["label"]+" · "+node["function"]+"\n"+"\n".join(
            f'{e["file"]}:{e["start"]}–{e["end"]}' for e in node["evidence"])
        state = ' data-conditional="true" style="filter:saturate(.62)"' if node.get("conditional") else ""
        svg.append(f'<g data-band-top="{b.y:g}" data-band-bottom="{row_bottoms[b.row]:g}"{state} class="atlas-module" data-node="{node["id"]}" data-kind="{node["kind"]}" '
                   f'tabindex="0" role="button" aria-label="{escape(node["label"])}，查看源码" '
                   f'transform="translate({b.x:g} {b.y:g})"><title>{escape(tooltip)}</title>'
                   f'<rect width="{b.width:g}" height="{b.height:g}" fill="transparent"/>{b.svg}'
                   f'<circle data-port-in="" cx="{b.width/2:g}" cy="0" r="2" fill="{color}" opacity=".8"/>'
                   f'<circle data-port-out="" cx="{b.width/2:g}" cy="{b.height:g}" r="2" fill="{color}" opacity=".8"/></g>')
    height = max(b.y+b.height for b in boxes.values())+7
    return (f'<svg class="atlas-scene" viewBox="0 0 {WIDTH} {height:g}" role="group" '
            f'aria-label="{escape(label)}" style="color:{color};width:100%;display:block">'
            +"".join(svg)+"</svg>")
