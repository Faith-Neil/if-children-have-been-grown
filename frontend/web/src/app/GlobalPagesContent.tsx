// 为什么有这个文件：提取 App 全局路由页面内容呈现容器（GlobalPagesContent）。
// 它解决什么问题：将工作台项目列表、企业资料库、后台任务中心、规则与管理、知识库、写作档案等全局页面路由分支从 App.tsx 中解耦。

import { NotificationsPage } from '../notifications/NotificationsPage';
import { PlatformSecurityPage } from '../admin/PlatformSecurityPage';
import React, { Suspense } from 'react';
import { Button, Spin, Tabs } from 'antd';
import { SkeletonView } from '../status/StatusViews';
import { PlusOutlined } from '@ant-design/icons';
import { Can } from '../shell/Can';
import { ProjectListPage } from '../project/ProjectListPage';
import { sessionAllowsAction } from './session-navigation';
import { projectPath } from './app-route';
import {
  LazyAuditLogPage as AuditLogPage,
  LazyCompanyManagePage as CompanyManagePage,
  LazyCompanyDetailPage as CompanyDetailPage,
  LazyCompanySettingsPage as CompanySettingsPage,
  LazyJobsPage as JobsPage,
  LazyLibraryPage as LibraryPage,
  LazyPendingPage as PendingPage,
  LazyKnowledgeBaseAdminPage as KnowledgeBaseAdminPage,
  LazyUsersPage as UsersPage,
  LazyWritingArchivePage as WritingArchivePage,
} from './lazy-routes';
import type { Account, ApplicationSession, Evidence, Job, Project, ProjectListQuery, ProjectListResult, SlaTemplate } from '../shared/types';
import type { LibraryReadState, LibraryWriteVersion } from '../library/library-review';
import type { TemplateReadState } from '../library/template-review';
export interface GlobalPagesContentProps {
  nav: string;
  companyDetailId?: string | null;
  loading: boolean;
  projects: Project[];
  onQueryProjects?: (query: ProjectListQuery) => Promise<ProjectListResult>;
  session: ApplicationSession | null;
  currentUser: Account;
  busy: boolean;
  search: string;
  token: string | null;

  library: Evidence[];
  libraryRevision: number;
  slaTemplates: SlaTemplate[];
  slaTemplatesRevision: number;
  readLibrary: () => Promise<LibraryReadState>;
  readSlaTemplates: () => Promise<TemplateReadState>;
  libraryMutate: (
    path: string,
    method: string,
    body: unknown,
    expectedRevision?: LibraryWriteVersion
  ) => Promise<unknown>;

  jobs: Job[];
  createButton?: React.ReactNode;
  onOpenProject: (id: string, tab?: string) => void;
  onDeleteProject?: (id: string) => Promise<void> | void;
  onOpenCreateProject?: () => void;
  onRequestPath: (path: string) => void;
  onRetryJob: (jobId: string) => Promise<void>;
  onCancelJob: (jobId: string) => Promise<void>;
  report: (error: unknown) => void;
}

