// 为什么有这个文件：连接导航外壳与真实业务页签，并用路由守卫保持同一套项目状态。
// 它解决什么问题：顶栏、弹窗、项目工作区与全局页面已抽离，会话与路由仍在这里装配。
import { Suspense, useEffect, useRef, useState } from 'react';
import { App as AntApp, Button, Form, Result } from 'antd';
import { AppstoreOutlined, BookOutlined, CheckSquareOutlined, PlusOutlined, SettingOutlined } from '@ant-design/icons';
import { ApiError, isRequestFailureCurrent, request, userFacingMessage } from '../shared/api';
import { deadlineForApi, projectFields } from '../project/project-form';
import type { Account, ApplicationSession, Evidence, Job, Project, SlaTemplate, Workspace } from '../shared/types';
import { freezeWorkspace, projectAccessLost } from '../project/project-team';
import { LazyAppShell as AppShell } from './lazy-routes';
import { companyCollectionMutationVersion, companyReadSessionMatches, visibleCompanyCollection, type CompanyCollectionSnapshot, type CompanyOwnedSnapshot, type LibraryReadState, type LibraryWriteVersion } from '../library/library-review';
import type { TemplateReadState } from '../library/template-review';
import { readAuthorizedCompanyData, readAuthorizedProject, readSessionCollection, readTrustedSession, requireProjectTab, requireSessionAction, requireSessionRoute, sessionAllowsAction, sessionAllowsRoute, sessionAllowsProjectTab, sessionHomeRoute, workspaceWithSessionPermissions } from './session-navigation';
import { commitAddress, globalPath, normalizePath, parseAppPath, projectBootPending, projectPath, routeAfterLogin, settledProjectWorkspace, type HistoryMode } from './app-route'; import { applyBeforeUnload, decideNavigation, historyStep, leaveCopy, readHistoryIndex } from './leave-guard';
import { Forbidden403, SkeletonView } from '../status/StatusViews'; import { canCreateProject, checkRoutePermission, formatForbiddenReason, getSystemRoleLabel, normalizeSystemRole } from '../shell/route-guard';
import { deriveBreadcrumbs, onEnterProjectCollapse, readStoredSidebarCollapsed, resolveInitialSidebarCollapsed, writeStoredSidebarCollapsed } from '../shell/responsive.ts';
import { Can, CanProvider } from '../shell/Can'; import { LoginScreen } from './LoginScreen'; import { passwordLogin, revokeSession, type PasswordPolicy } from './login-auth-core';
import { BootScreen } from './BootScreen';
import { clearStoredToken, readStoredToken, saveStoredToken } from '../shared/auth-token';
import { PasswordChangeScreen } from './PasswordChangeScreen';
import { relatedBidConflict } from '../project/related-bid-core'; import { askRelatedBidReason } from '../project/RelatedBidPrompt';
import { AppHeaderActions } from '../shell/AppHeaderActions'; import { AppModals } from '../shell/AppModals';
import { ProjectWorkspaceContent } from './ProjectWorkspaceContent'; import { GlobalPagesContent } from './GlobalPagesContent';
import { fetchCompanySettings } from '../admin/company-settings-api';
import { shouldShowCompanyLabel } from '../admin/company-provision-core';

const navigation = [ { id: 'workbench', name: '工作台', icon: <AppstoreOutlined /> }, { id: 'knowledge', name: '知识库', icon: <BookOutlined /> }, { id: 'admin.rules', name: '管理', icon: <SettingOutlined /> } ];

