import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import {
  AlertTriangle,
  ArrowRight,
  ChevronLeft,
  Clock3,
  Filter,
  Info,
  Maximize2,
  Minus,
  Plus,
  RefreshCw,
  RotateCcw,
  X,
} from "lucide-react";
import { authFetch } from "../../auth";
import {
  validatePanoramaResponse,
  type ValidatedPanoramaEdge,
  type ValidatedPanoramaNode,
  type ValidatedPanoramaResponse,
} from "../../utils/competitionValidators";
import useGraphViewport from "../../utils/useGraphViewport";

const API = "/api/platform/storage/api/competition/panorama";

const NODE_COLORS: Record<string, string> = {
  category: "#6D28D9",
  role: "#075ECC",
  skill: "#059669",
  capability: "#D97706",
};

const NODE_BACKGROUNDS: Record<string, string> = {
  category: "#F5F3FF",
  role: "#EFF6FF",
  skill: "#ECFDF3",
  capability: "#FFF7ED",
};

const NODE_DIMENSIONS: Record<string, { width: number; height: number }> = {
  category: { width: 15, height: 6.8 },
  role: { width: 15, height: 6.6 },
  skill: { width: 14, height: 6.2 },
  capability: { width: 15, height: 6.4 },
};

const DEFAULT_DIMENSIONS = { width: 14, height: 6.2 };
const TYPE_ORDER = ["category", "role", "skill", "capability"];
const MAX_ROWS = 8;
const COLUMN_GAP = 4;
const ROW_GAP = 3.7;

const IT_JOB_FAMILIES = [
  { stack: "ai", label: "AI 与算法" },
  { stack: "data", label: "数据工程与分析" },
  { stack: "frontend", label: "前端与客户端" },
  { stack: "backend", label: "后端与基础设施" },
] as const;

const IT_STACKS = new Set<string>(IT_JOB_FAMILIES.map((family) => family.stack));
const IT_FAMILY_LABELS = new Map<string, string>(
  IT_JOB_FAMILIES.map((family) => [family.stack, family.label]),
);

const RELATION_LABELS: Record<string, string> = {
  contains: "包含",
  requires: "需要",
  demonstrates: "体现",
  related_to: "关联",
};

type LayoutNode = ValidatedPanoramaNode & { x: number; y: number };

type ItPanoramaSummary = {
  data: ValidatedPanoramaResponse;
  nodeIdByRoleTitle: Map<string, string>;
};

function normalizeRoleTitle(value: string) {
  return value.replace(/\s+/g, "").toLowerCase();
}

function standardRoleLabel(stack: string, title: string) {
  const value = normalizeRoleTitle(title);
  if (stack === "ai") {
    if (/(大模型|llm|agent|智能体|aigc|提示词|prompt)/i.test(value)) return "大模型与智能体工程师";
    if (/(视觉|图像|cv|ocr|多模态|检测|识别)/i.test(value)) return "计算机视觉算法工程师";
    if (/(nlp|自然语言|语音|文本|对话)/i.test(value)) return "NLP 与语音算法工程师";
    if (/(推荐|搜索|广告|排序|召回|风控)/i.test(value)) return "推荐与搜索算法工程师";
    if (/(机器学习|深度学习|machinelearning|算法)/i.test(value)) return "AI 算法工程师";
    return "AI 应用工程师";
  }
  if (stack === "data") {
    if (/(分析|bi|商业智能|经营)/i.test(value)) return "数据分析师";
    if (/(科学|挖掘|建模)/i.test(value)) return "数据科学家";
    if (/(数仓|仓库|湖仓|etl|离线)/i.test(value)) return "数据仓库工程师";
    if (/(数据库|dba|mysql|oracle)/i.test(value)) return "数据库工程师";
    return "数据工程师";
  }
  if (stack === "frontend") {
    if (/(android|安卓)/i.test(value)) return "Android 工程师";
    if (/(ios|鸿蒙|harmony)/i.test(value)) return "iOS 与鸿蒙工程师";
    if (/(游戏|unity|unreal|ue4|ue5|客户端)/i.test(value)) return "游戏与客户端工程师";
    if (/(设计|ui|ux|交互|视觉)/i.test(value)) return "UI/UX 设计师";
    return "前端工程师";
  }
  if (/(测试|测开|qa|质量|自动化测试)/i.test(value)) return "测试开发工程师";
  if (/(安全|攻防|渗透|风控|合规)/i.test(value)) return "信息安全工程师";
  if (/(运维|sre|devops|云平台|云计算|kubernetes|k8s|基础设施|网络工程)/i.test(value)) return "云平台与运维工程师";
  if (/(架构师|架构专家|技术架构)/i.test(value)) return "软件架构师";
  if (/(java|spring)/i.test(value)) return "Java 后端工程师";
  if (/(golang|go开发|go工程)/i.test(value)) return "Go 后端工程师";
  if (/(python|django|flask)/i.test(value)) return "Python 后端工程师";
  if (/(c\+\+|c语言|c\/c\+\+|系统软件|嵌入式)/i.test(value)) return "C/C++ 系统工程师";
  return "后端开发工程师";
}

