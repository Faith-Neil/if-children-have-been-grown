// 为什么有这个文件：封装完善的项目列表与多维筛选页（ProjectListPage）。
// 它解决什么问题：落实 APP-M2-T095，提供状态与涉密属性筛选，列表项支持一键进入项目工作台和查看项目元数据抽屉（集成 MaskedField 脱敏展示与倒计时提醒）。

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { App, Alert, Button, Card, Col, Descriptions, Divider, Drawer, Input, Row, Select, Space, Table, Tag } from 'antd';
import {
  ClockCircleOutlined,
  EditOutlined,
  EyeOutlined,
  DeleteOutlined,
  FolderOpenOutlined,
  InfoCircleOutlined,
  LockOutlined,
  ProjectOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import type { ApplicationSession, Project, ProjectListQuery, ProjectListResult } from '../shared/types.ts';
import { companyName, formatTime } from '../app/context.tsx';
import { MaskedField } from '../admin/MaskedField.tsx';
import { StateCard } from '../status/StatusViews.tsx';
import { useCompanyDisplayName } from '../admin/use-company-display-name.ts';
import { calculateProjectCountdown, formatCurrencyAmount } from './ProjectHeader.tsx';
import { normalizeSystemRole, READONLY_SYSTEM_ROLES, type SystemRole } from '../shell/route-guard.ts';

import {
  deriveProjectStatus,
  deriveVolumeStatus,
  filterProjectList,
  PROJECT_STATUS_LABELS,
  type ProjectFilterCriteria,
  type ProjectStatusKey,
  type SensitiveFilterKey,
  type VolumeStatusFilterKey,
} from './project-list-core.ts';

export {
  deriveProjectStatus,
  deriveVolumeStatus,
  filterProjectList,
  PROJECT_STATUS_LABELS,
  type ProjectFilterCriteria,
  type ProjectStatusKey,
  type SensitiveFilterKey,
  type VolumeStatusFilterKey,
};

export interface ProjectListPageProps {
  projects: Project[];
  onQueryProjects?: (query: ProjectListQuery) => Promise<ProjectListResult>;
  onOpenProject: (projectId: string) => void;
  onDeleteProject?: (projectId: string) => Promise<void> | void;
  onCreateProject?: () => void;
  session?: ApplicationSession | null;
  currentUser?: { id: string; name: string; company_id: string } | null;
  userRole?: string;
  token?: string | null;
  onRefresh?: () => void;
  className?: string;
}

/**
 * 完善的项目列表页与筛选组件
 */
export function ProjectListPage({
  projects,
  onQueryProjects,
  onOpenProject,
  onDeleteProject,
  onCreateProject,
  session = null,
  currentUser = null,
  userRole,
  token = null,
  className = '',
}: ProjectListPageProps) {
  const { modal } = App.useApp();
  // 1. 筛选条件状态
  const [keyword, setKeyword] = useState('');
  const [status, setStatus] = useState<ProjectStatusKey>('all');
  const [sort, setSort] = useState<'last_accessed_at' | 'updated_at' | 'created_at'>('last_accessed_at');
  const [sensitive, setSensitive] = useState<SensitiveFilterKey>('all');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(8);
  const [serverProjects, setServerProjects] = useState<Project[]>([]);
  const [serverTotal, setServerTotal] = useState(0);
  const [serverRefreshIndex, setServerRefreshIndex] = useState(0);
  const queryRef = useRef(onQueryProjects);
  queryRef.current = onQueryProjects;
  const serverMode = Boolean(onQueryProjects);

  useEffect(() => {
    const query = queryRef.current;
    if (!query) return;
    let current = true;
    void query({
      page,
      page_size: pageSize,
      sort,
      keyword,
      status: status === 'all' ? '' : status,
      sensitive: sensitive === 'all' ? '' : sensitive,
    }).then(result => {
      if (!current) return;
      const nextProjects = result.projects || [];
      const nextTotal = typeof result.total === 'number' ? result.total : nextProjects.length;
      setServerProjects(nextProjects);
      setServerTotal(nextTotal);
      if (!nextProjects.length && nextTotal > 0 && page > 1) setPage(currentPage => Math.max(1, currentPage - 1));
    }).catch(() => {
      if (!current) return;
      setServerProjects([]);
      setServerTotal(0);
    });
    return () => { current = false; };
  }, [keyword, status, sensitive, sort, page, pageSize, serverMode, serverRefreshIndex]);

  // 2. 元数据抽屉状态
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);
  const drawerCompanyId = selectedProject?.company_id || currentUser?.company_id || null;
  const companyDisplayName = useCompanyDisplayName(drawerCompanyId, token);

  // 3. 权限判断
  const effectiveRole =
    userRole ||
    session?.user?.primary_role ||
    session?.user?.role ||
    'viewer';
  const normalizedRole = normalizeSystemRole(effectiveRole);
  const isReadonlyMember = READONLY_SYSTEM_ROLES.has(normalizedRole as SystemRole);

  // 4. 执行筛选。服务端模式由后台完成关键字/状态筛选、排序和分页；本页只追加涉密属性过滤。
  const filteredList = useMemo(() => {
    if (serverMode) {
      return filterProjectList(serverProjects, { volumeStatus: 'all' });
    }
    return filterProjectList(projects, {
      keyword,
      status,
      sensitive,
      volumeStatus: 'all',
    });
  }, [projects, serverProjects, serverMode, keyword, status, sensitive]);
  const displayedTotal = serverMode ? serverTotal : filteredList.length;

  // 5. 统计卡片指标
  const statistics = useMemo(() => {
    const total = projects.length;
    const writingCount = projects.filter(p => deriveProjectStatus(p) === 'writing').length;
    const sensitiveCount = projects.filter(p => !!p.sensitive).length;
    const urgentCount = projects.filter(p => {
      const countdown = calculateProjectCountdown(p.deadline);
      return countdown.isUrgent && !countdown.isExpired;
    }).length;

    return { total, writingCount, sensitiveCount, urgentCount };
  }, [projects]);

  const filtersActive = Boolean(keyword) || status !== 'all' || sensitive !== 'all';
  const resetFilters = () => { setKeyword(''); setStatus('all'); setSensitive('all'); setPage(1); };

  return (
    <div className={`project-list-page admin-page ${className}`.trim()} data-testid="project-list-page">
      {/* 顶部指标条 */}
      <Row gutter={[16, 16]} className="summary-row stat-strip-row">
        <Col xs={24} sm={12} lg={6}>
          <Card size="small" className="wb-stat" data-testid="stat-total-projects">
            <div className="wb-stat-inner">
              <span className="wb-stat-icon is-brand" aria-hidden="true"><ProjectOutlined /></span>
              <div className="wb-stat-text">
                <span className="wb-stat-label">全部项目</span>
                <span className="wb-stat-value">{statistics.total}</span>
              </div>
            </div>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card size="small" className="wb-stat" data-testid="stat-writing-projects">
            <div className="wb-stat-inner">
              <span className="wb-stat-icon is-ai" aria-hidden="true"><EditOutlined /></span>
              <div className="wb-stat-text">
                <span className="wb-stat-label">编写中项目</span>
                <span className="wb-stat-value">{statistics.writingCount}</span>
              </div>
            </div>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card size="small" className="wb-stat" data-testid="stat-urgent-projects">
            <div className="wb-stat-inner">
              <span className={`wb-stat-icon ${statistics.urgentCount > 0 ? 'is-danger' : 'is-neutral'}`} aria-hidden="true"><ClockCircleOutlined /></span>
              <div className="wb-stat-text">
                <span className="wb-stat-label">临期紧急项目 (≤3天)</span>
                <span className={`wb-stat-value ${statistics.urgentCount > 0 ? 'is-danger' : ''}`}>{statistics.urgentCount}</span>
              </div>
            </div>
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card size="small" className="wb-stat" data-testid="stat-sensitive-projects">
            <div className="wb-stat-inner">
              <span className={`wb-stat-icon ${statistics.sensitiveCount > 0 ? 'is-warn' : 'is-neutral'}`} aria-hidden="true"><LockOutlined /></span>
              <div className="wb-stat-text">
                <span className="wb-stat-label">涉密安全项目</span>
                <span className={`wb-stat-value ${statistics.sensitiveCount > 0 ? 'is-warn' : ''}`}>{statistics.sensitiveCount}</span>
              </div>
            </div>
          </Card>
        </Col>
      </Row>

      {/* 筛选工具栏 */}
      <Card
        size="small"
        className="project-filter-card filter-card"
        data-testid="project-filter-card"
      >
        <Row gutter={[16, 12]} align="middle">
          <Col xs={24} sm={12} xl={6}>
            <Input
              prefix={<SearchOutlined style={{ color: 'var(--ui-text-3)' }} />}
              placeholder="搜索项目名称 / 招标编号"
              value={keyword}
              onChange={e => { setKeyword(e.target.value); setPage(1); }}
              allowClear
              aria-label="项目搜索关键字"
              data-testid="project-search-input"
            />
          </Col>

          <Col xs={24} sm={12} xl={6}>
            <Space direction="horizontal" size={6} style={{ width: '100%' }}>
              <span className="filter-label">状态</span>
              <Select
                value={status}
                onChange={value => { setStatus(value); setPage(1); }}
                style={{ width: '100%', minWidth: 120 }}
                aria-label="按状态筛选"
                data-testid="status-filter-select"
                options={[
                  { value: 'all', label: '全部状态' },
                  { value: 'preparing', label: '筹备中' },
                  { value: 'writing', label: '编写中' },
                  { value: 'reviewing', label: '审核中' },
                  { value: 'completed', label: '已完成' },
                ]}
              />
            </Space>
          </Col>

          <Col xs={24} sm={12} xl={6}>
            <Space direction="horizontal" size={6} style={{ width: '100%' }}>
              <span className="filter-label">排序</span>
              <Select
                value={sort}
                onChange={value => { setSort(value); setPage(1); }}
                style={{ width: '100%', minWidth: 132 }}
                aria-label="项目排序方式"
                data-testid="project-sort-select"
                options={[
                  { value: 'last_accessed_at', label: '最近使用' },
                  { value: 'updated_at', label: '最近更新' },
                  { value: 'created_at', label: '创建时间' },
                ]}
              />
            </Space>
          </Col>

          <Col xs={24} sm={12} xl={6}>
            <Space direction="horizontal" size={6} style={{ width: '100%' }}>
              <span className="filter-label">属性</span>
              <Select
                value={sensitive}
                onChange={value => { setSensitive(value); setPage(1); }}
                style={{ width: '100%', minWidth: 120 }}
                aria-label="按涉密属性筛选"
                data-testid="sensitive-filter-select"
                options={[
                  { value: 'all', label: '全部属性' },
                  { value: 'sensitive', label: '涉密项目' },
                  { value: 'normal', label: '普通项目' },
                ]}
              />
            </Space>
          </Col>
        </Row>
      </Card>

      {/* 项目列表表格 */}
      <Card
        className="project-table-card data-card"
        title={
          <div className="data-card-title">
            <span>我参与的投标项目</span>
            <span className="data-card-count">{displayedTotal} 个</span>
          </div>
        }
        styles={{ body: { padding: 0 } }}
        data-testid="project-table-card"
      >
        <Table<Project>
          size="middle"
          rowKey="id"
          dataSource={filteredList}
          pagination={serverMode ? {
            current: page,
            pageSize,
            total: serverTotal,
            showSizeChanger: true,
            showTotal: t => `共 ${t} 个项目`,
          } : { pageSize: 8, showTotal: t => `共 ${t} 个项目` }}
          onChange={(pagination) => {
            if (!serverMode) return;
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 8);
          }}
          scroll={{ x: 'max-content' }}
          locale={{
            emptyText: filtersActive ? (
              <StateCard
                compact
                tone="neutral"
                title="没有符合条件的项目"
                description="换一个关键字，或清除筛选后再看看。"
                actions={<Button onClick={resetFilters}>清除筛选</Button>}
                testId="project-empty-filtered"
              />
            ) : (
              <StateCard
                compact
                tone="ai"
                title="还没有投标项目"
                description="新建项目后，这里会按截止时间与风险排好序。"
                actions={onCreateProject ? <Button type="primary" onClick={onCreateProject}>新建项目</Button> : undefined}
                testId="project-empty-initial"
              />
            ),
          }}
          columns={[
            {
              title: '项目名称',
              dataIndex: 'name',
              key: 'name',
              ellipsis: true,
              render: (name: string, record: Project) => (
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <a
                    onClick={() => onOpenProject(record.id)}
                    style={{ fontWeight: 500 }}
                    data-testid={`project-item-link-${record.id}`}
                  >
                    {name}
                  </a>
                  {record.sensitive && (
                    <Tag
                      color="volcano"
                      icon={<LockOutlined />}
                      style={{ fontSize: 11 }}
                      data-testid="sensitive-tag"
                    >
                      涉密
                    </Tag>
                  )}
                </div>
              ),
            },
            {
              title: '招标编号',
              dataIndex: 'tender_number',
              key: 'tender_number',
              width: 160,
              render: (value: string) => value || <span className="cell-muted">未填写</span>,
            },
            {
              title: '标的金额',
              key: 'target_amount',
              width: 190,
              render: (_: unknown, record: Project) => {
                if (record.target_amount === undefined || record.target_amount === null) return <span className="cell-muted">未填写</span>;
                const amountText = formatCurrencyAmount(record.target_amount);
                return (
                  <MaskedField
                    value={amountText}
                    fieldType="custom"
                    fieldName="标的金额"
                    maskRule={{ prefix: 2, suffix: 3, maskChar: '*' }}
                    actionText="查看完整值"
                    canReveal={!isReadonlyMember}
                    unauthorizedMode="disabled"
                    unauthorizedTooltip="仅项目负责人和管理员有权调阅标的金额"
                    testId={`project-amount-field-${record.id}`}
                  />
                );
              },
            },
            {
              title: '状态',
              key: 'status',
              width: 100,
              render: (_: unknown, record: Project) => {
                const s = deriveProjectStatus(record);
                const meta = PROJECT_STATUS_LABELS[s] || { label: '待确认', color: 'default' };
                return <Tag color={meta.color}>{meta.label}</Tag>;
              },
            },
            {
              title: '投标截止时间 / 倒计时',
              key: 'deadline',
              width: 220,
              render: (_: unknown, record: Project) => {
                const countdown = calculateProjectCountdown(record.deadline);
                return (
                  <div>
                    <div>{formatTime(record.deadline)}</div>
                    {countdown.status !== 'none' && (
                      <Tag
                        color={countdown.color}
                        icon={<ClockCircleOutlined />}
                        style={{ fontSize: 11, marginTop: 2 }}
                        data-testid="project-countdown-badge"
                      >
                        {countdown.label}
                      </Tag>
                    )}
                  </div>
                );
              },
            },
            {
              title: '操作',
              key: 'actions',
              width: 210,
              render: (_: unknown, record: Project) => (
                <Space size={6} wrap>
                  <Button
                    type="primary"
                    size="small"
                    onClick={() => onOpenProject(record.id)}
                    data-testid={`enter-project-btn-${record.id}`}
                  >
                    进入工作台
                  </Button>
                  <Button
                    type="link"
                    size="small"
                    icon={<InfoCircleOutlined />}
                    onClick={() => setSelectedProject(record)}
                    data-testid={`view-metadata-btn-${record.id}`}
                  >
                    元数据
                  </Button>
                  {onDeleteProject && !isReadonlyMember && (
                    <Button
                      type="link"
                      size="small"
                      danger
                      icon={<DeleteOutlined />}
                      data-testid={`delete-project-btn-${record.id}`}
                      onClick={() => modal.confirm({
                        title: `删除「${record.name}」`,
                        content: '删除后不再出现在工作台。',
                        okText: '删除',
                        okButtonProps: { danger: true },
                        cancelText: '取消',
                        onOk: async () => {
                          await onDeleteProject(record.id);
                          setServerRefreshIndex(value => value + 1);
                        },
                      })}
                    >
                      删除
                    </Button>
                  )}
                </Space>
              ),
            },
          ]}
        />
      </Card>

      {/* 项目元数据详情抽屉 */}
      <Drawer
        title={
          <Space>
            <FolderOpenOutlined style={{ color: '#1e4db7' }} />
            <span>项目元数据详情</span>
            {selectedProject?.sensitive && (
              <Tag color="volcano" icon={<LockOutlined />}>
                涉密项目
              </Tag>
            )}
          </Space>
        }
        open={!!selectedProject}
        onClose={() => setSelectedProject(null)}
        width="min(560px, 92vw)"
        extra={
          selectedProject && (
            <Button
              type="primary"
              size="small"
              onClick={() => {
                const id = selectedProject.id;
                setSelectedProject(null);
                onOpenProject(id);
              }}
            >
              直接进入工作台
            </Button>
          )
        }
        data-testid="project-metadata-drawer"
      >
        {selectedProject && (
          <div className="project-metadata-detail" data-testid="project-metadata-content">
            {selectedProject.sensitive && (
              <Alert
                type="warning"
                showIcon
                icon={<LockOutlined />}
                message="涉密项目安全策略生效中"
                description="该项目标识为涉密级别，正文生成与检查均运行于本地环境，不调用任何公有云模型 API。"
                style={{ marginBottom: 16 }}
              />
            )}

            <Descriptions title="基本属性" column={1} bordered size="small">
              <Descriptions.Item label="项目名称">
                <b>{selectedProject.name}</b>
              </Descriptions.Item>
              <Descriptions.Item label="项目 ID">
                <code style={{ fontSize: 12 }}>{selectedProject.id}</code>
              </Descriptions.Item>
              <Descriptions.Item label="招标编号">
                {selectedProject.tender_number || '未填写'}
              </Descriptions.Item>
              <Descriptions.Item label="投标主体">
                {companyName(selectedProject.company_id || currentUser?.company_id || 'alpha', companyDisplayName)}
              </Descriptions.Item>
              <Descriptions.Item label="涉密属性">
                {selectedProject.sensitive ? (
                  <Tag color="volcano">涉密 · 强制本地运行</Tag>
                ) : (
                  <Tag color="default">普通项目</Tag>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="标的金额">
                {selectedProject.target_amount === undefined || selectedProject.target_amount === null ? <span className="cell-muted">未填写</span> : <MaskedField
                  value={formatCurrencyAmount(selectedProject.target_amount)}
                  fieldType="custom"
                  fieldName="标的金额"
                  maskRule={{ prefix: 2, suffix: 3, maskChar: '*' }}
                  actionText="调阅明细"
                  canReveal={!isReadonlyMember}
                  unauthorizedMode="disabled"
                  unauthorizedTooltip="仅项目负责人与公司管理员有权调阅完整标的金额"
                  testId="drawer-target-amount-field"
                />}
              </Descriptions.Item>
              <Descriptions.Item label="当前生命周期阶段">
                {(() => {
                  const s = deriveProjectStatus(selectedProject);
                  const meta = PROJECT_STATUS_LABELS[s] || { label: '待确认', color: 'default' };
                  return <Tag color={meta.color}>{meta.label}</Tag>;
                })()}
              </Descriptions.Item>
            </Descriptions>

            <Divider style={{ margin: '16px 0' }} />

            <Descriptions title="时间节点与截止提醒" column={1} bordered size="small">
              <Descriptions.Item label="投标截止时间">
                {formatTime(selectedProject.deadline)}
              </Descriptions.Item>
              <Descriptions.Item label="截止倒计时">
                {(() => {
                  const cd = calculateProjectCountdown(selectedProject.deadline);
                  return (
                    <Tag color={cd.color} icon={<ClockCircleOutlined />}>
                      {cd.label}
                    </Tag>
                  );
                })()}
              </Descriptions.Item>
            </Descriptions>

          </div>
        )}
      </Drawer>
    </div>
  );
}
