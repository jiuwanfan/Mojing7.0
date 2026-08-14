import { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  Bell,
  ChevronDown,
  CircleHelp,
  Maximize2,
  MoreHorizontal,
  Plus,
  Workflow
} from 'lucide-react';
import { fetchCanvases, fetchWorkflowWorkspace, type CanvasSummary } from '../api';

interface MainPortalProps {
  onOpenWorkflow: () => void;
  onOpenCanvas: () => void;
  onOpenSavedCanvas: (canvasId: string) => void;
}

type RecentProject = {
  id: string;
  name: string;
  kind: 'workflow' | 'canvas';
  updatedAt?: string;
  previewUrl?: string | null;
  shapeCount?: number;
};

export function MoJingMark({ compact = false }: { compact?: boolean }) {
  return (
    <span className={`mojing-mark${compact ? ' is-compact' : ''}`} aria-hidden="true">
      <i />
      <i />
      <i />
    </span>
  );
}

function formatUpdatedAt(value?: string) {
  if (!value) return '最近更新';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '最近更新';
  const distance = Date.now() - date.getTime();
  const hours = Math.max(1, Math.round(distance / 3_600_000));
  if (hours < 24) return `更新于 ${hours} 小时前`;
  const days = Math.round(hours / 24);
  if (days < 7) return `更新于 ${days} 天前`;
  return `更新于 ${date.toLocaleDateString('zh-CN')}`;
}

function workflowProjects(workspace: Awaited<ReturnType<typeof fetchWorkflowWorkspace>>): RecentProject[] {
  if (!workspace) return [];
  const candidates = [
    ...(Array.isArray(workspace.rootWorkflows) ? workspace.rootWorkflows : []),
    ...(Array.isArray(workspace.groups)
      ? workspace.groups.flatMap((group) => {
          if (!group || typeof group !== 'object') return [];
          const workflows = (group as { workflows?: unknown }).workflows;
          return Array.isArray(workflows) ? workflows : [];
        })
      : [])
  ];
  return candidates
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === 'object'))
    .map((item, index) => ({
      id: String(item.id || `workflow-${index}`),
      name: String(item.name || '未命名工作流'),
      kind: 'workflow' as const,
      updatedAt: typeof item.updatedAt === 'string' ? item.updatedAt : undefined
    }));
}

function canvasProjects(canvases: CanvasSummary[]): RecentProject[] {
  return canvases.filter((canvas) => !canvas.deleted && (canvas.shapeCount > 0 || Boolean(canvas.previewUrl))).map((canvas) => ({
    id: canvas.id,
    name: canvas.title,
    kind: 'canvas',
    updatedAt: canvas.updatedAt,
    previewUrl: canvas.previewUrl,
    shapeCount: canvas.shapeCount
  }));
}