function standardRoleId(stack: string, label: string) {
  return `standard-role:${stack}:${encodeURIComponent(label)}`;
}

export function summarizeItPanorama(data: ValidatedPanoramaResponse): ItPanoramaSummary {
  const nodeMap = new Map(data.nodes.map((node) => [node.id, node]));
  const roleToStandardRole = new Map<string, string>();
  const nodeIdByRoleTitle = new Map<string, string>();
  const familyRoleLabels = new Map<string, Set<string>>();
  const standardRoles = new Map<string, { label: string; stack: string; rawLabels: Set<string> }>();

  for (const role of data.nodes) {
    if (role.type !== "role" || !role.stack || !IT_STACKS.has(role.stack)) continue;
    const label = standardRoleLabel(role.stack, role.label);
    const roleId = standardRoleId(role.stack, label);
    roleToStandardRole.set(role.id, roleId);
    nodeIdByRoleTitle.set(normalizeRoleTitle(role.label), roleId);
    if (!familyRoleLabels.has(role.stack)) familyRoleLabels.set(role.stack, new Set());
    familyRoleLabels.get(role.stack)?.add(role.label);
    if (!standardRoles.has(roleId)) {
      standardRoles.set(roleId, { label, stack: role.stack, rawLabels: new Set() });
    }
    standardRoles.get(roleId)?.rawLabels.add(role.label);
  }

  const familyNodes: ValidatedPanoramaNode[] = IT_JOB_FAMILIES
    .filter((family) => familyRoleLabels.has(family.stack))
    .map((family) => ({
      id: `role-family:${family.stack}`,
      type: "category",
      label: family.label,
      stack: family.stack,
      level: null,
      version: null,
      source_ids: [...(familyRoleLabels.get(family.stack) || [])],
    }));

  const roleNodes: ValidatedPanoramaNode[] = [...standardRoles.entries()].map(([id, role]) => ({
    id,
    type: "role",
    label: role.label,
    stack: role.stack,
    level: null,
    version: null,
    source_ids: [...role.rawLabels],
  }));

  const includedNonRoleIds = new Set<string>();
  const edgeSources = new Map<string, Set<string>>();

  const addEdge = (source: string, target: string, relation: string, sourceIds: string[]) => {
    const key = `${source}\u0000${target}\u0000${relation}`;
    if (!edgeSources.has(key)) edgeSources.set(key, new Set());
    for (const sourceId of sourceIds) edgeSources.get(key)?.add(sourceId);
  };

  for (const [roleId, role] of standardRoles) {
    addEdge(`role-family:${role.stack}`, roleId, "contains", [...role.rawLabels]);
  }

  for (const edge of data.edges) {
    const sourceRole = roleToStandardRole.get(edge.source);
    const targetRole = roleToStandardRole.get(edge.target);
    if (!sourceRole && !targetRole) continue;

    const source = sourceRole || edge.source;
    const target = targetRole || edge.target;
    if (sourceRole && targetRole) continue;
    if (!sourceRole) includedNonRoleIds.add(edge.source);
    if (!targetRole) includedNonRoleIds.add(edge.target);
    addEdge(source, target, edge.relation, edge.source_ids);
  }

  let expanded = true;
  while (expanded) {
    expanded = false;
    for (const edge of data.edges) {
      const sourceNode = nodeMap.get(edge.source);
      const targetNode = nodeMap.get(edge.target);
      if (!sourceNode || !targetNode || sourceNode.type === "role" || targetNode.type === "role") continue;
      if (includedNonRoleIds.has(edge.source) && !includedNonRoleIds.has(edge.target)) {
        includedNonRoleIds.add(edge.target);
        expanded = true;
      }
      if (includedNonRoleIds.has(edge.target) && !includedNonRoleIds.has(edge.source)) {
        includedNonRoleIds.add(edge.source);
        expanded = true;
      }
    }
  }

  for (const edge of data.edges) {
    if (includedNonRoleIds.has(edge.source) && includedNonRoleIds.has(edge.target)) {
      addEdge(edge.source, edge.target, edge.relation, edge.source_ids);
    }
  }

  const edges: ValidatedPanoramaEdge[] = [...edgeSources.entries()].map(([key, sourceIds]) => {
    const [source, target, relation] = key.split("\u0000");
    return { source, target, relation, source_ids: [...sourceIds] };
  });
  const nodes = [
    ...familyNodes,
    ...roleNodes,
    ...data.nodes.filter((node) => node.type !== "role" && includedNonRoleIds.has(node.id)),
  ];

  return {
    data: {
      meta: {
        ...data.meta,
        stacks: IT_JOB_FAMILIES
          .map((family) => family.stack)
          .filter((stackName) => data.meta.stacks.includes(stackName)),
      },
      nodes,
      edges,
    },
    nodeIdByRoleTitle,
  };
}