export default function App() {
  const { message, modal } = AntApp.useApp();
  const [sessionBoot, setSessionBoot] = useState(() => Boolean(readStoredToken()));
  const [bootError, setBootError] = useState<string | null>(null);
  const [loginNotice, setLoginNotice] = useState<string | null>(null);
  const bootStarted = useRef(false);
  const [token, setToken] = useState<string | null>(null); const [user, setUser] = useState<Account | null>(null);
  const [pendingChange, setPendingChange] = useState<{ token: string; username: string; policy: PasswordPolicy | null } | null>(null);
  const [applicationSession, setApplicationSession] = useState<ApplicationSession | null>(null); const [denied, setDenied] = useState<string | null>(null);
  const [deniedDetails, setDeniedDetails] = useState<{ role?: string; roleLabel?: string; path?: string; reason?: string; projectName?: string } | null>(null);
  const [projects, setProjects] = useState<Project[]>([]); const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [librarySnapshot, setLibrarySnapshot] = useState<CompanyOwnedSnapshot<Evidence>>({ company_id: '', items: [], revision: 0 });
  const [templatesSnapshot, setTemplatesSnapshot] = useState<CompanyOwnedSnapshot<SlaTemplate>>({ company_id: '', items: [], revision: 0 });
  const activeLibrary = visibleCompanyCollection(librarySnapshot, user?.company_id ?? ''); const activeTemplates = visibleCompanyCollection(templatesSnapshot, user?.company_id ?? '');
  const { items: library, revision: libraryRevision } = activeLibrary; const { items: slaTemplates, revision: slaTemplatesRevision } = activeTemplates;
  const [jobs, setJobs] = useState<Job[]>([]); const [busy, setBusy] = useState(false); const [loading, setLoading] = useState(false);
  const [nav, setNav] = useState('workbench'); const [tab, setTab] = useState('overview');
  const [companyDetailId, setCompanyDetailId] = useState<string | null>(null);
  const [companyDisplayName, setCompanyDisplayName] = useState<string | null>(null);
  const [collapsed, setCollapsed] = useState<boolean>(() => resolveInitialSidebarCollapsed({ isInProject: (typeof window !== 'undefined' ? window.location.pathname : '/').startsWith('/projects/'), storedValue: readStoredSidebarCollapsed(), defaultGlobalCollapsed: true }));
  function handleCollapseChange(nextCollapsed: boolean) { setCollapsed(nextCollapsed); writeStoredSidebarCollapsed(nextCollapsed); }
  const [missing, setMissing] = useState<string | null>(null); const [search, setSearch] = useState('');
  const [taskDrawer, setTaskDrawer] = useState(false); const [createOpen, setCreateOpen] = useState(false);
  const [modelConfigModalOpen, setModelConfigModalOpen] = useState(false); const [ragflowConfigModalOpen, setRagflowConfigModalOpen] = useState(false);
  const [editorDirty, setEditorDirty] = useState(false); const dirtyRef = useRef(false); const armedLeave = useRef(false);
  const addressRef = useRef(normalizePath(window.location.pathname)); const displayedPathRef = useRef(normalizePath(window.location.pathname));
  // Route state must be synchronous at popstate boundaries; React's loading/workspace state
  // can still describe the previous page when another history event immediately arrives.
  const pendingRoute = useRef(false);
  const indexRef = useRef(readHistoryIndex(window.history.state) ?? 0); const ignorePop = useRef(false); const pendingLeave = useRef<{ path: string; step: number; fromIndex: number } | null>(null); const prompting = useRef(false);
  const [accessLost, setAccessLost] = useState(false); const [createForm] = Form.useForm();
  const epoch = useRef(0); const sessionRequest = useRef(0); const projectId = useRef<string | null>(null); const activeToken = useRef<string | null>(null);
  const currentAuthorization = useRef<ApplicationSession | null>(null);
  const currentSession = useRef({ company_id: user?.company_id ?? '', account_id: user?.id ?? '' }); currentSession.current = { company_id: user?.company_id ?? '', account_id: user?.id ?? '' };
  const currentLibrary = useRef({ company_id: activeLibrary.company_id, revision: libraryRevision, account_id: user?.id ?? '' }); currentLibrary.current = { company_id: activeLibrary.company_id, revision: libraryRevision, account_id: user?.id ?? '' };
  const currentTemplates = useRef({ company_id: activeTemplates.company_id, revision: slaTemplatesRevision, account_id: user?.id ?? '' }); currentTemplates.current = { company_id: activeTemplates.company_id, revision: slaTemplatesRevision, account_id: user?.id ?? '' };

  function clearCompanyData() {
    setLibrarySnapshot({ company_id: '', items: [], revision: 0 }); setTemplatesSnapshot({ company_id: '', items: [], revision: 0 });
    currentLibrary.current = { company_id: '', revision: 0, account_id: '' }; currentTemplates.current = { company_id: '', revision: 0, account_id: '' };
    setProjects([]); setJobs([]); setCompanyDisplayName(null);
  }

  useEffect(() => {
    const companyId = user?.company_id;
    const role = applicationSession?.user?.primary_role || user?.role;
    if (!token || !companyId || !shouldShowCompanyLabel(role)) {
      setCompanyDisplayName(null);
      return;
    }
    let cancelled = false;
    void fetchCompanySettings(companyId, token)
      .then(settings => {
        if (!cancelled) setCompanyDisplayName(settings.company_name || null);
      })
      .catch(() => {
        if (!cancelled) setCompanyDisplayName(null);
      });
    return () => { cancelled = true; };
  }, [token, user?.company_id, applicationSession?.user?.primary_role, user?.role]);
  function logout() {
    setSessionBoot(false);
    clearStoredToken();
    setBootError(null);
    epoch.current++; currentSession.current = { company_id: '', account_id: '' }; clearCompanyData();
    dirtyRef.current = false; armedLeave.current = false; pendingRoute.current = false; displayedPathRef.current = normalizePath(window.location.pathname);
    activeToken.current = null; currentAuthorization.current = null; setApplicationSession(null); setDenied(null);
    if (typeof setDeniedDetails === 'function') setDeniedDetails(null);
    setToken(null); setUser(null); setWorkspace(null); setEditorDirty(false); projectId.current = null; setCreateOpen(false); setTaskDrawer(false);
  }
  function report(error: unknown) {
    if (!isRequestFailureCurrent(error, activeToken.current)) return;
    message.error(userFacingMessage(error));
    if (error instanceof ApiError && error.status === 401) logout();
  }
  useEffect(() => {
    if (readHistoryIndex(window.history.state) === null) window.history.replaceState({ app: true, idx: indexRef.current }, '', window.location.pathname);
  }, []);
  useEffect(() => {
    function openLeave(path: string, step: number, fromIndex: number) {
      prompting.current = true;
      modal.confirm({
        title: leaveCopy.title, content: leaveCopy.content, okText: leaveCopy.okText, cancelText: leaveCopy.cancelText,
        onOk: () => { prompting.current = false; armedLeave.current = true; pendingLeave.current = null; ignorePop.current = true; indexRef.current = fromIndex + step; window.history.go(step); followRef.current(path, 'none'); },
        onCancel: () => { prompting.current = false; pendingLeave.current = null; },
      });
    }
    function onLeave(event: BeforeUnloadEvent) { applyBeforeUnload(dirtyRef.current, event); }
    function onPop() {
      if (ignorePop.current) { ignorePop.current = false; const held = pendingLeave.current; if (held && !prompting.current) openLeave(held.path, held.step, held.fromIndex); return; }
      if (!activeToken.current) return;
      const incoming = window.location.pathname; const toIndex = readHistoryIndex(window.history.state); const fromIndex = indexRef.current;
      if (decideNavigation({ dirty: dirtyRef.current, currentPath: displayedPathRef.current, nextPath: incoming, confirmed: false }).proceed) {
        if (toIndex !== null) indexRef.current = toIndex; followRef.current(incoming, 'none'); return;
      }
      const step = historyStep(fromIndex, toIndex); if (step === null) return;
      ignorePop.current = true; if (!prompting.current) pendingLeave.current = { path: incoming, step, fromIndex }; window.history.go(-step);
    }
    window.addEventListener('beforeunload', onLeave); window.addEventListener('popstate', onPop);
    return () => { window.removeEventListener('beforeunload', onLeave); window.removeEventListener('popstate', onPop); };
  }, [modal]);

  async function loadSession(currentToken = activeToken.current, selectedProject?: string) {
    if (!currentToken) throw new ApiError(401, 'SESSION_REQUIRED', '请重新登录。');
    const start = epoch.current; const generation = ++sessionRequest.current; let result: ApplicationSession;
    const isCurrent = () => start === epoch.current && generation === sessionRequest.current && currentToken === activeToken.current;
    try {
      result = await readTrustedSession(() => request<ApplicationSession>(`/api/v1/session${selectedProject ? `?project_id=${encodeURIComponent(selectedProject)}` : ''}`, currentToken), isCurrent);
      // Recheck at adoption, not only inside the async reader: another history intent can
      // start between its resolution and this continuation.
      if (!isCurrent()) throw new Error('读取期间登录会话或页面已变化，旧权限未载入。');
    } catch (error) {
      if (isCurrent()) {
        if (error instanceof ApiError && error.status === 401) report(error);
        else if (projectAccessLost(error)) {
          currentAuthorization.current = null; setWorkspace(previous => previous ? freezeWorkspace(previous) : previous);
          if (selectedProject) setApplicationSession(previous => previous ? { ...previous, project_access: undefined } : previous);
          else { setApplicationSession(null); clearCompanyData(); setDenied(error instanceof Error ? error.message : '当前会话无法核验访问权限。'); }
        }
      }
      throw error;
    }
    if (currentSession.current.account_id && (currentSession.current.account_id !== result.user.id || currentSession.current.company_id !== result.user.company_id)) {
      epoch.current++; pendingRoute.current = false; clearCompanyData(); setWorkspace(null); setAccessLost(false); projectId.current = null; setEditorDirty(false);
    }
    currentSession.current = { company_id: result.user.company_id, account_id: result.user.id };
    if (selectedProject || currentAuthorization.current?.user.role !== result.user.role || !sessionAllowsRoute(result, 'workbench')) {
      setWorkspace(previous => previous ? workspaceWithSessionPermissions(previous, result) : previous);
    }
    currentAuthorization.current = result; setApplicationSession(result); setUser(result.user); return result;
  }
  async function refreshGlobal(currentToken = activeToken.current, authorization?: ApplicationSession) {
    if (!currentToken) return;
    const approved = authorization ?? await loadSession(currentToken); const company = approved.scope.active_company_id; const account = approved.user.id; const start = epoch.current;
    const results = await readAuthorizedCompanyData(approved, {
      projects: () => request<{ projects: Project[] }>('/api/v1/projects', currentToken),
      library: () => request<CompanyCollectionSnapshot<Evidence>>('/api/v1/library', currentToken),
      templates: () => request<CompanyCollectionSnapshot<SlaTemplate>>('/api/v1/sla/templates', currentToken),
      jobs: () => request<{ jobs: Job[] }>('/api/v1/jobs', currentToken),
    });
    if (!companyReadSessionMatches({ epoch: start, company_id: company, account_id: account }, { epoch: epoch.current, ...currentSession.current })) return;
    if (currentAuthorization.current !== approved) return;
    setProjects(results.projects?.projects ?? []);
    const crossCompany = (approved.user.primary_role || approved.user.role) === 'platform_admin';
    setLibrarySnapshot(results.library ? { company_id: company, ...results.library, cross_company: crossCompany } : { company_id: '', items: [], revision: 0 });
    setTemplatesSnapshot(results.templates ? { company_id: company, ...results.templates, cross_company: crossCompany } : { company_id: '', items: [], revision: 0 });
    setJobs(results.jobs?.jobs ?? []);
  }
  async function deleteProject(id: string) {
    if (!token) return;
    await request(`/api/v1/projects/${encodeURIComponent(id)}`, token, 'DELETE');
    if (projectId.current === id) { projectId.current = null; setWorkspace(null); setTab('overview'); }
    message.success('项目已从工作台删除');
    await refreshGlobal();
  }
  async function handleCancelJob(jobId: string) {
    try { if (token) await request(`/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`, token, 'POST'); setJobs(prev => prev.map(j => (j.id === jobId ? { ...j, status: 'cancelled' } : j))); message.success('已取消后台任务'); } catch (err) { report(err); }
  }
  async function handleRetryJob(jobId: string) {
    // 原先只刷新列表、从未调用重试接口（APP-M2-T020 发现）
    try { if (token) { await request(`/api/v1/jobs/${encodeURIComponent(jobId)}/retry`, token, 'POST'); message.success('已重新排队'); const res = await request<{ jobs: Job[] }>('/api/v1/jobs', token); setJobs(res.jobs ?? []); } } catch (err) { report(err); }
  }
  async function loginWithToken(tokenValue: string, options: { restore?: boolean } = {}) {
    const restoring = options.restore === true;
    setBusy(true);
    let keepBootOpen = false;
    if (restoring) setBootError(null);
    try {
      epoch.current++; clearCompanyData(); currentSession.current = { company_id: '', account_id: '' }; currentAuthorization.current = null; setApplicationSession(null);
      activeToken.current = tokenValue; setWorkspace(null); setAccessLost(false); projectId.current = null;
      const approved = await loadSession(tokenValue);
      saveStoredToken(tokenValue);
      setLoginNotice(null);
      setToken(tokenValue); setDenied(null); if (typeof setDeniedDetails === 'function') setDeniedDetails(null); setMissing(null);
      await refreshGlobal(tokenValue, approved);
      followPath(routeAfterLogin(window.location.pathname, sessionHomeRoute(approved)).path, 'replace');
    } catch (error) {
      const expired = error instanceof ApiError && (error.status === 401 || error.status === 403);
      if (restoring && !expired) {
        // 网络抖动或服务暂不可用：保留令牌，停在启动页原地重试，避免把用户赶回登录页。
        keepBootOpen = true;
        setBootError('连接服务失败，登录状态仍然保留，请检查网络后重试。');
        return;
      }
      if (isRequestFailureCurrent(error, activeToken.current)) {
        if (expired && restoring) setLoginNotice('登录状态已过期，请重新登录。');
        else report(error);
        logout();
      }
    } finally {
      if (!keepBootOpen) setSessionBoot(false);
      setBusy(false);
    }
  }
  // ���ȸ���ʱ����ֻ���ڸ���ҳ��APP-M2-T260�������ܳɹ����ٰ�������¼���롣
  async function loginWithPassword(u: string, p: string) { setLoginNotice(null); const r = await passwordLogin(u, p); if (r.mustChangePassword) { setPendingChange({ token: r.token, username: u.trim(), policy: r.policy }); return; } await loginWithToken(r.token); }
  function signOut() { void revokeSession(activeToken.current); logout(); }
  function retrySessionBoot() {
    const saved = readStoredToken();
    if (!saved) { setBootError(null); setSessionBoot(false); return; }
    void loginWithToken(saved, { restore: true });
  }
  useEffect(() => {
    // StrictMode 下 effect 会执行两次，这里只允许启动一次，避免第二次把启动页提前关掉。
    if (bootStarted.current) return;
    bootStarted.current = true;
    const saved = readStoredToken();
    if (saved) void loginWithToken(saved, { restore: true });
    else setSessionBoot(false);
  }, []);
  function reportDirty(value: boolean) { if (armedLeave.current) return; dirtyRef.current = value; setEditorDirty(value); }
  function arrived(keepEditor: boolean, path: string) { armedLeave.current = false; pendingRoute.current = false; displayedPathRef.current = normalizePath(path); if (!keepEditor) { dirtyRef.current = false; setEditorDirty(false); } }
  function writeAddress(path: string, mode: HistoryMode) {
    const currentIdx = readHistoryIndex(window.history.state) ?? indexRef.current;
    addressRef.current = commitAddress({
      get pathname() { return window.location.pathname; },
      push: value => { const next = currentIdx + 1; indexRef.current = next; window.history.pushState({ app: true, idx: next }, '', value); },
      replace: value => { indexRef.current = currentIdx; window.history.replaceState({ app: true, idx: currentIdx }, '', value); },
    }, path, mode);
  }
  function askLeave(action: () => void) { modal.confirm({ title: leaveCopy.title, content: leaveCopy.content, okText: leaveCopy.okText, cancelText: leaveCopy.cancelText, onOk: () => { armedLeave.current = true; action(); } }); }
  function requestPath(path: string) { if (decideNavigation({ dirty: dirtyRef.current, currentPath: displayedPathRef.current, nextPath: path, confirmed: false }).proceed) followPath(path, 'push'); else askLeave(() => followPath(path, 'push')); }
  function requestDiscard(action: () => void) { if (!dirtyRef.current) { action(); return; } askLeave(() => { dirtyRef.current = false; setEditorDirty(false); action(); }); }
  function showMissing(pathname: string, mode: HistoryMode) { writeAddress(pathname, mode); epoch.current += 1; setMissing(pathname); setDenied(null); if (typeof setDeniedDetails === 'function') setDeniedDetails(null); setWorkspace(null); setAccessLost(false); projectId.current = null; setLoading(false); arrived(false, pathname); }
  function followPath(pathname: string, mode: HistoryMode) {
    const route = parseAppPath(pathname);
    if (typeof checkRoutePermission === 'function' && currentAuthorization.current) {
      const guard = checkRoutePermission({ session: currentAuthorization.current, targetPath: pathname, workspace });
      if (!guard.allowed && guard.code !== 'UNAUTHENTICATED') {
        writeAddress(pathname, mode); epoch.current += 1; setMissing(null); setDenied(guard.reason || '抱歉，您无权访问此页面。');
        if (typeof setDeniedDetails === 'function') setDeniedDetails({ role: guard.role, roleLabel: guard.roleLabel, path: pathname, reason: guard.reason, projectName: workspace?.project?.name });
        setLoading(false); arrived(false, pathname); return;
      }
    }
    if (route.kind === 'project') {
      setCompanyDetailId(null);
      const canReuse = !denied && !accessLost
        && settledProjectWorkspace({
          navigationPending: pendingRoute.current, addressedPath: addressRef.current, displayedPath: displayedPathRef.current,
          targetProjectId: route.projectId, activeProjectId: projectId.current, workspaceProjectId: workspace?.project.id,
        })
        && sessionAllowsProjectTab(currentAuthorization.current, route.projectId, route.tab);
      if (canReuse) loadTab(route.tab, mode);
      else void openProject(route.projectId, route.tab, mode);
      return;
    }
    if (route.kind === 'company_detail') { loadCompanyDetail(route.companyId, route.path, mode); return; }
    if (route.kind === 'global') { setCompanyDetailId(null); loadNav(route.routeId, mode); return; }
    if (route.kind === 'home') { setCompanyDetailId(null); loadNav(currentAuthorization.current ? sessionHomeRoute(currentAuthorization.current) : 'workbench', mode === 'none' ? 'replace' : mode); return; }
    showMissing(route.path, mode);
  }
  const followRef = useRef(followPath);
  followRef.current = followPath;

  async function openProject(id: string, nextTab = 'overview', mode: HistoryMode = 'push') {
    const targetPath = projectPath(id, nextTab);
    if (typeof checkRoutePermission === 'function' && currentAuthorization.current) {
      const guard = checkRoutePermission({ session: currentAuthorization.current, targetPath });
      if (!guard.allowed && guard.code !== 'UNAUTHENTICATED') {
        writeAddress(targetPath, mode); epoch.current += 1; setMissing(null); setDenied(guard.reason || '抱歉，您无权访问此页面。');
        if (typeof setDeniedDetails === 'function') setDeniedDetails({ role: guard.role, roleLabel: guard.roleLabel, path: targetPath, reason: guard.reason });
        setLoading(false); arrived(false, targetPath); return;
      }
    }
    if (typeof onEnterProjectCollapse === 'function') {
      const nextCollapsed = onEnterProjectCollapse(collapsed, typeof readStoredSidebarCollapsed === 'function' ? readStoredSidebarCollapsed() : null);
      if (nextCollapsed !== collapsed) setCollapsed(nextCollapsed);
    }
    writeAddress(targetPath, mode); const start = ++epoch.current; pendingRoute.current = true; projectId.current = id; setWorkspace(null); setLoading(true); setAccessLost(false); setNav('workbench'); setTab(nextTab); setDenied(null); setMissing(null);
    try {
      const data = await readAuthorizedProject(id, nextTab, { session: s => loadSession(activeToken.current, s), workspace: s => { if (start !== epoch.current) throw new Error('读取期间页面已变化，旧项目未载入。'); return request<Workspace>(`/api/v1/projects/${encodeURIComponent(s)}/workspace`, activeToken.current); }, isCurrent: a => start === epoch.current && id === projectId.current && currentAuthorization.current === a });
      if (start === epoch.current && id === projectId.current && currentAuthorization.current === data.session) { setWorkspace(workspaceWithSessionPermissions(data.workspace, data.session, true)); arrived(false, targetPath); }
    } catch (error) {
      if (start === epoch.current && isRequestFailureCurrent(error, activeToken.current)) {
        armedLeave.current = false; setWorkspace(null);
        if (projectAccessLost(error)) {
          const userRole = currentAuthorization.current?.user?.primary_role || currentAuthorization.current?.user?.role;
          const formattedReason = typeof formatForbiddenReason === 'function' ? formatForbiddenReason({ role: userRole, path: targetPath, serverMessage: error instanceof Error ? error.message : undefined }) : (error instanceof Error ? error.message : '对象已不存在或你没有查看权限。');
          setDenied(formattedReason); if (typeof setDeniedDetails === 'function') setDeniedDetails({ role: typeof normalizeSystemRole === 'function' ? normalizeSystemRole(userRole) : undefined, roleLabel: typeof getSystemRoleLabel === 'function' ? getSystemRoleLabel(userRole) : undefined, path: targetPath, reason: formattedReason });
        }
        report(error);
      }
    } finally { if (start === epoch.current || !activeToken.current) { pendingRoute.current = false; setLoading(false); } }
  }
  async function reload(options: { projectOnly?: boolean } = {}) {
    const id = projectId.current; const start = epoch.current; if (!id) return;
    const previousAuthorization = currentAuthorization.current;
    try {
      const result = await readAuthorizedProject(id, tab, { session: s => loadSession(activeToken.current, s), workspace: s => { if (start !== epoch.current) throw new Error('读取期间页面已变化，旧项目未载入。'); return request<Workspace>(`/api/v1/projects/${encodeURIComponent(s)}/workspace`, activeToken.current); }, isCurrent: a => start === epoch.current && id === projectId.current && currentAuthorization.current === a });
      if (start !== epoch.current || id !== projectId.current || currentAuthorization.current !== result.session) return;
      const visible = parseAppPath(displayedPathRef.current);
      // Reloads may complete after a settled intra-project tab switch. Keep the valid
      // persisted response, but validate the now-visible tab against the fresh authorization.
      if (visible.kind === 'project' && visible.projectId === id) requireProjectTab(result.session, id, visible.tab);
      const next = workspaceWithSessionPermissions(result.workspace, result.session, true);
      setWorkspace(next); setAccessLost(false);
      // Editor-only writes cannot change the company collection themselves. Still refresh all data if authorization changed.
      const sameCompanyAccess = previousAuthorization && previousAuthorization.user.id === result.session.user.id
        && previousAuthorization.user.primary_role === result.session.user.primary_role
        && previousAuthorization.user.role === result.session.user.role
        && JSON.stringify([previousAuthorization.scope, previousAuthorization.user.roles, previousAuthorization.navigation, previousAuthorization.allowedActions])
        === JSON.stringify([result.session.scope, result.session.user.roles, result.session.navigation, result.session.allowedActions]);
      if (!options.projectOnly || !sameCompanyAccess) await refreshGlobal(activeToken.current, result.session);
      return next;
    } catch (error) {
      if (start === epoch.current && id === projectId.current && isRequestFailureCurrent(error, activeToken.current) && projectAccessLost(error)) {
        setWorkspace(p => p ? freezeWorkspace(p) : p); setAccessLost(true); await refreshGlobal().catch(report);
      }
      throw error;
    }
  }
  async function mutate(path: string, method: string, body?: unknown) {
    setBusy(true);
    try { const result = await request(path, token, method, body, workspace?.revision); try { await reload(); } catch (error) { if (!projectAccessLost(error)) throw error; } return result; }
    catch (error) { if (!isRequestFailureCurrent(error, activeToken.current)) throw error; report(error); if (error instanceof ApiError && ([403, 404, 409].includes(error.status) || typeof error.details?.revision === 'number')) await reload().catch(report); throw error; }
    finally { setBusy(false); }
  }
  async function libraryMutate(path: string, method: string, body: unknown, expectedRevision?: LibraryWriteVersion) {
    setBusy(true);
    try {
      const approved = await loadSession(); requireSessionRoute(approved, 'library'); requireSessionAction(approved, path.startsWith('/api/v1/sla/templates') ? 'sla_templates.write' : 'library.write');
      if (currentSession.current.account_id !== user?.id || currentSession.current.company_id !== user?.company_id) throw new Error('登录账号已变化，原保存窗口不能继续写入。');
      const value = await request(path, activeToken.current, method, body, companyCollectionMutationVersion(path, expectedRevision, currentLibrary.current, currentTemplates.current));
      await refreshGlobal(activeToken.current, approved); if (workspace) await reload(); return value;
    } catch (error) { if (!isRequestFailureCurrent(error, activeToken.current)) throw error; report(error); if (error instanceof ApiError && error.status === 409) await refreshGlobal().catch(report); throw error; } finally { setBusy(false); }
  }
  async function readLibrary(): Promise<LibraryReadState> {
    if (!token || !user) throw new Error('请先登录再读取公司资料。');
    const approved = await loadSession(); requireSessionRoute(approved, 'library'); requireSessionAction(approved, 'library.read');
    if (currentSession.current.account_id !== user.id || currentSession.current.company_id !== user.company_id) throw new Error('当前读取窗口属于另一个登录账号，原填写未替换，请重新打开资料。');
    const start = epoch.current; const company = user.company_id;
    const result = await readSessionCollection(approved, 'library.read', () => request<CompanyCollectionSnapshot<Evidence>>('/api/v1/library', token), () => currentAuthorization.current === approved && companyReadSessionMatches({ epoch: start, company_id: company, account_id: user.id }, { epoch: epoch.current, ...currentSession.current }));
    const crossCompany = (approved.user.primary_role || approved.user.role) === 'platform_admin';
    setLibrarySnapshot({ company_id: company, items: result.items, revision: result.revision, cross_company: crossCompany }); return { company_id: company, revision: result.revision, items: result.items, cross_company: crossCompany };
  }
  async function readSlaTemplates(): Promise<TemplateReadState> {
    if (!token || !user) throw new Error('请先登录再读取公司模板。');
    const approved = await loadSession(); requireSessionRoute(approved, 'library'); requireSessionAction(approved, 'sla_templates.read');
    if (currentSession.current.account_id !== user.id || currentSession.current.company_id !== user.company_id) throw new Error('当前读取窗口属于另一个登录账号，原填写未替换，请重新打开模板。');
    const start = epoch.current; const company = user.company_id;
    const result = await readSessionCollection(approved, 'sla_templates.read', () => request<CompanyCollectionSnapshot<SlaTemplate>>('/api/v1/sla/templates', token), () => currentAuthorization.current === approved && companyReadSessionMatches({ epoch: start, company_id: company, account_id: user.id }, { epoch: epoch.current, ...currentSession.current }));
    const crossCompany = (approved.user.primary_role || approved.user.role) === 'platform_admin';
    setTemplatesSnapshot({ company_id: company, items: result.items, revision: result.revision, cross_company: crossCompany }); return { company_id: company, revision: result.revision, items: result.items, cross_company: crossCompany };
  }
  async function createProject() {
    if (busy) return;
    let values;
    try { values = await createForm.validateFields(); deadlineForApi(values.deadline); } catch (error) { if (error instanceof Error) report(error); return; }
    const userRole = currentAuthorization.current?.user?.primary_role || currentAuthorization.current?.user?.role;
    if (typeof canCreateProject === 'function' && !canCreateProject(userRole)) { message.error(`抱歉，您当前的角色（${typeof getSystemRoleLabel === 'function' ? getSystemRoleLabel(userRole) : '只读成员'}）无权新建投标项目，仅项目负责人与公司管理员可新建项目。`); return; }
    setBusy(true); let createdId: string | null = null;
    try {
      const approved = await loadSession(); requireSessionRoute(approved, 'workbench'); requireSessionAction(approved, 'projects.create');
      // API 兼容：后端仍要 volume_mode 时写死技术方案路径，不向用户暴露选择。
      const created = await request<Project>('/api/v1/projects', activeToken.current, 'POST', { name: values.name, volume_mode: 'technical_only' }); createdId = created.id;
      const result = await readAuthorizedProject(created.id, 'settings', { session: s => loadSession(activeToken.current, s), workspace: s => request<Workspace>(`/api/v1/projects/${encodeURIComponent(s)}/workspace`, activeToken.current) });
      const basics = projectFields({ tender_number: values.tender_number, sensitive: values.sensitive, deadline: values.deadline }); const basicsPath = `/api/v1/projects/${created.id}`;
      // R19 关联投标冲突（APP-M2-T096）：须填写说明确认无关联关系，取消则不保存招标编号
      try { await request(basicsPath, activeToken.current, 'PATCH', basics, result.workspace.revision); } catch (error) { const conflict = relatedBidConflict(error); const reason = conflict ? await askRelatedBidReason(modal, conflict) : null; if (!reason) throw error; await request(basicsPath, activeToken.current, 'PATCH', { ...basics, related_bid_reason: reason }, result.workspace.revision); }
      setCreateOpen(false); createForm.resetFields(); await refreshGlobal(); await openProject(created.id, 'tender'); message.success('项目已建立，请上传招标文件。');
    } catch (error) { if (!isRequestFailureCurrent(error, activeToken.current)) return; report(error); if (createdId) { setCreateOpen(false); await refreshGlobal(); await openProject(createdId, 'settings'); message.warning('项目已经建立，基本信息未全部保存，请在项目设置补齐。'); } } finally { setBusy(false); }
  }
  function loadNav(value: string, mode: HistoryMode = 'push') {
    const targetPath = globalPath(value);
    if (typeof checkRoutePermission === 'function' && currentAuthorization.current) {
      const guard = checkRoutePermission({ session: currentAuthorization.current, targetPath });
      if (!guard.allowed && guard.code !== 'UNAUTHENTICATED') {
        writeAddress(targetPath, mode); epoch.current += 1; setMissing(null); setDenied(guard.reason || '抱歉，您无权访问此页面。');
        if (typeof setDeniedDetails === 'function') setDeniedDetails({ role: guard.role, roleLabel: guard.roleLabel, path: targetPath, reason: guard.reason });
        setLoading(false); arrived(false, targetPath); return;
      }
    }
    writeAddress(targetPath, mode); const start = ++epoch.current; pendingRoute.current = true; setLoading(true); setMissing(null);
    void (async () => {
      const approved = await loadSession(); requireSessionRoute(approved, value); if (start !== epoch.current || currentAuthorization.current !== approved) return;
      setCompanyDetailId(null); setNav(value); setWorkspace(null); setAccessLost(false); projectId.current = null; setDenied(null); arrived(false, targetPath);
      await refreshGlobal(activeToken.current, approved);
    })().catch(error => {
      if (start === epoch.current && isRequestFailureCurrent(error, activeToken.current)) {
        armedLeave.current = false;
        if (projectAccessLost(error)) {
          const userRole = currentAuthorization.current?.user?.primary_role || currentAuthorization.current?.user?.role;
          const formattedReason = typeof formatForbiddenReason === 'function' ? formatForbiddenReason({ role: userRole, path: targetPath, serverMessage: error instanceof Error ? error.message : undefined }) : (error instanceof Error ? error.message : '你没有该页面的权限。');
          setWorkspace(previous => previous ? freezeWorkspace(previous) : previous); setDenied(formattedReason);
          if (typeof setDeniedDetails === 'function') setDeniedDetails({ role: typeof normalizeSystemRole === 'function' ? normalizeSystemRole(userRole) : undefined, roleLabel: typeof getSystemRoleLabel === 'function' ? getSystemRoleLabel(userRole) : undefined, path: targetPath, reason: formattedReason });
        }
        report(error);
      }
    }).finally(() => { if (start === epoch.current || !activeToken.current) { pendingRoute.current = false; setLoading(false); } });
  }
  function loadCompanyDetail(companyId: string, targetPath: string, mode: HistoryMode = 'push') {
    if (typeof checkRoutePermission === 'function' && currentAuthorization.current) {
      const guard = checkRoutePermission({ session: currentAuthorization.current, targetPath });
      if (!guard.allowed && guard.code !== 'UNAUTHENTICATED') {
        writeAddress(targetPath, mode); epoch.current += 1; setMissing(null); setDenied(guard.reason || '抱歉，您无权访问此页面。');
        if (typeof setDeniedDetails === 'function') setDeniedDetails({ role: guard.role, roleLabel: guard.roleLabel, path: targetPath, reason: guard.reason });
        setLoading(false); arrived(false, targetPath); return;
      }
    }
    writeAddress(targetPath, mode); const start = ++epoch.current; pendingRoute.current = true; setLoading(true); setMissing(null);
    void (async () => {
      const approved = await loadSession(); requireSessionRoute(approved, 'admin.rules'); if (start !== epoch.current || currentAuthorization.current !== approved) return;
      setCompanyDetailId(companyId); setNav('admin.rules'); setWorkspace(null); setAccessLost(false); projectId.current = null; setDenied(null); arrived(false, targetPath);
      await refreshGlobal(activeToken.current, approved);
    })().catch(error => {
      if (start === epoch.current && isRequestFailureCurrent(error, activeToken.current)) {
        armedLeave.current = false;
        report(error);
      }
    }).finally(() => { if (start === epoch.current || !activeToken.current) { pendingRoute.current = false; setLoading(false); } });
  }
  function loadTab(value: string, mode: HistoryMode = 'push') {
    const id = projectId.current; if (!id) { setDenied('对象已不存在或你没有查看该页面的权限。'); return; }
    const targetPath = projectPath(id, value);
    if (typeof checkRoutePermission === 'function' && currentAuthorization.current) {
      const guard = checkRoutePermission({ session: currentAuthorization.current, targetPath, workspace });
      if (!guard.allowed && guard.code !== 'UNAUTHENTICATED') {
        writeAddress(targetPath, mode); epoch.current += 1; setMissing(null); setDenied(guard.reason || '抱歉，您无权访问此页面。');
        if (typeof setDeniedDetails === 'function') setDeniedDetails({ role: guard.role, roleLabel: guard.roleLabel, path: targetPath, reason: guard.reason, projectName: workspace?.project?.name });
        setLoading(false); arrived(false, targetPath); return;
      }
    }
    if (typeof onEnterProjectCollapse === 'function') {
      const nextCollapsed = onEnterProjectCollapse(collapsed, typeof readStoredSidebarCollapsed === 'function' ? readStoredSidebarCollapsed() : null);
      if (nextCollapsed !== collapsed) setCollapsed(nextCollapsed);
    }
    if (workspace && workspace.project.id === id) {
      // followPath admits this fast path only for the last fully authorized route. A
      // settled intra-project tab switch must not cancel a legitimate project reload.
      writeAddress(targetPath, mode); setMissing(null); setTab(value); setNav('workbench'); setDenied(null);
      if (typeof setDeniedDetails === 'function') setDeniedDetails(null);
      arrived(value === 'editor', targetPath); return;
    }
    writeAddress(targetPath, mode); const start = ++epoch.current; pendingRoute.current = true; setLoading(true); setMissing(null);
    void (async () => {
      const result = await readAuthorizedProject(id, value, {
        session: selected => loadSession(activeToken.current, selected),
        workspace: selected => request<Workspace>(`/api/v1/projects/${encodeURIComponent(selected)}/workspace`, activeToken.current),
        isCurrent: approved => start === epoch.current && id === projectId.current && currentAuthorization.current === approved,
      });
      if (start === epoch.current && id === projectId.current && currentAuthorization.current === result.session) { setWorkspace(workspaceWithSessionPermissions(result.workspace, result.session, true)); setTab(value); setNav('workbench'); setDenied(null); setAccessLost(false); arrived(value === 'editor', targetPath); }
    })().catch(error => {
      if (start === epoch.current && isRequestFailureCurrent(error, activeToken.current)) {
        armedLeave.current = false;
        if (projectAccessLost(error)) {
          const userRole = currentAuthorization.current?.user?.primary_role || currentAuthorization.current?.user?.role;
          const formattedReason = typeof formatForbiddenReason === 'function' ? formatForbiddenReason({ role: userRole, path: targetPath, serverMessage: error instanceof Error ? error.message : undefined }) : (error instanceof Error ? error.message : '对象已不存在或你没有查看该页面的权限。');
          setWorkspace(previous => previous ? freezeWorkspace(previous) : previous); setAccessLost(true); setDenied(formattedReason);
          if (typeof setDeniedDetails === 'function') setDeniedDetails({ role: typeof normalizeSystemRole === 'function' ? normalizeSystemRole(userRole) : undefined, roleLabel: typeof getSystemRoleLabel === 'function' ? getSystemRoleLabel(userRole) : undefined, path: targetPath, reason: formattedReason });
        }
        report(error);
      }
    }).finally(() => { if (start === epoch.current || !activeToken.current) { pendingRoute.current = false; setLoading(false); } });
  }
  function navigate(value: string) {
    const route = value.startsWith('/') ? parseAppPath(value) : null;
    if (route?.kind === 'global' || route?.kind === 'company_detail' || route?.kind === 'project') { requestPath(route.path); return; }
    const id = projectId.current; if (!id) { setDenied('对象已不存在或你没有查看该页面的权限。'); return; } requestPath(projectPath(id, value));
  }

  const currentRoute = parseAppPath(typeof window !== 'undefined' ? window.location.pathname : '/');
  const projectBoot = projectBootPending(currentRoute, sessionBoot, loading, Boolean(workspace));
  if (sessionBoot) {
    if (projectBoot && !bootError) return <main className="workspace-content project-boot" data-testid="project-boot-skeleton"><SkeletonView variant="page" rows={8} tip="正在打开项目…" timeoutSeconds={0} /></main>;
    return <BootScreen error={bootError} onRetry={retrySessionBoot} />;
  }
  if (pendingChange) return <PasswordChangeScreen token={pendingChange.token} username={pendingChange.username} policy={pendingChange.policy} onChanged={async () => { const next = pendingChange.token; setPendingChange(null); await loginWithToken(next); }} onCancel={() => { void revokeSession(pendingChange.token); setPendingChange(null); }} />;
  if (!token || !user) return <LoginScreen onPasswordLogin={loginWithPassword} busy={busy} errorMessage={loginNotice} />;
  const menu = [
    ...navigation.filter(item => sessionAllowsRoute(applicationSession, item.id)).map(item => ({ path: globalPath(item.id), name: item.name, icon: item.icon })),
    ...(sessionAllowsRoute(applicationSession, 'jobs') ? [{ path: globalPath('jobs'), name: '后台任务', icon: <CheckSquareOutlined /> }] : []),
  ];
  const menuPath = missing ? '/missing' : globalPath(nav); const breadcrumbs = deriveBreadcrumbs({ pathname: addressRef.current, nav, tab, workspace, missing });
  const openingProject = projectBoot;

  return (
    <Suspense fallback={<BootScreen title={currentRoute.kind === 'project' ? '正在打开项目' : '正在打开工作台'} note="加载页面组件…" />}>
      <CanProvider value={{ session: applicationSession, workspace, role: applicationSession?.user.primary_role || applicationSession?.user.role, userId: applicationSession?.user.id }}>
        <AppShell collapsed={collapsed} onCollapsed={handleCollapseChange} menuPath={menuPath} menu={menu} onNavigate={requestPath} breadcrumbs={breadcrumbs} actions={AppHeaderActions({ session: applicationSession, user, jobs, search, onSearchChange: setSearch, onSearchSubmit: () => requestPath(globalPath('workbench')), onOpenTaskDrawer: () => setTaskDrawer(true), onLogout: () => requestDiscard(signOut), onOpenModelConfig: () => setModelConfigModalOpen(true), onOpenRagflowConfig: () => setRagflowConfigModalOpen(true), token, onNavigate: requestPath, companyDisplayName, onStopSession: handleCancelJob, onOpenSession: task => requestPath(projectPath(task.project_id, 'editor')), onSessionSettled: () => { void (workspace ? reload() : refreshGlobal()).catch(() => undefined); } })}>
          {missing && <main className="workspace-content"><Result status="404" title="页面不存在" subTitle={`没有与 ${missing} 对应的页面。`} extra={<Button onClick={() => requestPath(globalPath(applicationSession ? sessionHomeRoute(applicationSession) : 'workbench'))}>返回可访问首页</Button>} /></main>}
          {!missing && denied && (
            <main className="workspace-content">
              <Forbidden403 title="403 访问受限" reason={denied} showRetainedNotice={!!workspace}
                contextInfo={{ projectName: workspace?.project?.name ?? deniedDetails?.projectName, roleName: deniedDetails?.roleLabel ?? (applicationSession?.user ? (typeof getSystemRoleLabel === 'function' ? getSystemRoleLabel(applicationSession.user.primary_role || applicationSession.user.role) : undefined) : undefined), path: deniedDetails?.path ?? window.location.pathname }}
                onBack={() => requestPath(globalPath(applicationSession ? sessionHomeRoute(applicationSession) : 'workbench'))} backText="返回可访问首页" onSwitchRole={() => requestDiscard(signOut)} switchRoleText="切换身份" />
            </main>
          )}
          {!missing && !denied && openingProject && (
            <main className="workspace-content project-boot" data-testid="project-boot-skeleton">
              <SkeletonView variant="page" rows={8} tip="正在打开项目…" timeoutSeconds={0} />
            </main>
          )}
          {!missing && workspace && nav === 'workbench' && (
            <ProjectWorkspaceContent workspace={workspace} tab={tab} loading={loading} accessLost={accessLost} session={applicationSession} currentUser={user} token={token || ''} library={library} slaTemplates={slaTemplates} busy={busy} currentRoute={currentRoute} onNavigateTab={navigate} onDirtyChange={reportDirty} onBackToWorkbench={() => requestPath(globalPath('workbench'))} mutate={mutate} reload={reload} report={report} navigate={navigate} />
          )}
          {!missing && !denied && !openingProject && (!workspace || nav !== 'workbench') && (
            <GlobalPagesContent nav={nav} companyDetailId={companyDetailId} loading={loading} projects={projects}
          onQueryProjects={(query) => {
            const params = new URLSearchParams({
              page: String(query.page), page_size: String(query.page_size),
              sort: query.sort || 'last_accessed_at', keyword: query.keyword || '', status: query.status || '', sensitive: query.sensitive || '',
            });
            return request(`/api/v1/projects?${params.toString()}`, activeToken.current);
          }} session={applicationSession} currentUser={user} busy={busy} search={search} token={token} createButton={<Can perform="project:create"><Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)} disabled={busy || !sessionAllowsAction(applicationSession, 'projects.create')}>新建项目</Button></Can>} library={library} libraryRevision={libraryRevision} slaTemplates={slaTemplates} slaTemplatesRevision={slaTemplatesRevision} readLibrary={readLibrary} readSlaTemplates={readSlaTemplates} libraryMutate={libraryMutate} jobs={jobs} onOpenProject={openProject} onDeleteProject={id => deleteProject(id).catch(report)} onOpenCreateProject={() => setCreateOpen(true)} onRequestPath={requestPath} onRetryJob={handleRetryJob} onCancelJob={handleCancelJob} report={report} />
          )}
          <AppModals createOpen={createOpen} onCloseCreate={() => setCreateOpen(false)} onCreateProject={createProject} createBusy={busy} createForm={createForm} session={applicationSession} taskDrawerOpen={taskDrawer} onCloseTaskDrawer={() => setTaskDrawer(false)} jobs={jobs} user={user} onViewAllJobs={() => { setTaskDrawer(false); requestPath(globalPath('jobs')); }} onNavigateJob={task => { setTaskDrawer(false); if (task.projectId) requestPath(projectPath(task.projectId, task.type === 'parse' ? 'parse' : 'editor')); }} onRetryJob={handleRetryJob} onCancelJob={handleCancelJob} modelConfigModalOpen={modelConfigModalOpen} onCloseModelConfig={() => setModelConfigModalOpen(false)} token={token} workspace={workspace} ragflowConfigModalOpen={ragflowConfigModalOpen} onCloseRagflowConfig={() => setRagflowConfigModalOpen(false)} />
        </AppShell>
      </CanProvider>
    </Suspense>
  );
}