export function GlobalPagesContent({
  nav,
  companyDetailId = null,
  loading,
  projects,
  onQueryProjects,
  session,
  currentUser,
  busy,
  search,
  token,
  library,
  libraryRevision,
  slaTemplates,
  slaTemplatesRevision,
  readLibrary,
  readSlaTemplates,
  libraryMutate,
  jobs,
  createButton,
  onOpenProject,
  onDeleteProject,
  onOpenCreateProject,
  onRequestPath,
  onRetryJob,
  onCancelJob,
  report,
}: GlobalPagesContentProps) {
  const userRole = session?.user?.primary_role || session?.user?.role;
  // 工作台首次加载时给骨架屏，避免整页空白只剩一个转圈图标。
  if (loading && nav === 'workbench' && projects.length === 0) {
    return (
      <main className="workspace-content" data-testid="workbench-boot-skeleton">
        <SkeletonView variant="page" rows={8} tip="正在加载项目列表…" timeoutSeconds={0} />
      </main>
    );
  }

  return (
    <Spin spinning={loading}>
      <main className="workspace-content">
        {nav === 'workbench' && (
          <>
            <div className="page-heading">
              <div>
                <h2>投标项目工作台</h2>
                <p>{userRole === 'platform_admin' ? '全部公司的投标项目都在这里。' : '先看风险，再看进度。这里只列出你已经加入的本公司项目。'}</p>
              </div>
              {createButton ?? (
                <Can perform="project:create">
                  <Button
                    type="primary"
                    icon={<PlusOutlined />}
                    onClick={onOpenCreateProject}
                    disabled={busy || !sessionAllowsAction(session, 'projects.create')}
                  >
                    新建项目
                  </Button>
                </Can>
              )}
            </div>
            <ProjectListPage
              projects={projects}
              onQueryProjects={onQueryProjects}
              onOpenProject={onOpenProject}
              onDeleteProject={onDeleteProject}
              onCreateProject={onOpenCreateProject}
              session={session}
              currentUser={currentUser}
              token={token}
            />
          </>
        )}

        <Suspense fallback={<SkeletonView variant="page" rows={7} tip="正在加载页面…" timeoutSeconds={0} />}>
          {nav === 'library' && (
            <LibraryPage
              items={library}
              read={readLibrary}
              readTemplates={readSlaTemplates}
              libraryRevision={libraryRevision}
              templatesRevision={slaTemplatesRevision}
              globalSearch={search}
              templates={slaTemplates}
              user={currentUser}
              busy={busy}
              mutate={libraryMutate}
              report={report}
              token={token ?? null}
            />
          )}

          {nav === 'notifications' && (
            <NotificationsPage token={token} projects={projects} onNavigate={onRequestPath} report={report} />
          )}

          {nav === 'jobs' && (
            <JobsPage
              jobs={jobs}
              openProject={id => onRequestPath(projectPath(id, 'overview'))}
              onRetry={onRetryJob}
              onCancel={onCancelJob}
              companyId={currentUser.company_id}
              role={userRole}
            />
          )}

          {nav === 'admin.rules' && companyDetailId && (
            <CompanyDetailPage
              companyId={companyDetailId}
              session={session}
              currentUser={currentUser}
              token={token}
              onBack={() => onRequestPath('/admin')}
            />
          )}

          {nav === 'admin.rules' && !companyDetailId && (
            <Tabs
              defaultActiveKey={userRole === 'platform_admin' ? 'companies' : 'members'}
              items={userRole === 'platform_admin' ? [
                {
                  key: 'companies',
                  label: '公司管理',
                  children: <CompanyManagePage session={session} currentUser={currentUser} token={token} onNavigate={onRequestPath} />,
                },
                {
                  key: 'users',
                  label: '用户与角色',
                  children: <UsersPage session={session} currentUser={currentUser} onNavigate={onRequestPath} />,
                },
                {
                  key: 'security',
                  label: '平台安全策略',
                  children: <PlatformSecurityPage token={token} />,
                },
                {
                  key: 'audit',
                  label: '全局审计日志',
                  children: <AuditLogPage session={session} user={currentUser} token={token} onNavigate={onRequestPath} />,
                },
              ] : [
                {
                  key: 'members',
                  label: '成员管理',
                  children: <UsersPage session={session} currentUser={currentUser} onNavigate={onRequestPath} />,
                },
                {
                  key: 'settings',
                  label: '公司设置',
                  children: <CompanySettingsPage session={session} currentUser={currentUser} token={token} />,
                },
                {
                  key: 'audit',
                  label: '本公司审计日志',
                  children: <AuditLogPage session={session} user={currentUser} token={token} onNavigate={onRequestPath} />,
                },
              ]}
            />
          )}

          {nav === 'knowledge' && (
            <KnowledgeBaseAdminPage historyOnly token={token} role={currentUser?.role} leadsProject={currentUser?.leads_project} report={report} />
          )}

          {nav === 'writing' && (
            <WritingArchivePage
              user={currentUser}
              session={session}
            />
          )}
        </Suspense>
      </main>
    </Spin>
  );
}