export function MainPortal({ onOpenWorkflow, onOpenCanvas, onOpenSavedCanvas }: MainPortalProps) {
  const [recentProjects, setRecentProjects] = useState<RecentProject[]>([]);
  const [portalNotice, setPortalNotice] = useState('');

  const showPortalNotice = (message: string) => {
    setPortalNotice(message);
    window.setTimeout(() => setPortalNotice((current) => (current === message ? '' : current)), 2200);
  };

  useEffect(() => {
    let disposed = false;
    Promise.allSettled([fetchWorkflowWorkspace(), fetchCanvases()]).then(([workspaceResult, canvasResult]) => {
      if (disposed) return;
      const workflows = workspaceResult.status === 'fulfilled' ? workflowProjects(workspaceResult.value) : [];
      const canvases = canvasResult.status === 'fulfilled' ? canvasProjects(canvasResult.value) : [];
      setRecentProjects([...canvases, ...workflows].slice(0, 3));
    });
    return () => {
      disposed = true;
    };
  }, []);

  const cards = useMemo(() => {
    if (recentProjects.length > 0) return recentProjects;
    return [
      { id: 'empty-workflow', name: '从第一个创意工作流开始', kind: 'workflow' as const },
      { id: 'empty-canvas', name: '建立你的第一张无限画布', kind: 'canvas' as const }
    ];
  }, [recentProjects]);

  const openProject = (project: RecentProject) => {
    if (project.kind === 'workflow') onOpenWorkflow();
    else if (project.id.startsWith('canvas-')) onOpenSavedCanvas(project.id);
    else onOpenCanvas();
  };

  return (
    <main className="main-portal-shell" aria-label="MoJing 主界面">
      <div className="main-portal-atmosphere" aria-hidden="true" />
      <div className="portal-orbit portal-orbit-left" aria-hidden="true"><i /><i /><i /></div>
      <div className="portal-orbit portal-orbit-right" aria-hidden="true"><i /><i /><i /></div>

      <header className="portal-header">
        <div className="portal-header-brand" aria-label="MoJing">
          <MoJingMark compact />
          <strong>MoJing</strong>
        </div>
        <nav className="portal-header-actions" aria-label="账户与帮助">
          <button type="button" aria-label="帮助" title="帮助" onClick={() => showPortalNotice('工作流负责 AI 创作；无限画布完全在本地保存。')}><CircleHelp /></button>
          <button type="button" aria-label="通知" title="通知" onClick={() => showPortalNotice('当前没有新的本地通知。')}><Bell /></button>
          <button type="button" className="portal-account" aria-label="账户菜单" onClick={() => showPortalNotice('当前使用 MoJing 本地模式。')}>
            <span>墨</span><b>MoJing</b><ChevronDown />
          </button>
        </nav>
      </header>

      <div className={`portal-notice${portalNotice ? ' is-visible' : ''}`} role="status" aria-live="polite">
        {portalNotice}
      </div>

      <div className="main-portal-content">
        <section className="portal-hero" aria-labelledby="portal-title">
          <MoJingMark />
          <h1 id="portal-title">MoJing</h1>
          <p className="portal-hero-kicker">AI 驱动的创意工作流平台</p>
          <p className="portal-hero-copy">连接灵感、串联工具，在同一个空间生成无限可能。</p>
          <button type="button" className="portal-primary-action" onClick={onOpenWorkflow}>
            <Plus />
            新建工作流
          </button>
        </section>

        <section className="portal-entry-grid" aria-label="功能入口">
          <button type="button" className="portal-entry-card" onClick={onOpenWorkflow}>
            <span className="portal-entry-symbol is-workflow"><Workflow /></span>
            <span className="portal-entry-copy">
              <strong>工作流</strong>
              <small>从模板或空白开始，搭建你的 AI 工作流</small>
            </span>
            <span className="portal-entry-arrow"><ArrowRight /></span>
          </button>
          <button type="button" className="portal-entry-card" onClick={onOpenCanvas}>
            <span className="portal-entry-symbol is-canvas"><Maximize2 /></span>
            <span className="portal-entry-copy">
              <strong>无限画布</strong>
              <small>自由绘制、整理图片，标注并保留本地版本</small>
            </span>
            <span className="portal-entry-arrow"><ArrowRight /></span>
          </button>
        </section>

        <section className="portal-recent" aria-labelledby="recent-projects-title">
          <div className="portal-section-heading">
            <h2 id="recent-projects-title">最近项目</h2>
            <button type="button" onClick={() => showPortalNotice('完整项目管理会在后续版本开放，当前显示最近使用的项目。')}>全部项目 <ArrowRight /></button>
          </div>
          <div className="portal-project-grid">
            {cards.map((project) => (
              <button key={`${project.kind}-${project.id}`} type="button" className="portal-project-card" onClick={() => openProject(project)}>
                {project.previewUrl ? (
                  <span className="portal-project-preview is-image">
                    <img src={project.previewUrl} alt="" />
                  </span>
                ) : (
                  <span className="portal-project-preview is-empty" aria-hidden="true">
                    <span>{project.kind === 'canvas' ? (project.shapeCount ? '画布内容' : '空白画布') : '工作流'}</span>
                  </span>
                )}
                <span className="portal-project-meta">
                  <strong>{project.name}</strong>
                  <small>{project.kind === 'canvas' ? '无限画布' : formatUpdatedAt(project.updatedAt)}</small>
                </span>
                <span className="portal-project-menu" aria-hidden="true"><MoreHorizontal /></span>
              </button>
            ))}
            <button type="button" className="portal-project-card is-new" onClick={onOpenWorkflow}>
              <span><Plus /></span>
              <strong>新建项目</strong>
            </button>
          </div>
        </section>
      </div>
    </main>
  );
}