function formatTime(date: Date) {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

function nodeTypeLabel(type: string) {
  if (type === "category") return "岗位大类";
  if (type === "role") return "标准岗位";
  if (type === "capability") return "能力维度";
  return "技能点";
}

function nodeDimensions(type: string) {
  return NODE_DIMENSIONS[type] || DEFAULT_DIMENSIONS;
}

function splitLabel(label: string) {
  const characters = Array.from(label || "未命名节点");
  if (characters.length <= 9) return [characters.join("")];
  const firstLineLength = Math.min(9, Math.ceil(characters.length / 2));
  const first = characters.slice(0, firstLineLength).join("");
  const remaining = characters.slice(firstLineLength);
  const second = remaining.length > 10
    ? `${remaining.slice(0, 9).join("")}…`
    : remaining.join("");
  return [first, second];
}

function layoutNodes(validNodes: ValidatedPanoramaNode[]): LayoutNode[] {
  if (!validNodes.length) return [];

  const groups = new Map<string, ValidatedPanoramaNode[]>();
  for (const type of TYPE_ORDER) groups.set(type, []);
  for (const node of validNodes) {
    const type = TYPE_ORDER.includes(node.type) ? node.type : "skill";
    groups.get(type)?.push({ ...node, type });
  }

  const result: LayoutNode[] = [];
  let groupStartX = 4;

  for (const type of TYPE_ORDER) {
    const sorted = [...(groups.get(type) || [])].sort((a, b) =>
      (a.label || "").localeCompare(b.label || "", "zh-CN"),
    );
    const dimensions = nodeDimensions(type);
    const columnCount = Math.max(1, Math.ceil(sorted.length / MAX_ROWS));
    const groupWidth =
      columnCount * dimensions.width + Math.max(0, columnCount - 1) * COLUMN_GAP;

    sorted.forEach((node, index) => {
      const column = Math.floor(index / MAX_ROWS);
      const row = index % MAX_ROWS;
      const rowsInColumn = Math.min(MAX_ROWS, sorted.length - column * MAX_ROWS);
      const columnHeight =
        rowsInColumn * dimensions.height + Math.max(0, rowsInColumn - 1) * ROW_GAP;
      const startY = Math.max(4, (86 - columnHeight) / 2 + 4);
      result.push({
        ...node,
        x: groupStartX + column * (dimensions.width + COLUMN_GAP),
        y: startY + row * (dimensions.height + ROW_GAP),
      });
    });

    groupStartX += Math.max(groupWidth, dimensions.width) + 16;
  }

  return result;
}

function graphBounds(nodes: LayoutNode[]) {
  if (!nodes.length) return { minX: 0, minY: 0, maxX: 100, maxY: 90 };
  let minX = Number.POSITIVE_INFINITY;
  let minY = Number.POSITIVE_INFINITY;
  let maxX = Number.NEGATIVE_INFINITY;
  let maxY = Number.NEGATIVE_INFINITY;

  for (const node of nodes) {
    const { width, height } = nodeDimensions(node.type);
    minX = Math.min(minX, node.x);
    minY = Math.min(minY, node.y);
    maxX = Math.max(maxX, node.x + width);
    maxY = Math.max(maxY, node.y + height);
  }

  return { minX: minX - 4, minY: minY - 5, maxX: maxX + 4, maxY: maxY + 5 };
}

function nodeCenter(node: LayoutNode) {
  const { width, height } = nodeDimensions(node.type);
  return { x: node.x + width / 2, y: node.y + height / 2 };
}

function edgePath(source: LayoutNode, target: LayoutNode) {
  const sourceDimensions = nodeDimensions(source.type);
  const targetDimensions = nodeDimensions(target.type);
  const sourceIsLeft = source.x <= target.x;
  const startX = sourceIsLeft ? source.x + sourceDimensions.width : source.x;
  const endX = sourceIsLeft ? target.x : target.x + targetDimensions.width;
  const startY = source.y + sourceDimensions.height / 2;
  const endY = target.y + targetDimensions.height / 2;
  const controlOffset = Math.max(6, Math.abs(endX - startX) * 0.42);
  const controlOneX = sourceIsLeft ? startX + controlOffset : startX - controlOffset;
  const controlTwoX = sourceIsLeft ? endX - controlOffset : endX + controlOffset;
  return `M ${startX} ${startY} C ${controlOneX} ${startY}, ${controlTwoX} ${endY}, ${endX} ${endY}`;
}

function isInteractiveTarget(target: EventTarget | null) {
  return target instanceof Element &&
    Boolean(target.closest(".rcg__node-group, button, select, input, a, .rcg__detail-drawer"));
}

export default function RoleCapabilityGraph() {
  const [data, setData] = useState<ValidatedPanoramaResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [updated, setUpdated] = useState("");
  const [stack, setStack] = useState("all");
  const [level, setLevel] = useState("all");
  const [version, setVersion] = useState("all");
  const [filteredEdgeCount, setFilteredEdgeCount] = useState(0);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [focusedNodeId, setFocusedNodeId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const canvasRef = useRef<HTMLDivElement>(null);
  const nodeIdByRoleTitleRef = useRef(new Map<string, string>());
  const viewport = useGraphViewport(canvasRef);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (stack !== "all") params.set("stack", stack);
      if (level !== "all") params.set("level", level);
      if (version !== "all") params.set("version", version);
      const response = await authFetch(params.size ? `${API}?${params}` : API);
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || `服务返回 HTTP ${response.status}`);
      }
      const validated = await validatePanoramaResponse(response) as
        ValidatedPanoramaResponse & { _filteredEdges?: number };
      const summarized = summarizeItPanorama(validated);
      nodeIdByRoleTitleRef.current = summarized.nodeIdByRoleTitle;
      setData(summarized.data);
      setFilteredEdgeCount(validated._filteredEdges || 0);
      setUpdated(formatTime(new Date()));
      setSelectedNodeId(null);
      setFocusedNodeId(null);
      setDrawerOpen(false);
    } catch (caught) {
      const message = caught instanceof Error ? caught.message : "无法加载岗位能力图谱数据";
      setError(message);
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [level, stack, version]);

  useEffect(() => {
    void load();
  }, [load]);

  const meta = data?.meta;
  const nodes = useMemo(() => layoutNodes(data?.nodes || []), [data?.nodes]);
  const nodeMap = useMemo(() => new Map(nodes.map((node) => [node.id, node])), [nodes]);
  const validEdges = useMemo(
    () => (data?.edges || []).filter((edge) => nodeMap.has(edge.source) && nodeMap.has(edge.target)),
    [data?.edges, nodeMap],
  );
  const skippedEdgeCount =
    (data?.edges.length || 0) - validEdges.length + filteredEdgeCount;
  const bounds = useMemo(() => graphBounds(nodes), [nodes]);
  const boundsKey = `${bounds.minX}:${bounds.minY}:${bounds.maxX}:${bounds.maxY}`;
  const selectedNode = selectedNodeId ? nodeMap.get(selectedNodeId) || null : null;

  const adjacency = useMemo(() => {
    const next = new Map<string, Set<string>>();
    for (const edge of validEdges) {
      if (!next.has(edge.source)) next.set(edge.source, new Set());
      if (!next.has(edge.target)) next.set(edge.target, new Set());
      next.get(edge.source)?.add(edge.target);
      next.get(edge.target)?.add(edge.source);
    }
    return next;
  }, [validEdges]);

  const relatedNodeIds = useMemo(
    () => selectedNodeId ? adjacency.get(selectedNodeId) || new Set<string>() : new Set<string>(),
    [adjacency, selectedNodeId],
  );
  const relatedEdges = useMemo(
    () => selectedNodeId
      ? validEdges.filter((edge) => edge.source === selectedNodeId || edge.target === selectedNodeId)
      : [],
    [selectedNodeId, validEdges],
  );
  const relatedEdgeKeys = useMemo(
    () => new Set(relatedEdges.map((edge) => `${edge.source}:${edge.target}:${edge.relation}`)),
    [relatedEdges],
  );

  const counts = useMemo(() => ({
    category: nodes.filter((node) => node.type === "category").length,
    role: nodes.filter((node) => node.type === "role").length,
    skill: nodes.filter((node) => node.type === "skill").length,
    capability: nodes.filter((node) => node.type === "capability").length,
  }), [nodes]);

  useEffect(() => {
    if (loading || !nodes.length) return;
    const frame = requestAnimationFrame(() => viewport.fitToBounds(bounds));
    return () => cancelAnimationFrame(frame);
  }, [boundsKey, loading, nodes.length, viewport.fitToBounds]);

  const selectNode = useCallback((node: LayoutNode) => {
    setSelectedNodeId(node.id);
    setFocusedNodeId(node.id);
    setDrawerOpen(true);
  }, []);

  const clearSelection = useCallback(() => {
    setSelectedNodeId(null);
    setFocusedNodeId(null);
    setDrawerOpen(false);
  }, []);

  const jumpToNode = useCallback((nodeId: string) => {
    const node = nodeMap.get(nodeId);
    if (!node) return;
    setSelectedNodeId(node.id);
    setFocusedNodeId(node.id);
    setDrawerOpen(true);
    viewport.centerOn(nodeCenter(node));
  }, [nodeMap, viewport.centerOn]);

  useEffect(() => {
    const requestedTitle = sessionStorage.getItem("talentmatch-capability-job-title") || "";
    if (!requestedTitle || !nodes.length) return;
    const requested = normalizeRoleTitle(requestedTitle);
    const nodeId = nodeIdByRoleTitleRef.current.get(requested);
    const target = nodeId ? nodeMap.get(nodeId) : undefined;
    if (target) jumpToNode(target.id);
    sessionStorage.removeItem("talentmatch-capability-job-title");
  }, [jumpToNode, nodes]);

  const startPan = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    if (isInteractiveTarget(event.target)) return;
    event.currentTarget.focus({ preventScroll: true });
    event.currentTarget.setPointerCapture(event.pointerId);
    viewport.startPan(event.clientX, event.clientY);
  }, [viewport.startPan]);

  const finishPan = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    viewport.endPan();
  }, [viewport.endPan]);

  const resetFilters = useCallback(() => {
    setStack("all");
    setLevel("all");
    setVersion("all");
  }, []);

  const hasFilters = stack !== "all" || level !== "all" || version !== "all";
  const hasGraph = nodes.length > 0;

  return (
    <section className="rcg" aria-label="岗位能力图谱">
      <header className="rcg__titlebar rcg__titlebar--actions-only" aria-label="岗位能力图谱">
        <div className="rcg__summary" aria-label="图谱摘要">
          <span><i className="rcg__summary-dot rcg__summary-dot--category" />{counts.category} 个岗位大类</span>
          <span><i className="rcg__summary-dot rcg__summary-dot--role" />{counts.role} 个标准岗位</span>
          <span><i className="rcg__summary-dot rcg__summary-dot--skill" />{counts.skill} 个技能点</span>
          <span><i className="rcg__summary-dot rcg__summary-dot--capability" />{counts.capability} 个能力维度</span>
          <span className="rcg__updated"><Clock3 size={13} />{updated || "等待数据"}</span>
        </div>
      </header>

      <div className="rcg__toolbar">
        <div className="rcg__filters">
          <span className="rcg__toolbar-label"><Filter size={14} />筛选</span>
          <label>
            <span className="sr-only">IT 岗位分类</span>
            <select value={stack} onChange={(event) => setStack(event.target.value)}>
              <option value="all">全部 IT 岗位</option>
              {(meta?.stacks || []).map((item) => (
                <option key={item} value={item}>{IT_FAMILY_LABELS.get(item) || item}</option>
              ))}
            </select>
          </label>
          {(meta?.levels || []).length > 0 && (
            <label>
              <span className="sr-only">级别</span>
              <select value={level} onChange={(event) => setLevel(event.target.value)}>
                <option value="all">全部级别</option>
                {(meta?.levels || []).map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
          )}
          {(meta?.versions || []).length > 1 && (
            <label>
              <span className="sr-only">数据月份</span>
              <select value={version} onChange={(event) => setVersion(event.target.value)}>
                <option value="all">全部数据月份</option>
                {(meta?.versions || []).map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
          )}
          {hasFilters && <button className="rcg__text-button" onClick={resetFilters}>清除筛选</button>}
          {skippedEdgeCount > 0 && (
            <span className="rcg__filter-note" title="无效或无对应节点的关系未展示">
              已忽略 {skippedEdgeCount} 条无效关系
            </span>
          )}
        </div>
        <div className="rcg__toolbar-actions">
          {selectedNode && (
            <button onClick={clearSelection}><RotateCcw size={14} />取消选择</button>
          )}
          <button onClick={() => void load()} disabled={loading}>
            <RefreshCw className={loading ? "spin" : ""} size={14} />
            {loading ? "更新中" : "刷新数据"}
          </button>
        </div>
      </div>

      <div className="rcg__main">
        {error && (
          <div className="rcg__error-banner" role="alert">
            <AlertTriangle size={18} />
            <div><strong>图谱加载失败</strong><span>{error}</span></div>
            <button onClick={() => void load()}>重试</button>
          </div>
        )}

        {loading && (
          <div className="rcg__center-state" role="status" aria-busy="true">
            <RefreshCw className="spin" size={28} />
            <h2>正在整理图谱关系</h2>
            <p>加载岗位大类、标准岗位、技能点与能力维度数据</p>
          </div>
        )}

        {!loading && !error && !hasGraph && (
          <div className="rcg__center-state">
            <Info size={28} />
            <h2>当前筛选下暂无图谱数据</h2>
            <p>可以清除筛选条件或重新加载数据。</p>
            <button onClick={hasFilters ? resetFilters : () => void load()}>
              {hasFilters ? "清除筛选" : "重新加载"}
            </button>
          </div>
        )}

        <div
          ref={canvasRef}
          className={`rcg__canvas${viewport.isPanning ? " rcg__canvas--panning" : ""}`}
          tabIndex={0}
          aria-label="岗位能力关系画布。滚轮缩放，拖动空白区域平移，双击空白区域适配全部内容。"
          onPointerDown={startPan}
          onPointerMove={(event) => viewport.movePan(event.clientX, event.clientY)}
          onPointerUp={finishPan}
          onPointerCancel={finishPan}
          onDoubleClick={(event) => {
            if (!isInteractiveTarget(event.target)) viewport.fitToBounds(bounds);
          }}
          onClick={(event) => {
            if (!isInteractiveTarget(event.target) && !viewport.isPanning) {
              setSelectedNodeId(null);
              setFocusedNodeId(null);
            }
          }}
        >
          {hasGraph && (
            <svg
              className="rcg__svg"
              viewBox={viewport.viewBox}
              preserveAspectRatio="xMidYMid meet"
              role="img"
              aria-label="岗位大类、标准岗位、技能点与能力维度的关系图谱"
            >
              <g className="rcg__edges">
                {validEdges.map((edge) => {
                  const source = nodeMap.get(edge.source);
                  const target = nodeMap.get(edge.target);
                  if (!source || !target) return null;
                  const key = `${edge.source}:${edge.target}:${edge.relation}`;
                  const isRelated = relatedEdgeKeys.has(key);
                  const isDimmed = Boolean(selectedNodeId) && !isRelated;
                  return (
                    <path
                      key={key}
                      d={edgePath(source, target)}
                      className={`rcg__edge${isRelated ? " rcg__edge--related" : ""}`}
                      opacity={isDimmed ? 0.1 : 1}
                    >
                      <title>{`${source.label} ${RELATION_LABELS[edge.relation] || edge.relation} ${target.label}`}</title>
                    </path>
                  );
                })}
              </g>

              <g className="rcg__nodes">
                {nodes.map((node) => {
                  const { width, height } = nodeDimensions(node.type);
                  const color = NODE_COLORS[node.type] || "#667085";
                  const background = NODE_BACKGROUNDS[node.type] || "#F8FAFC";
                  const isSelected = selectedNodeId === node.id;
                  const isRelated = relatedNodeIds.has(node.id);
                  const isDimmed = Boolean(selectedNodeId) && !isSelected && !isRelated;
                  const lines = splitLabel(node.label);
                  return (
                    <g
                      key={node.id}
                      className="rcg__node-group"
                      role="button"
                      tabIndex={0}
                      aria-label={`${nodeTypeLabel(node.type)}：${node.label}`}
                      aria-pressed={isSelected}
                      opacity={isDimmed ? 0.24 : 1}
                      onFocus={() => setFocusedNodeId(node.id)}
                      onBlur={() => setFocusedNodeId((current) => current === node.id ? null : current)}
                      onPointerDown={(event) => event.stopPropagation()}
                      onClick={(event) => {
                        event.stopPropagation();
                        selectNode(node);
                      }}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          selectNode(node);
                        }
                      }}
                    >
                      {focusedNodeId === node.id && (
                        <rect
                          className="rcg__node-focus"
                          x={node.x - 0.7}
                          y={node.y - 0.7}
                          width={width + 1.4}
                          height={height + 1.4}
                          rx={1.5}
                        />
                      )}
                      <rect
                        className="rcg__node-card"
                        x={node.x}
                        y={node.y}
                        width={width}
                        height={height}
                        rx={1.15}
                        fill={isSelected || isRelated ? background : "#FFFFFF"}
                        stroke={isSelected ? color : isRelated ? color : "#CBD5E1"}
                        strokeWidth={isSelected ? 0.34 : isRelated ? 0.22 : 0.14}
                      />
                      <circle
                        cx={node.x + 1.35}
                        cy={node.y + 1.35}
                        r={0.48}
                        fill={color}
                      />
                      <text
                        x={node.x + 2.25}
                        y={node.y + 1.68}
                        fill={color}
                        fontSize={0.92}
                        fontWeight={700}
                      >
                        {nodeTypeLabel(node.type)}
                      </text>
                      <text
                        className="rcg__node-label"
                        x={node.x + width / 2}
                        y={node.y + (lines.length === 1 ? 4.3 : 3.65)}
                        textAnchor="middle"
                        fill="#172033"
                        fontSize={1.16}
                        fontWeight={isSelected ? 700 : 600}
                      >
                        {lines.map((line, index) => (
                          <tspan key={line} x={node.x + width / 2} dy={index === 0 ? 0 : 1.45}>
                            {line}
                          </tspan>
                        ))}
                      </text>
                    </g>
                  );
                })}
              </g>
            </svg>
          )}

          {hasGraph && (
            <>
              <div className="rcg__legend" aria-label="图例">
                {TYPE_ORDER.map((type) => (
                  <span key={type}>
                    <i style={{ backgroundColor: NODE_COLORS[type] }} />
                    {nodeTypeLabel(type)}
                  </span>
                ))}
              </div>
              <div className="rcg__zoom-controls" aria-label="画布缩放">
                <button onClick={viewport.zoomOut} disabled={!viewport.canZoomOut} title="缩小" aria-label="缩小">
                  <Minus size={15} />
                </button>
                <output aria-label="当前缩放比例">{Math.round(viewport.viewport.scale * 100)}%</output>
                <button onClick={viewport.zoomIn} disabled={!viewport.canZoomIn} title="放大" aria-label="放大">
                  <Plus size={15} />
                </button>
                <button onClick={() => viewport.fitToBounds(bounds)} title="适配全部内容" aria-label="适配全部内容">
                  <Maximize2 size={15} />
                </button>
              </div>
              {!drawerOpen && selectedNode && (
                <button
                  className="rcg__detail-trigger"
                  onClick={() => setDrawerOpen(true)}
                  aria-label="展开节点详情"
                >
                  <ChevronLeft size={16} />查看详情
                </button>
              )}
            </>
          )}
        </div>

        {drawerOpen && selectedNode && (
          <aside id="rcg-detail-drawer" className="rcg__detail-drawer" aria-label="节点详情">
            <div className="rcg__detail-header">
              <div>
                <span
                  className={`rcg__node-type-badge rcg__node-type-badge--${selectedNode.type}`}
                >
                  {nodeTypeLabel(selectedNode.type)}
                </span>
                <h2>{selectedNode.label}</h2>
                <p>该节点连接 {relatedEdges.length} 条岗位能力关系</p>
              </div>
              <button onClick={() => setDrawerOpen(false)} aria-label="收起节点详情">
                <X size={17} />
              </button>
            </div>

            <div className="rcg__detail-body">
              <section className="rcg__detail-section">
                <h3>基本信息</h3>
                <dl className="rcg__detail-list">
                  <div><dt>节点类型</dt><dd>{nodeTypeLabel(selectedNode.type)}</dd></div>
                  {selectedNode.stack && <div><dt>技术栈</dt><dd>{selectedNode.stack}</dd></div>}
                  {selectedNode.level && <div><dt>级别</dt><dd>{selectedNode.level}</dd></div>}
                  {selectedNode.version && <div><dt>版本</dt><dd>{selectedNode.version}</dd></div>}
                  <div><dt>关联节点</dt><dd>{relatedNodeIds.size} 个</dd></div>
                  <div>
                    <dt>{selectedNode.type === "category" ? "包含原始岗位" : selectedNode.type === "role" ? "归纳岗位" : "来源证据"}</dt>
                    <dd>{selectedNode.source_ids.length} {selectedNode.type === "category" || selectedNode.type === "role" ? "个" : "条"}</dd>
                  </div>
                </dl>
              </section>

              <section className="rcg__detail-section rcg__detail-relations">
                <div className="rcg__detail-section-title">
                  <h3>关联关系</h3>
                  <span>{relatedEdges.length}</span>
                </div>
                {relatedEdges.length ? (
                  <div className="rcg__relation-list">
                    {relatedEdges.map((edge) => {
                      const otherId = edge.source === selectedNode.id ? edge.target : edge.source;
                      const otherNode = nodeMap.get(otherId);
                      if (!otherNode) return null;
                      return (
                        <button
                          key={`${edge.source}:${edge.target}:${edge.relation}`}
                          onClick={() => jumpToNode(otherId)}
                        >
                          <span className="rcg__relation-copy">
                            <small>{RELATION_LABELS[edge.relation] || edge.relation}</small>
                            <strong>{otherNode.label}</strong>
                            <em>{nodeTypeLabel(otherNode.type)}</em>
                          </span>
                          <ArrowRight size={16} />
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <p className="rcg__detail-empty">当前节点暂无关联关系。</p>
                )}
              </section>

              {selectedNode.source_ids.length > 0 && (
                <details className="rcg__detail-sources">
                  <summary>
                    {selectedNode.type === "category" ? "查看包含岗位" : selectedNode.type === "role" ? "查看归纳岗位" : "查看来源证据"}
                    （{selectedNode.source_ids.length}）
                  </summary>
                  <div>
                    {selectedNode.source_ids.map((sourceId) => <code key={sourceId}>{sourceId}</code>)}
                  </div>
                </details>
              )}
            </div>
          </aside>
        )}
      </div>
    </section>
  );
}
